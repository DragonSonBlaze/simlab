"""Metadata for a multiple-choice question: the model answers it blind, then explains every option.

The model never sees the answer key or the author's option feedback (either can give the key away).
Code then compares its pick with the key, and checks every suggested feedback before a student
can see it. Options are numbered from 1 for the model; everything stored is 0-based, like the app.
"""

from ..guardrails.output import (
    CHOICE_CONCEPT,
    CHOICE_IDEA,
    CHOICE_ISSUE,
    CHOICE_PICK_REASON,
    CHOICE_RIGHT_FEEDBACK,
    CHOICE_WRONG_FEEDBACK,
    OutputItem,
    by_key,
    check_outputs,
    context_for,
)
from .common import card_names

SCHEMA_NAME = "choice_v1"
STAGE = "metadata_choice"

HIDDEN = "[hidden by the moderation check]"
HELD_BACK = "[held back by the output checks]"  # author text that failed the code checks
MAX_CONCEPTS = 3
MAX_ISSUE = 200
MAX_ISSUES = 3


def names_list():
    return {"type": "array", "items": {"type": "string"}}


# Strict structured output: every field required, no extra keys. The order matters: the model
# writes its own answer first, then explains each option from that answer, then tags.
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["model_pick", "pick_reason", "options", "concepts", "sim_links", "issues"],
    "properties": {
        "model_pick": {"type": "integer"},
        "pick_reason": {"type": "string"},
        "options": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["number", "idea", "suggested_feedback"],
                "properties": {
                    "number": {"type": "integer"},
                    "idea": {"type": "string"},
                    "suggested_feedback": {"type": "string"},
                },
            },
        },
        "concepts": {"type": "array", "items": {"type": "string"}},
        "sim_links": {
            "type": "object",
            "additionalProperties": False,
            "required": ["controls", "readouts", "tools"],
            "properties": {"controls": names_list(), "readouts": names_list(), "tools": names_list()},
        },
        "issues": {"type": "array", "items": {"type": "string"}},
    },
}


HASHED_FIELDS = ["kind", "prompt", "setup_instructions", "sim_setup", "choices", "answer"]
USES_TOPICS = False


def payload(question, simulation, topics=(), prompt=None):
    """What the model sees. Never the answer, the option feedback or a rubric: the check is blind."""
    return {
        "simulation": {
            "title": simulation.title,
            "description": simulation.description,
            "parameters": simulation.parameters,
            "readouts": simulation.readouts,
            "tools": simulation.tools,
            # Sent because answering needs it. Its numbers are kept out of student text by clean().
            "physics_model": simulation.physics_model,
        },
        "question": {
            "kind": question.get("kind", ""),
            "prompt": question["prompt"],
            "setup_instructions": question["setup_instructions"],
            "sim_setup": question.get("sim_setup", {}),
            "options": [{"number": i + 1, "text": text} for i, text in enumerate(question["choices"])],
        },
    }


def validator(question):
    """validate(result) for complete_json: a ValueError means malformed, which gets one retry."""
    count = len(question["choices"])

    def validate(result):
        pick = result.get("model_pick")
        if not isinstance(pick, int) or isinstance(pick, bool) or not 1 <= pick <= count:
            raise ValueError(f"model_pick must be 1..{count}")
        options = result.get("options") or []
        if [option.get("number") for option in options] != list(range(1, count + 1)):
            raise ValueError(f"options must be numbered 1..{count} in order")
        if any(not str(option.get("idea", "")).strip() for option in options):
            raise ValueError("every option needs an idea")

    return validate


def output_items(result, question):
    """Every text the model wrote, each with its policy (guardrails/output.py), in a fixed order."""
    correct = question["choices"][question["answer"]]
    items = [OutputItem("pick_reason", result.get("pick_reason", ""), CHOICE_PICK_REASON)]
    for i, option in enumerate(result.get("options") or []):
        items.append(OutputItem(f"options.{i}.idea", option.get("idea", ""), CHOICE_IDEA))
        if i == question["answer"]:
            items.append(OutputItem(f"options.{i}.suggested_feedback", option.get("suggested_feedback", ""), CHOICE_RIGHT_FEEDBACK))
        else:
            # A wrong option's feedback must not contain the right option's text.
            items.append(
                OutputItem(
                    f"options.{i}.suggested_feedback",
                    option.get("suggested_feedback", ""),
                    CHOICE_WRONG_FEEDBACK,
                    leak_sources=(correct,),
                )
            )
    for i, concept in enumerate(result.get("concepts") or []):
        items.append(OutputItem(f"concepts.{i}", concept, CHOICE_CONCEPT))
    for i, issue in enumerate(issue_texts(result)):
        items.append(OutputItem(f"issues.{i}", issue, CHOICE_ISSUE))
    return items


def issue_texts(result):
    """Issues, cut to MAX_ISSUE characters (an author warning is better cut than lost)."""
    found = []
    for issue in result.get("issues") or []:
        text = str(issue).strip()
        if text:
            found.append(text if len(text) <= MAX_ISSUE else text[: MAX_ISSUE - 1].rstrip() + "…")
    return found


def clean(result, question, simulation, verdicts=None, signals=()):
    """Structure from the model's answer, text from the guard's verdicts. No retry from here.

    verdicts: from check_outputs() with moderation (metadata/__init__.py). Without them (tests), the
    guard's code checks run here with no moderation. signals: injection phrases found in the question.
    """
    if verdicts is None:
        verdicts = check_outputs(output_items(result, question), context_for(question, simulation), moderate=False)
    found = by_key(verdicts)
    counts = {"moderation": 0, "held_back": 0}

    def author_text(key):
        verdict = found[key]
        if verdict.ok:
            return verdict.text
        if verdict.moderation:
            counts["moderation"] += 1
            return HIDDEN
        counts["held_back"] += 1 if verdict.text else 0
        return HELD_BACK if verdict.text else ""

    options = []
    for i, _ in enumerate(result["options"]):
        verdict = found[f"options.{i}.suggested_feedback"]
        if verdict.moderation:
            counts["moderation"] += 1
        options.append(
            {
                "idea": author_text(f"options.{i}.idea"),
                # A suggestion that failed is kept for the author to read (unless moderation flagged it);
                # students never get it. `problems` says why, in the guard's codes.
                "suggested_feedback": HIDDEN if verdict.moderation else verdict.text,
                "usable": verdict.ok and not signals,
                "problems": verdict.problems + (["injection_in_question"] if signals else []),
            }
        )
    pick = result["model_pick"] - 1
    links, dropped = clean_links(result.get("sim_links") or {}, card_names(simulation))
    concepts = [v.text for k, v in found.items() if k.startswith("concepts.") and v.ok][:MAX_CONCEPTS]
    issues = [v.text for k, v in found.items() if k.startswith("issues.") and v.ok][:MAX_ISSUES]
    counts["moderation"] += sum(1 for k, v in found.items() if k.split(".")[0] in ("concepts", "issues") and v.moderation)
    return {
        "model_pick": pick,
        "agrees": pick == question["answer"],
        "pick_reason": author_text("pick_reason"),
        "options": options,
        "concepts": concepts,
        "sim_links": links,
        "dropped_links": dropped,
        "issues": issues,
        "injection_signals": list(signals),
        "moderation_hidden": counts["moderation"],
        "held_back": counts["held_back"],
    }


def clean_links(links, names):
    """Keep only exact sim-card names. The rest is recorded, without a warning: it's the model's mistake."""
    kept, dropped = {}, []
    for group in ("controls", "readouts", "tools"):
        kept[group] = []
        for name in links.get(group) or []:
            name = str(name).strip()
            if name in names[group]:
                if name not in kept[group]:
                    kept[group].append(name)
            elif name:
                dropped.append(name)
    return kept, dropped


def question_texts(question):
    """The author's text the model read: screened for injection."""
    return [question["prompt"], question["setup_instructions"], *question["choices"]]


def recheck(data, question, simulation=None):
    """Today's code guard (no LLM, no moderation) over stored metadata; every usable flag recomputed.

    What moderation hid stays hidden; author text that now fails is held back, a concept or issue
    that now fails is dropped, and a suggestion that now fails is kept for the author but not usable."""
    from .algebra import json_copy
    from .common import check_stored

    data = json_copy(data)
    correct = question["choices"][question["answer"]] if 0 <= question["answer"] < len(question["choices"]) else ""
    entries = [("pick_reason", data.get("pick_reason", ""), CHOICE_PICK_REASON)]
    for i, option in enumerate(data.get("options") or []):
        entries.append((f"options.{i}.idea", option.get("idea", ""), CHOICE_IDEA))
        if i == question["answer"]:
            entries.append((f"options.{i}.suggested_feedback", option.get("suggested_feedback", ""), CHOICE_RIGHT_FEEDBACK))
        else:
            entries.append((f"options.{i}.suggested_feedback", option.get("suggested_feedback", ""), CHOICE_WRONG_FEEDBACK, (correct,)))
    entries += [(f"concepts.{i}", c, CHOICE_CONCEPT) for i, c in enumerate(data.get("concepts") or [])]
    entries += [(f"issues.{i}", t, CHOICE_ISSUE) for i, t in enumerate(data.get("issues") or [])]
    found = check_stored(entries, question, simulation, HIDDEN, HELD_BACK)
    signals = ["injection_in_question"] if data.get("injection_signals") else []

    if "pick_reason" in found and not found["pick_reason"].ok:
        data["pick_reason"] = HELD_BACK
    for i, option in enumerate(data.get("options") or []):
        if f"options.{i}.idea" in found and not found[f"options.{i}.idea"].ok:
            option["idea"] = HELD_BACK
        verdict = found.get(f"options.{i}.suggested_feedback")
        if verdict is not None:  # None: hidden by moderation, or empty; what was stored stands
            option["usable"] = verdict.ok and not signals
            option["problems"] = verdict.problems + signals
    data["concepts"] = [c for i, c in enumerate(data.get("concepts") or []) if found.get(f"concepts.{i}") is None or found[f"concepts.{i}"].ok]
    data["issues"] = [t for i, t in enumerate(data.get("issues") or []) if found.get(f"issues.{i}") is None or found[f"issues.{i}"].ok]
    return data
