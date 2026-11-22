"""The text grader's one LLM call, and the code that checks it.

The model judges each rubric point (met / partly / missing / wrong) with a quote, names the first
error, and drafts feedback. Code then checks every quote, rebuilds the diagnosis if it doesn't fit the
credits, computes the score (the model never outputs a number), and picks what the student reads:
a stored misconception feedback → the model's sentence if it passes the checks → the point's hint →
a fixed fallback. Only a wrongly numbered output is retried; everything else is repaired.

Guardrails (challenges/guardrails/): the answer is screened for injection, and one moderation request
checks the answer and the model's two sentences. Flagged or unchecked model text is never shown (fail
closed). An injection hit, a flagged answer, an unchecked answer or a failed call marks the attempt for
the teacher's review; the student still gets the grade.
"""

import hashlib
import json
import re

from django.conf import settings
from django.core.cache import cache

from ..checks import fmt, number_tokens
from ..guardrails import GRADING_FAILED, INJECTION_SUSPECTED, INPUT_FLAGGED, MODERATION_UNAVAILABLE, moderation_flags
from ..guardrails.injection import screen
from ..guardrails.leaks import copies_from
from ..llm import LLMError, complete_json, load_prompt
from . import messages
from .standardize import standardize
from .text_points import hidden_numbers, metadata_data, misconceptions_for, references
from .text_result import TextGrade

CREDITS = ["met", "partly", "missing", "wrong"]
CREDIT_VALUE = {"met": 1.0, "partly": 0.5, "missing": 0.0, "wrong": 0.0}
TYPES = ["off_topic", "misconception", "contradiction", "no_reason", "missing_idea", "incomplete", "none"]
# The credit each diagnosis type needs on the point it names.
TYPE_NEEDS = {
    "misconception": {"wrong"},
    "contradiction": {"wrong"},
    "no_reason": {"missing", "partly"},
    "missing_idea": {"missing"},
    "incomplete": {"partly"},
}
# When code rebuilds the diagnosis, the type it gives each credit.
CODE_TYPE = {"wrong": "misconception", "missing": "missing_idea", "partly": "incomplete"}
MAX_RIGHT = 200         # characters, for the "right" part of the feedback
MAX_NEXT = 300          # characters, for the "next" part
MIN_PASTE_WORDS = 4     # a reference or point of at least this many words must not appear in feedback
MIN_WORDS = 3           # a sentence a student reads must have at least this many real words
WORD = re.compile(r"[^\W\d_]{2,}")  # two or more letters: "}}" or "…" isn't a word
CACHE_SECONDS = 24 * 60 * 60
STAGE = "grade_text"


def build_payload(question, text, points, misconceptions):
    """The call's JSON input. Never the hints, marks, stored feedback or the physics model."""
    return {
        "question": question.prompt,
        "setup_instructions": question.setup_instructions or "",
        "reference_answers": references(question),
        "points": [
            {"id": p["id"], "text": p["text"], "partial_if": p["partial_if"], "not_enough": p["not_enough"]}
            for p in points
        ],
        "misconceptions": [
            {"id": m["id"], "statement": m["statement"], "breaks_point": m["breaks_point"]}
            for m in misconceptions.values()
        ],
        "student_answer": text,  # untrusted: the prompt tells the model to treat it as data
    }


GRADE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["points", "diagnosis", "feedback"],
    "properties": {
        "points": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "evidence", "credit"],
                "properties": {
                    "id": {"type": "integer"},
                    "evidence": {"type": "string"},
                    "credit": {"type": "string", "enum": CREDITS},
                },
            },
        },
        "diagnosis": {
            "type": "object",
            "additionalProperties": False,
            "required": ["type", "point", "misconception_id", "step_from", "step_to"],
            "properties": {
                "type": {"type": "string", "enum": TYPES},
                "point": {"type": "integer"},
                "misconception_id": {"type": "string"},
                "step_from": {"type": "string"},
                "step_to": {"type": "string"},
            },
        },
        "feedback": {
            "type": "object",
            "additionalProperties": False,
            "required": ["right", "next"],
            "properties": {"right": {"type": "string"}, "next": {"type": "string"}},
        },
    },
}


def validator(point_count):
    """The only malformed output (worth complete_json's one retry): points not numbered 1..n in order."""

    def validate(result):
        ids = [p.get("id") for p in result.get("points") or []]
        if ids != list(range(1, point_count + 1)):
            raise ValueError(f"points must be numbered 1..{point_count} in order")

    return validate


def grade_text_with_llm(question, text, points, *, use_cache=True, model=None, prompt=None, eval_run=None, hidden=None):
    """One call (or a cache hit), checked by finish(). An LLMError becomes a "failed", ungraded result."""
    stage = settings.LLM_STAGES[STAGE]
    model = model or stage["model"]
    prompt = prompt or stage["prompt"]
    instructions = load_prompt(prompt)
    misconceptions = misconceptions_for(question, len(points))
    # Given values (the eval passes numbers, e.g. [14.2]) are written the way number_tokens() writes
    # them, so the hidden-number check compares like with like.
    if hidden is None:
        hidden = hidden_numbers(question)
    else:
        hidden = {fmt(abs(h)) if isinstance(h, (int, float)) else str(h) for h in hidden}
    answer_std = standardize(text)
    signals = screen(text)  # never a block: it only marks the attempt for review

    if use_cache:
        key = cache_key(question, answer_std, instructions, model, points)
        stored = cache.get(key)
        if stored is not None:
            return TextGrade(**{**stored, "path": "cache"})

    try:
        raw = complete_json(
            STAGE,
            instructions,
            build_payload(question, text, points, misconceptions),
            GRADE_SCHEMA,
            validate=validator(len(points)),
            model=model,
            challenge=question.challenge if question.challenge_id else None,
            eval_run=eval_run,
        )
    except LLMError as error:
        reasons = review_reasons(signals, None, failed=True)
        return TextGrade(
            path="failed", feedback=messages.NOT_GRADED, error=str(error), review_reasons=reasons, injection_signals=signals
        )

    # One request: the student's answer (for the teacher) and the model's two sentences (for the student).
    flags = moderation_flags(
        [text, raw["feedback"]["right"], raw["feedback"]["next"]],
        challenge=question.challenge if question.challenge_id else None,
        eval_run=eval_run,
    )
    output_ok = flags is not None and not (flags[1] or flags[2])  # fail closed: unchecked text isn't shown
    grade = finish(raw, text, points, misconceptions, hidden, references(question), allow_llm_text=output_ok)
    grade.injection_signals = signals
    grade.moderation = {"input": None, "output": None} if flags is None else {"input": flags[0], "output": not output_ok}
    grade.review_reasons = review_reasons(signals, flags)
    # Only an "llm" grade is ever cached, and never one made while moderation was down: its feedback
    # was made plainer on purpose, and the answer itself was never checked.
    if use_cache and flags is not None:
        cache.set(key, grade.to_dict(), CACHE_SECONDS)
    return grade


def review_reasons(signals, flags, failed=False):
    """Why a teacher should look at this answer, in a fixed order (guardrails.REVIEW_LABELS)."""
    reasons = [INJECTION_SUSPECTED] if signals else []
    if flags is not None and flags[0]:
        reasons.append(INPUT_FLAGGED)
    if flags is None and not failed:
        reasons.append(MODERATION_UNAVAILABLE)
    if failed:
        reasons.append(GRADING_FAILED)
    return reasons


def quote_found(quote, answer_std):
    """Is the quote really in the answer? Whole words only, after standardising both."""
    q = standardize(quote)
    return bool(q) and f" {q} " in f" {answer_std} "


def finish(raw, text, points, misconceptions, hidden, refs, allow_llm_text=True):
    """The model's output, checked and repaired by code. Pure: no database, no cache, no LLM.

    allow_llm_text=False (moderation flagged the model's sentences, or couldn't run) keeps them from students.
    """
    answer_std = standardize(text)
    credits, evidence, quote_failures = [], [], []
    for point, item in zip(points, raw["points"]):
        credit, quote = item["credit"], item["evidence"].strip()
        if credit == "missing":
            quote = ""  # nothing to prove
        elif not quote_found(quote, answer_std):
            credit, quote = "missing", ""  # no credit without proof
            quote_failures.append(point["id"])
        credits.append(credit)
        evidence.append(quote)

    diagnosis = check_diagnosis(raw["diagnosis"], credits, set(misconceptions))
    diagnosis_source = "llm"
    if diagnosis is None:
        diagnosis, diagnosis_source = code_diagnosis(credits), "code"
    for step in ("step_from", "step_to"):
        if not quote_found(diagnosis[step], answer_std):
            diagnosis[step] = ""

    score = score_of(credits, [p["marks"] for p in points])
    is_correct = all(c == "met" for c in credits)

    # If code changed the model's grading in any way, its words may no longer match the score.
    use_llm_text = allow_llm_text and diagnosis_source == "llm" and not quote_failures
    feedback, source = pick_feedback(
        score, credits, diagnosis, raw["feedback"], use_llm_text, points, misconceptions, hidden, refs
    )
    return TextGrade(
        path="llm",
        is_correct=is_correct,
        score=score,
        feedback=feedback,
        credits=credits,
        evidence=evidence,
        diagnosis=diagnosis,
        diagnosis_source=diagnosis_source,
        feedback_source=source,
        quote_failures=quote_failures,
    )


def first_error(credits):
    """1-based point of the first error: the first wrong, else the first missing, else the first partly. 0 = all met."""
    for wanted in ("wrong", "missing", "partly"):
        for index, credit in enumerate(credits):
            if credit == wanted:
                return index + 1
    return 0


def code_diagnosis(credits):
    point = first_error(credits)
    kind = CODE_TYPE[credits[point - 1]] if point else "none"
    return {"type": kind, "point": point, "misconception_id": "", "step_from": "", "step_to": ""}


def check_diagnosis(diagnosis, credits, known_ids):
    """The model's diagnosis if it agrees with the checked credits, else None (code rebuilds it)."""
    kind, point = diagnosis["type"], diagnosis["point"]
    diagnosis = dict(diagnosis)
    if diagnosis["misconception_id"] and (kind != "misconception" or diagnosis["misconception_id"] not in known_ids):
        diagnosis["misconception_id"] = ""  # an unknown or misplaced id is dropped, not fatal
    if kind == "none":
        return diagnosis if point == 0 and all(c == "met" for c in credits) else None
    if kind == "off_topic":
        return diagnosis if point == 0 and not any(c in ("met", "partly") for c in credits) else None
    target = first_error(credits)
    if target == 0 or point != target or credits[point - 1] not in TYPE_NEEDS[kind]:
        return None
    return diagnosis


def score_of(credits, marks):
    return sum(CREDIT_VALUE[c] * m for c, m in zip(credits, marks)) / sum(marks)


def score_prefix(score):
    """0.8333 -> "8.3/10. ", 1.0 -> "10/10. " (one decimal, ".0" dropped)."""
    return messages.TEXT_SCORE_PREFIX.format(score=f"{round(score * 10, 1):g}")


def usable_text(text, limit, hidden, refs, points):
    """May a student read this LLM-written sentence? Only if every check passes."""
    text = (text or "").strip()
    if not text or len(text) > limit:
        return False
    if len(WORD.findall(text)) < MIN_WORDS:  # e.g. the model once returned "}}" as its next step
        return False
    if number_tokens(text) & hidden:  # a hidden value (e.g. Planet X's g) never reaches a student
        return False
    padded = f" {standardize(text)} "
    sources = list(refs) + [p["text"] for p in points]
    for source in sources:
        words = standardize(source)
        if len(words.split()) >= MIN_PASTE_WORDS and f" {words} " in padded:
            return False  # a pasted reference or rubric point gives the answer away
    if copies_from(text, sources):
        return False  # so does part of one: a run of words copied from it
    return True


def pick_feedback(score, credits, diagnosis, llm, use_llm_text, points, misconceptions, hidden, refs):
    """The student's feedback: score prefix + "right" + "next". Returns (text, source)."""
    right = ""
    if use_llm_text and any(c in ("met", "partly") for c in credits) and usable_text(llm["right"], MAX_RIGHT, hidden, refs, points):
        right = llm["right"].strip()

    stored = misconceptions.get(diagnosis["misconception_id"], {}).get("feedback", "")
    point = diagnosis["point"]
    hint = points[point - 1]["hint"] if point else ""
    if stored:
        nxt, source = stored, "misconception"
    elif use_llm_text and usable_text(llm["next"], MAX_NEXT, hidden, refs, points):
        nxt, source = llm["next"].strip(), "llm"
    elif hint:
        nxt, source = hint, "hint"
    elif diagnosis["type"] == "none":
        nxt, source = messages.TEXT_EXACT_MATCH, "fallback"
    else:
        nxt, source = messages.TEXT_FALLBACK, "fallback"
    return score_prefix(score) + " ".join(part for part in (right, nxt) if part), source


def cache_key(question, answer_std, instructions, model, points):
    """Any change to the answer, prompt, model, points, references or metadata gives a new key."""
    source = [
        answer_std,
        hashlib.sha256(instructions.encode("utf-8")).hexdigest(),
        model,
        [p["text"] for p in points],
        references(question),
        metadata_data(question),
    ]
    digest = hashlib.sha256(json.dumps(source, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    return f"grade_text:{digest}"
