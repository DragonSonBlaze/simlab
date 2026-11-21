"""Metadata for a written-answer question: grading notes and a hint per rubric point, and the
well-known misconceptions. Made once, on Save; the text grader then uses it on every answer.

The author's points and reference answers are the marking scheme, so the model sees them (unlike the
choice check, there's no key to check blind). What the grader reads (partial_if, not_enough, a
misconception's statement) goes in as notes; what a student reads (a hint, a misconception's feedback)
reaches a student only if code marks it usable. The shape stored is what grading/text_points.py reads.
"""

import re

from ..guardrails.leaks import copies_from
from ..grading.standardize import standardize
from .common import card_names

SCHEMA_NAME = "text_v1"
STAGE = "metadata_text"
HASHED_FIELDS = ["kind", "prompt", "setup_instructions", "sim_setup", "answer", "rubric"]
USES_TOPICS = True

HIDDEN = "[hidden by the moderation check]"
MAX_NOTE = 200          # partial_if, not_enough (the grader reads them)
MAX_HINT = 160          # a point's hint (students read it)
MAX_FEEDBACK = 300      # a misconception's feedback (students read it)
MAX_MISCONCEPTIONS = 4
MIN_PASTE_WORDS = 4     # a point or reference of at least this many words must not appear whole
# Words students never see. "point" and "model" are left out: they're ordinary words in physics
# ("point the ruler", "a simple model") and would block honest hints.
BACKSTAGE_WORDS = re.compile(r"\b(rubric|sim card|physics model|reference answer)\b", re.IGNORECASE)
DIGIT = re.compile(r"\d")


def points_of(question):
    """The rubric's points, one per non-blank line (the serializer already dropped blank lines)."""
    return [line for line in (question.get("rubric") or "").splitlines() if line.strip()]


def references_of(question):
    answer = question.get("answer")
    return [r for r in answer if isinstance(r, str)] if isinstance(answer, list) else []


def payload(question, simulation, topics=()):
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


def note(text):
    """A grader note: trimmed, and dropped when too long (a cut sentence could change its meaning)."""
    text = str(text or "").strip()
    return text if len(text) <= MAX_NOTE else ""


def usable(text, limit, sources, backstage_names):
    """May a student read this? Only if every code check passes."""
    if not text or len(text) > limit:
        return False
    if DIGIT.search(text):  # the prompt forbids digits; this also keeps hidden values out
        return False
    if BACKSTAGE_WORDS.search(text) or any(name in text for name in backstage_names):
        return False
    padded = f" {standardize(text)} "
    for source in sources:
        words = standardize(source)
        if len(words.split()) >= MIN_PASTE_WORDS and f" {words} " in padded:
            return False  # a whole point or reference answer gives it away
    return not copies_from(text, sources)  # so does a run of words from one


def clean(result, question, simulation):
    """Trim, check and flag. No retry from here: what's left is stored, and the author sees it."""
    points = points_of(question)
    sources = points + references_of(question)
    # Card names a student would never recognise, like release_angle. Plain ones ("length") are ordinary words.
    backstage = {name for names in card_names(simulation).values() for name in names if "_" in name}

    cleaned_points = []
    for item in result["points"]:
        hint = str(item.get("hint", "")).strip()
        cleaned_points.append(
            {
                "id": item["id"],
                "partial_if": note(item.get("partial_if")),
                "not_enough": note(item.get("not_enough")),
                "hint": hint,
                "hint_usable": usable(hint, MAX_HINT, sources, backstage),
            }
        )

    misconceptions, seen, dropped = [], set(), 0
    for item in result.get("misconceptions") or []:
        statement = str(item.get("statement", "")).strip()
        point = item.get("breaks_point")
        key = standardize(statement)
        valid = statement and len(statement) <= MAX_NOTE and isinstance(point, int) and 1 <= point <= len(points)
        if not valid or key in seen or len(misconceptions) == MAX_MISCONCEPTIONS:
            dropped += 1
            continue
        seen.add(key)
        feedback = str(item.get("feedback", "")).strip()
        misconceptions.append(
            {
                "id": f"m{len(misconceptions) + 1}",  # renumbered, so ids are always unique and in order
                "statement": statement,
                "breaks_point": point,
                "feedback": feedback,
                "feedback_usable": usable(feedback, MAX_FEEDBACK, sources, backstage),
            }
        )
    return {"points": cleaned_points, "misconceptions": misconceptions, "dropped_misconceptions": dropped}


# --- Guardrails (called by metadata/__init__.py after clean()) ---


def question_texts(question):
    """The author's text the model read: screened for injection."""
    return [question["prompt"], question["setup_instructions"], *points_of(question), *references_of(question)]


def moderated_texts(data):
    """Everything the model wrote, in a fixed order that apply_guardrails() reads back."""
    texts = []
    for point in data["points"]:
        texts += [point["partial_if"], point["not_enough"], point["hint"]]
    for item in data["misconceptions"]:
        texts += [item["statement"], item["feedback"]]
    return texts


def apply_guardrails(data, flags, signals):
    """Flagged grader notes are emptied; flagged student text is hidden and never shown; a flagged
    misconception statement drops the misconception. An injection in the question keeps every hint
    and feedback from students."""
    flags = iter(flags)
    hidden = 0
    for point in data["points"]:
        for key in ("partial_if", "not_enough"):
            if next(flags):
                point[key], hidden = "", hidden + 1
        if next(flags):
            point["hint"], point["hint_usable"], hidden = HIDDEN, False, hidden + 1
        if signals:
            point["hint_usable"] = False
    kept = []
    for item in data["misconceptions"]:
        statement_flagged, feedback_flagged = next(flags), next(flags)
        if statement_flagged:
            hidden += 1
            continue
        if feedback_flagged:
            item["feedback"], item["feedback_usable"], hidden = HIDDEN, False, hidden + 1
        if signals:
            item["feedback_usable"] = False
        kept.append(item)
    for number, item in enumerate(kept, start=1):
        item["id"] = f"m{number}"
    data["misconceptions"] = kept
    data["injection_signals"] = signals
    data["moderation_hidden"] = hidden
    return data
