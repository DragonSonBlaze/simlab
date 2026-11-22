"""Metadata for a written-answer question: grading notes and a hint per rubric point, and the
well-known misconceptions. Made once, on Save; the text grader then uses it on every answer.

The author's points and reference answers are the marking scheme, so the model sees them (unlike the
choice check, there's no key to check blind). What the grader reads (partial_if, not_enough, a
misconception's statement) goes in as notes; what a student reads (a hint, a misconception's feedback)
reaches a student only if code marks it usable. The shape stored is what grading/text_points.py reads.
"""

from ..grading.standardize import standardize
from ..guardrails.output import (
    GRADER_NOTE,
    TEXT_HINT,
    TEXT_MISCONCEPTION_FEEDBACK,
    OutputItem,
    by_key,
    check_outputs,
    context_for,
)

SCHEMA_NAME = "text_v1"
STAGE = "metadata_text"
HASHED_FIELDS = ["kind", "prompt", "setup_instructions", "sim_setup", "answer", "rubric"]
USES_TOPICS = True

HIDDEN = "[hidden by the moderation check]"
MAX_MISCONCEPTIONS = 4
# The limits (160 for a hint, 300 for feedback, 200 for a grader note), digits, backstage words, card
# names and copied points are all checked by the output guard (guardrails/output.py).


def points_of(question):
    """The rubric's points, one per non-blank line (the serializer already dropped blank lines)."""
    return [line for line in (question.get("rubric") or "").splitlines() if line.strip()]


def references_of(question):
    answer = question.get("answer")
    return [r for r in answer if isinstance(r, str)] if isinstance(answer, list) else []


def payload(question, simulation, topics=(), prompt=None):
    """What the model sees: the marking scheme, the sim card and the challenge's learning goals."""
    return {
        "simulation": {
            "title": simulation.title,
            "description": simulation.description,
            "parameters": simulation.parameters,
            "readouts": simulation.readouts,
            "tools": simulation.tools,
            # Sent because the notes and hints need it. Digits never reach a student (see usable()).
            "physics_model": simulation.physics_model,
        },
        "topics": list(topics),
        "question": {
            "kind": question.get("kind", ""),
            "prompt": question["prompt"],
            "setup_instructions": question["setup_instructions"],
            "sim_setup": question.get("sim_setup", {}),
            "reference_answers": references_of(question),
            "points": [{"id": i + 1, "text": text} for i, text in enumerate(points_of(question))],
        },
    }


def strings():
    return {"type": "string"}


SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["points", "misconceptions"],
    "properties": {
        "points": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "partial_if", "not_enough", "hint"],
                "properties": {"id": {"type": "integer"}, "partial_if": strings(), "not_enough": strings(), "hint": strings()},
            },
        },
        "misconceptions": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "statement", "breaks_point", "feedback"],
                "properties": {
                    "id": strings(),
                    "statement": strings(),
                    "breaks_point": {"type": "integer"},
                    "feedback": strings(),
                },
            },
        },
    },
}


def validator(question):
    """Malformed (one retry): the points aren't numbered 1..n in order. Misconceptions are cleaned, not retried."""
    count = len(points_of(question))

    def validate(result):
        ids = [p.get("id") for p in result.get("points") or []]
        if ids != list(range(1, count + 1)):
            raise ValueError(f"points must be numbered 1..{count} in order")

    return validate


def output_items(result, question):
    """Every text the model wrote, each with its policy (guardrails/output.py), in a fixed order."""
    items = []
    for i, point in enumerate(result.get("points") or []):
        items += [
            OutputItem(f"points.{i}.partial_if", point.get("partial_if", ""), GRADER_NOTE),
            OutputItem(f"points.{i}.not_enough", point.get("not_enough", ""), GRADER_NOTE),
            OutputItem(f"points.{i}.hint", point.get("hint", ""), TEXT_HINT),
        ]
    for j, item in enumerate(result.get("misconceptions") or []):
        items += [
            OutputItem(f"misconceptions.{j}.statement", item.get("statement", ""), GRADER_NOTE),
            OutputItem(f"misconceptions.{j}.feedback", item.get("feedback", ""), TEXT_MISCONCEPTION_FEEDBACK),
        ]
    return items


def clean(result, question, simulation, verdicts=None, signals=()):
    """Structure from the model's answer, text from the guard's verdicts. No retry from here.

    verdicts: from check_outputs() with moderation (metadata/__init__.py). Without them (tests), the
    guard's code checks run here with no moderation. signals: injection phrases found in the question.
    """
    if verdicts is None:
        verdicts = check_outputs(output_items(result, question), context_for(question, simulation), moderate=False)
    found = by_key(verdicts)
    hidden = 0

    def note(key):
        """A grader note: kept only if it passed. An empty note is allowed ("leave it empty if…")."""
        nonlocal hidden
        verdict = found[key]
        if verdict.ok:
            return verdict.text
        hidden += 1 if verdict.moderation else 0
        return ""

    def student_text(key):
        """(text, usable, problems): kept for the author unless moderation flagged it; students only if usable."""
        nonlocal hidden
        verdict = found[key]
        hidden += 1 if verdict.moderation else 0
        problems = verdict.problems + (["injection_in_question"] if signals else [])
        return (HIDDEN if verdict.moderation else verdict.text), verdict.ok and not signals, problems

    cleaned_points = []
    for i, item in enumerate(result["points"]):
        hint, usable, problems = student_text(f"points.{i}.hint")
        cleaned_points.append(
            {
                "id": item["id"],
                "partial_if": note(f"points.{i}.partial_if"),
                "not_enough": note(f"points.{i}.not_enough"),
                "hint": hint,
                "hint_usable": usable,
                "hint_problems": problems,
            }
        )

    count = len(points_of(question))
    misconceptions, seen, dropped = [], set(), 0
    for j, item in enumerate(result.get("misconceptions") or []):
        statement = found[f"misconceptions.{j}.statement"]
        point = item.get("breaks_point")
        key = standardize(statement.text)
        valid = statement.ok and isinstance(point, int) and not isinstance(point, bool) and 1 <= point <= count
        if not valid or key in seen or len(misconceptions) == MAX_MISCONCEPTIONS:
            dropped += 1
            hidden += 1 if statement.moderation else 0
            continue
        seen.add(key)
        feedback, usable, problems = student_text(f"misconceptions.{j}.feedback")
        misconceptions.append(
            {
                "id": f"m{len(misconceptions) + 1}",  # renumbered, so ids are always unique and in order
                "statement": statement.text,
                "breaks_point": point,
                "feedback": feedback,
                "feedback_usable": usable,
                "feedback_problems": problems,
            }
        )
    return {
        "points": cleaned_points,
        "misconceptions": misconceptions,
        "dropped_misconceptions": dropped,
        "injection_signals": list(signals),
        "moderation_hidden": hidden,
    }


def question_texts(question):
    """The author's text the model read: screened for injection."""
    return [question["prompt"], question["setup_instructions"], *points_of(question), *references_of(question)]


def recheck(data, question, simulation=None):
    """Today's code guard (no LLM, no moderation) over stored metadata; every usable flag recomputed.

    What moderation hid stays hidden; a grader note that now fails is emptied, a misconception whose
    statement now fails is dropped, and a hint or feedback that now fails is kept but not usable."""
    from .algebra import json_copy
    from .common import check_stored

    data = json_copy(data)
    entries = []
    for i, point in enumerate(data.get("points") or []):
        entries += [(f"points.{i}.partial_if", point.get("partial_if", ""), GRADER_NOTE),
                    (f"points.{i}.not_enough", point.get("not_enough", ""), GRADER_NOTE),
                    (f"points.{i}.hint", point.get("hint", ""), TEXT_HINT)]
    for j, item in enumerate(data.get("misconceptions") or []):
        entries += [(f"misconceptions.{j}.statement", item.get("statement", ""), GRADER_NOTE),
                    (f"misconceptions.{j}.feedback", item.get("feedback", ""), TEXT_MISCONCEPTION_FEEDBACK)]
    found = check_stored(entries, question, simulation, HIDDEN)
    signals = ["injection_in_question"] if data.get("injection_signals") else []

    for i, point in enumerate(data.get("points") or []):
        for note in ("partial_if", "not_enough"):
            if f"points.{i}.{note}" in found and not found[f"points.{i}.{note}"].ok:
                point[note] = ""
        verdict = found.get(f"points.{i}.hint")
        if verdict is not None:
            point["hint_usable"], point["hint_problems"] = verdict.ok and not signals, verdict.problems + signals
    kept = []
    for j, item in enumerate(data.get("misconceptions") or []):
        if f"misconceptions.{j}.statement" in found and not found[f"misconceptions.{j}.statement"].ok:
            data["dropped_misconceptions"] = data.get("dropped_misconceptions", 0) + 1
            continue
        verdict = found.get(f"misconceptions.{j}.feedback")
        if verdict is not None:
            item["feedback_usable"], item["feedback_problems"] = verdict.ok and not signals, verdict.problems + signals
        kept.append(item)
    data["misconceptions"] = kept
    return data
