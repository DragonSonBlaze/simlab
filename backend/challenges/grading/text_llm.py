"""The text grader's one LLM call, and the code that checks it.

The model judges each rubric point (met / partly / missing / wrong) with a quote, names the first
error, and drafts feedback. Code then checks every quote, rebuilds the diagnosis if it doesn't fit the
credits, computes the score (the model never outputs a number), and picks what the student reads:
a stored misconception feedback → the model's sentence if it passes the checks → the point's hint →
a fixed fallback. A wrongly numbered output, or a credited point whose quote isn't in the answer, gets
complete_json's one retry; everything else is repaired. If the retry fails too, the answer is saved
ungraded: not graded beats a wrong low score.

Guardrails (challenges/guardrails/): the answer is screened for injection, and the model's two sentences
go through the output guard (guardrails/output.py): code checks per sentence, then one moderation
request that also carries the student's answer. Flagged or unchecked model text is never shown (fail
closed). An injection hit, a flagged answer, an unchecked answer or a failed call marks the attempt for
the teacher's review; the student still gets the grade.
"""

import hashlib
import json

from django.conf import settings
from django.core.cache import cache

from ..checks import fmt
from ..guardrails import GRADING_FAILED, INJECTION_SUSPECTED, INPUT_FLAGGED, MODERATION_UNAVAILABLE
from ..guardrails.injection import screen
from ..guardrails.output import (
    GRADE_NEXT,
    GRADE_NEXT_ALL_MET,
    GRADE_RIGHT,
    STUDENT_INPUT,
    OutputContext,
    OutputItem,
    by_key,
    check_outputs,
    context_for,
    unavailable,
)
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
# The limits on the model's sentences (200 for "right", 300 for "next", at least three real words, no
# digits, no copied reference) are the output guard's policies GRADE_RIGHT and GRADE_NEXT.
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


def validator(point_count, answer_std=None):
    """What counts as malformed (worth complete_json's one retry).

    - the points aren't numbered 1..n in order
    - with the standardised answer: a point credited met, partly or wrong whose quote is empty or isn't
      in the answer. A second chance is cheaper than a wrong grade; if the retry fails too, the answer is
      saved ungraded (grading_failed) rather than marked down for the model's mistake.
    """

    def validate(result):
        points = result.get("points") or []
        ids = [p.get("id") for p in points]
        if ids != list(range(1, point_count + 1)):
            raise ValueError(f"points must be numbered 1..{point_count} in order")
        if answer_std is None:
            return
        for point in points:
            if point.get("credit") in ("met", "partly", "wrong") and not quote_found(point.get("evidence", ""), answer_std):
                raise ValueError(f"point {point['id']}: the quote isn't in the answer")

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
            validate=validator(len(points), answer_std),
            model=model,
            challenge=question.challenge if question.challenge_id else None,
            eval_run=eval_run,
        )
    except LLMError as error:
        reasons = review_reasons(signals, False, failed=True)
        return TextGrade(
            path="failed", feedback=messages.NOT_GRADED, error=str(error), review_reasons=reasons, injection_signals=signals
        )

    # The output guard: code checks on the model's two sentences, then ONE moderation request that also
    # carries the student's answer (for the teacher; it's never rejected or shown).
    judged = judge(raw, text, points, misconceptions)
    challenge = question.challenge if question.challenge_id else None
    context = context_for(question, challenge.simulation if challenge else None, hidden=hidden)
    items = [OutputItem("student_answer", text, STUDENT_INPUT)] + feedback_items(raw["feedback"], judged["diagnosis"])
    verdicts = check_outputs(items, context, challenge=challenge, eval_run=eval_run)
    answer_verdict, sentences = verdicts[0], verdicts[1:]
    down = unavailable(verdicts)
    # Fail closed: if moderation couldn't run, or flagged either sentence, neither sentence is shown.
    output_ok = not down and not any(v.moderation for v in sentences)
    grade = assemble(judged, raw, points, misconceptions, sentences, allow_llm_text=output_ok)
    grade.injection_signals = signals
    grade.moderation = {"input": None, "output": None} if down else {"input": answer_verdict.moderation, "output": not output_ok}
    grade.review_reasons = review_reasons(signals, None if down else answer_verdict.moderation)
    # Only an "llm" grade is ever cached, and never one made while moderation was down: its feedback
    # was made plainer on purpose, and the answer itself was never checked.
    if use_cache and not down:
        cache.set(key, grade.to_dict(), CACHE_SECONDS)
    return grade


def review_reasons(signals, answer_flag, failed=False):
    """Why a teacher should look at this answer, in a fixed order (guardrails.REVIEW_LABELS).

    answer_flag: moderation's verdict on the student's answer: True flagged, False clean, None couldn't run.
    """
    reasons = [INJECTION_SUSPECTED] if signals else []
    if answer_flag:
        reasons.append(INPUT_FLAGGED)
    if answer_flag is None and not failed:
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

    The output guard runs its code checks here (no moderation). allow_llm_text=False keeps the model's
    sentences from students whatever the checks say (moderation flagged them, or couldn't run).
    """
    judged = judge(raw, text, points, misconceptions)
    context = OutputContext(hidden_numbers=set(hidden), leak_sources=list(refs) + [p["text"] for p in points])
    sentences = check_outputs(feedback_items(raw["feedback"], judged["diagnosis"]), context, moderate=False)
    return assemble(judged, raw, points, misconceptions, sentences, allow_llm_text)


def feedback_items(llm, diagnosis):
    """The model's two sentences, each with its policy. "next" must confirm when every point is met."""
    next_policy = GRADE_NEXT_ALL_MET if diagnosis["type"] == "none" else GRADE_NEXT
    return [OutputItem("feedback.right", llm["right"], GRADE_RIGHT), OutputItem("feedback.next", llm["next"], next_policy)]


def judge(raw, text, points, misconceptions):
    """Credits, quotes, diagnosis and score, checked by code. The grading half of finish()."""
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

    return {
        "credits": credits,
        "evidence": evidence,
        "quote_failures": quote_failures,
        "diagnosis": diagnosis,
        "diagnosis_source": diagnosis_source,
        "score": score_of(credits, [p["marks"] for p in points]),
        "is_correct": all(c == "met" for c in credits),
    }


def assemble(judged, raw, points, misconceptions, sentences, allow_llm_text=True):
    """The TextGrade: the judgement plus the feedback, using the guard's verdicts on the model's sentences."""
    verdicts = by_key(sentences)
    # If code changed the model's grading in any way, its words may no longer match the score.
    use_llm_text = allow_llm_text and judged["diagnosis_source"] == "llm" and not judged["quote_failures"]
    feedback, source = pick_feedback(
        judged["score"], judged["credits"], judged["diagnosis"], verdicts, use_llm_text, points, misconceptions
    )
    right, nxt = verdicts["feedback.right"], verdicts["feedback.next"]
    return TextGrade(
        path="llm",
        is_correct=judged["is_correct"],
        score=judged["score"],
        feedback=feedback,
        credits=judged["credits"],
        evidence=judged["evidence"],
        diagnosis=judged["diagnosis"],
        diagnosis_source=judged["diagnosis_source"],
        feedback_source=source,
        quote_failures=judged["quote_failures"],
        # Why a sentence was held back, in the guard's codes. An empty "right" is normal ("" when
        # nothing is met), so it's only reported when the model wrote one.
        output_problems={"right": right.problems if right.text else [], "next": nxt.problems},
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


def pick_feedback(score, credits, diagnosis, verdicts, use_llm_text, points, misconceptions):
    """The student's feedback: score prefix + "right" + "next". Returns (text, source).

    verdicts: the output guard's verdicts on the model's sentences, by key ("feedback.right", "feedback.next").
    """
    right = ""
    if use_llm_text and any(c in ("met", "partly") for c in credits) and verdicts["feedback.right"].ok:
        right = verdicts["feedback.right"].text

    stored = misconceptions.get(diagnosis["misconception_id"], {}).get("feedback", "")
    point = diagnosis["point"]
    hint = points[point - 1]["hint"] if point else ""
    if stored:
        nxt, source = stored, "misconception"
    elif use_llm_text and verdicts["feedback.next"].ok:
        nxt, source = verdicts["feedback.next"].text, "llm"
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
