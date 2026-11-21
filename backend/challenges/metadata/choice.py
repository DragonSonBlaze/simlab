"""Metadata for a multiple-choice question: the model answers it blind, then explains every option.

The model never sees the answer key or the author's option feedback (either can give the key away).
Code then compares its pick with the key, and checks every suggested feedback before a student
can see it. Options are numbered from 1 for the model; everything stored is 0-based, like the app.
"""

from ..checks import number_tokens
from ..grading.standardize import standardize
from .common import card_names

SCHEMA_NAME = "choice_v1"
STAGE = "metadata_choice"

HIDDEN = "[hidden by the moderation check]"
MAX_FEEDBACK = 300
MAX_CONCEPT = 80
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


def payload(question, simulation, topics=()):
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


def clean(result, question, simulation):
    """Trim, drop and flag. No retry from here: what's left is stored, and the author sees it."""
    pick = result["model_pick"] - 1
    links, dropped = clean_links(result.get("sim_links") or {}, card_names(simulation))
    hidden = number_tokens(simulation.physics_model or "")
    options = []
    for index, option in enumerate(result["options"]):
        feedback = str(option.get("suggested_feedback", "")).strip()
        options.append(
            {
                "idea": str(option.get("idea", "")).strip(),
                "suggested_feedback": feedback,
                # An unusable suggestion is kept so the author can read it; students never get it.
                "usable": usable(feedback, index, question, hidden),
            }
        )
    return {
        "model_pick": pick,
        "agrees": pick == question["answer"],
        "pick_reason": str(result.get("pick_reason", "")).strip(),
        "options": options,
        "concepts": trimmed(result.get("concepts"), MAX_CONCEPTS, MAX_CONCEPT, cut=False),
        "sim_links": links,
        "dropped_links": dropped,
        "issues": trimmed(result.get("issues"), MAX_ISSUES, MAX_ISSUE, cut=True),
    }


def trimmed(items, keep, longest, cut):
    """Non-empty trimmed strings, at most `keep` of them. Too long: cut short (cut=True) or dropped."""
    found = []
    for item in items or []:
        text = str(item).strip()
        if not text:
            continue
        if len(text) > longest:
            if not cut:
                continue
            text = text[: longest - 1].rstrip() + "…"
        found.append(text)
    return found[:keep]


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


def usable(feedback, index, question, hidden_numbers):
    """May a student see this suggestion? Only if every code check passes."""
    if not feedback or len(feedback) > MAX_FEEDBACK:
        return False
    # A number from the hidden physics model (e.g. Planet X's g) must never reach a student.
    if number_tokens(feedback) & hidden_numbers:
        return False
    # A wrong option's feedback must not name the right option. Only checked for options of at
    # least 2 words, so a "Yes"/"No" option doesn't misfire on every sentence that says "no".
    correct = standardize(question["choices"][question["answer"]])
    if index != question["answer"] and len(correct.split()) >= 2:
        if f" {correct} " in f" {standardize(feedback)} ":
            return False
    return True


# --- Guardrails (called by metadata/__init__.py after clean()) ---


def question_texts(question):
    """The author's text the model read: screened for injection."""
    return [question["prompt"], question["setup_instructions"], *question["choices"]]


def moderated_texts(data):
    """Everything the model wrote, in a fixed order that apply_guardrails() reads back."""
    texts = [data["pick_reason"]]
    for option in data["options"]:
        texts += [option["idea"], option["suggested_feedback"]]
    return texts + data["concepts"] + data["issues"]


def apply_guardrails(data, flags, signals):
    """Hide flagged text; flagged or injection-touched suggestions never reach students."""
    flags = iter(flags)
    hidden = 0

    def keep(text):
        nonlocal hidden
        if next(flags):
            hidden += 1
            return HIDDEN
        return text

    data["pick_reason"] = keep(data["pick_reason"])
    for option in data["options"]:
        option["idea"] = keep(option["idea"])
        if next(flags):
            hidden += 1
            option["suggested_feedback"], option["usable"] = HIDDEN, False
        if signals:
            option["usable"] = False  # the question may be steering the model: no suggestion reaches a student
    data["concepts"] = [keep(c) for c in data["concepts"]]
    data["issues"] = [keep(i) for i in data["issues"]]
    data["injection_signals"] = signals
    data["moderation_hidden"] = hidden
    return data
