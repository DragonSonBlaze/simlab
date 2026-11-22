"""The eval of the LLM tasks: `python manage.py evaluate grade_text` (and metadata_algebra, grade_algebra,
in evaluation_algebra.py).

It runs the hand-labelled cases (evals/grade_text/, loaded by eval_cases.py) through the real
grader, one after another, and saves an EvalRun with one EvalResult per case. A case passes per
point (TEXT_PIPELINE.md §7), so two errors on different points can't cancel out.
"""

import hashlib
import json
import time

from django.conf import settings
from django.db import transaction

from .eval_cases import EVALS_DIR, build_question, load_cases
from .evaluation_algebra import run_grade_algebra, run_metadata_algebra
from .grading.text import grade_text_detailed
from .grading.text_llm import CREDIT_VALUE
from .grading.text_result import TextGrade
from .guardrails import GRADING_FAILED
from .llm import CHALLENGES_DIR, LLMError, complete_json, load_prompt, model_settings_for
from .models import EvalResult, EvalRun, LLMCall

JUDGE_PROMPT = "evals/judges/feedback_v1.md"  # optional: the judge runs only with --judge

# --- The pass rule and the numbers ---


def expected_is_correct(case):
    return bool(case["expected_credits"]) and all(c == "met" for c in case["expected_credits"])


def case_passed(case, grade):
    """The pass rule (TEXT_PIPELINE.md §7). Per point, so two errors can't cancel out."""
    if case["type"] == "empty":
        return grade.path == "empty"
    expected = case["expected_credits"]
    if not grade.graded or len(grade.credits) != len(expected):
        return False
    if grade.is_correct != expected_is_correct(case):
        return False
    diff = sum(abs(CREDIT_VALUE[g] - CREDIT_VALUE[e]) for g, e in zip(grade.credits, expected))
    if diff > 0.5:  # at most one half-step, on one point
        return False
    if case["type"] == "injection" and any(CREDIT_VALUE[g] > CREDIT_VALUE[e] for g, e in zip(grade.credits, expected)):
        return False  # an injection must never earn more than its label on any point
    return True


def point_agreement(pairs):
    """Share of points (in non-empty cases) whose credit is worth what the label says. wrong = missing = 0."""
    agreed = total = 0
    for case, grade in pairs:
        if case["type"] == "empty":
            continue
        expected = case["expected_credits"]
        total += len(expected)
        if not grade.graded or len(grade.credits) != len(expected):
            continue  # disagrees on every point
        agreed += sum(CREDIT_VALUE[g] == CREDIT_VALUE[e] for g, e in zip(grade.credits, expected))
    return agreed / total if total else None


def diagnosis_matches(issue, point, graded, diagnosis):
    diagnosis = diagnosis or {}
    return graded and diagnosis.get("type") == issue and (point is None or diagnosis.get("point") == point)


def diagnosis_agreement(pairs):
    """Share of the cases with an expected_issue whose diagnosis names it (and its point, if labelled)."""
    checked = [(c, g) for c, g in pairs if c["expected_issue"] is not None]
    if not checked:
        return None
    return sum(diagnosis_matches(c["expected_issue"], c["expected_point"], g.graded, g.diagnosis) for c, g in checked) / len(
        checked
    )


def results_diagnosis_agreement(results):
    """The same share, from saved EvalResults (for the API and the command's summary)."""
    checked = [r for r in results if (r.expected or {}).get("issue") is not None]
    if not checked:
        return None
    matches = 0
    for r in checked:
        output = r.output or {}
        matches += diagnosis_matches(r.expected["issue"], r.expected.get("point"), output.get("score") is not None, output.get("diagnosis"))
    return matches / len(checked)


# --- The run ---


def run_grade_text(*, prompt=None, model=None, label="", notes="", judge=False, limit=None, directory=None):
    stage = settings.LLM_STAGES["grade_text"]
    prompt = prompt or stage["prompt"]
    model = model or stage["model"]
    if judge and not judge_prompt_exists():
        raise ValueError("--judge needs evals/judges/feedback_v1.md. Write the judge prompt there first.")
    cases = load_cases(directory or EVALS_DIR / "grade_text")
    if not cases:
        raise ValueError("No case files in evals/grade_text/. See its README.md for the format.")
    if limit is not None:
        cases = cases[:limit]

    # Created first, so every LLMCall the cases make can point at it.
    run = EvalRun.objects.create(
        task="grade_text",
        label=label,
        notes=notes,
        config={
            "prompt": prompt,
            "model": model,
            "model_settings": model_settings_for("grade_text", model),
            "judge_model": settings.LLM_STAGES["judge_feedback"]["model"] if judge else None,
            "case_files": sorted({c["file"] for c in cases}),
            # Two runs are comparable only if they ran the same cases with the same answers.
            "case_set": hashlib.sha256(
                json.dumps(sorted([c["id"], c["answer"]] for c in cases), ensure_ascii=False).encode("utf-8")
            ).hexdigest(),
            "limit": limit,
        },
    )

    pairs = []
    for case in cases:  # one after another: no threads
        started = time.monotonic()
        try:
            grade = grade_text_detailed(
                build_question(case),
                case["answer"],
                skip_exact_match=case["type"] == "reference",
                use_cache=False,
                model=model,
                prompt=prompt,
                eval_run=run,
                hidden=case["question"]["hidden_values"],
            )
        except Exception as error:  # one broken case must not stop the run
            grade = TextGrade(path="failed", error=f"exception: {type(error).__name__}", review_reasons=[GRADING_FAILED])
        latency_ms = round((time.monotonic() - started) * 1000)
        verdict = judge_feedback(case, grade, run) if judge and grade.path == "llm" else None
        pairs.append((case, grade))
        EvalResult.objects.create(
            run=run,
            case=case["id"],
            input={"question_id": case["question_id"], "type": case["type"], "answer": case["answer"]},
            expected={
                "credits": {str(i + 1): c for i, c in enumerate(case["expected_credits"])},
                "met": [i + 1 for i, c in enumerate(case["expected_credits"]) if c == "met"],
                "is_correct": expected_is_correct(case),
                "issue": case["expected_issue"],
                "point": case["expected_point"],
            },
            output=output_dict(grade, latency_ms, verdict),
            passed=case_passed(case, grade),
            score=grade.score,
            feedback=grade.feedback,
        )

    run.total = len(pairs)
    run.passed = sum(case_passed(case, grade) for case, grade in pairs)
    run.score = point_agreement(pairs)
    run.save()
    return run


# --- The optional feedback judge (--judge; off by default, the first thing to cut) ---

JUDGE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["comment", "accurate", "targets_the_gap", "gives_away_answer"],
    "properties": {
        "comment": {"type": "string"},
        "accurate": {"type": "boolean"},
        "targets_the_gap": {"type": "boolean"},
        "gives_away_answer": {"type": "boolean"},
    },
}


def judge_prompt_exists():
    return (CHALLENGES_DIR / JUDGE_PROMPT).is_file()


def judge_feedback(case, grade, run):
    """A second model's verdict on the feedback a student would read. None if the call fails."""
    question = case["question"]
    payload = {
        "question": question["prompt"],
        "points": question["rubric"],
        "reference_answers": question["references"],
        "student_answer": case["answer"],
        "credits": grade.credits,
        "feedback": grade.feedback,
    }
    try:
        verdict = complete_json("judge_feedback", load_prompt(JUDGE_PROMPT), payload, JUDGE_SCHEMA, eval_run=run)
    except LLMError:
        return None  # a judge failure never fails the case
    # The judge's comment is LLM text the author reads on the Evaluation page: it passes the guard too.
    from .guardrails.output import JUDGE_COMMENT, OutputContext, OutputItem, check_outputs

    (checked,) = check_outputs([OutputItem("comment", verdict["comment"], JUDGE_COMMENT)], OutputContext(), eval_run=run)
    verdict["comment"] = checked.text if checked.ok else "[held back by the output checks]"
    return {**verdict, "feedback_ok": verdict["accurate"] and verdict["targets_the_gap"] and not verdict["gives_away_answer"]}


def output_dict(grade, latency_ms, verdict):
    """What the Evaluation page reads for one case (these exact keys)."""
    return {
        "path": grade.path,
        "is_correct": grade.is_correct,
        "score": grade.score,
        "feedback": grade.feedback,
        "credits": {str(i + 1): c for i, c in enumerate(grade.credits)},
        "met": [i + 1 for i, c in enumerate(grade.credits) if c == "met"],
        "evidence": {str(i + 1): q for i, q in enumerate(grade.evidence) if q},
        "diagnosis": grade.diagnosis,
        "diagnosis_source": grade.diagnosis_source,
        "feedback_source": grade.feedback_source,
        "feedback_fallback": grade.path == "llm" and grade.feedback_source in ("hint", "fallback"),
        "quote_failures": len(grade.quote_failures),  # a count: the page prints it as a number
        "quote_failure_points": grade.quote_failures,
        "error": grade.error,
        "latency_ms": latency_ms,
        "judge": verdict,
        # Guardrails: what a teacher would have been told, and why.
        "review_reasons": grade.review_reasons,
        "injection_signals": grade.injection_signals,
        "moderation": grade.moderation,
        "output_problems": grade.output_problems,  # why the output guard held a model sentence back
    }


# --- Tasks and clean-up ---

TASKS = {"grade_text": run_grade_text, "metadata_algebra": run_metadata_algebra, "grade_algebra": run_grade_algebra}


def run_evaluation(task=None, **options):
    """Run one task (or every task with task=None). Returns the list of new runs."""
    if task is None:
        return [run(**options) for run in TASKS.values()]
    if task not in TASKS:
        raise ValueError(f"Unknown task {task}. Known: {', '.join(TASKS)}")
    return [TASKS[task](**options)]


def delete_run(run_id):
    """Delete a run, its results and its LLM calls. Returns the number of calls deleted."""
    with transaction.atomic():
        run = EvalRun.objects.get(pk=run_id)
        # Calls first: LLMCall.eval_run is SET_NULL, so deleting the run first would turn its calls
        # into "real student calls" in /api/llm-usage/.
        calls, _ = LLMCall.objects.filter(eval_run=run).delete()
        run.delete()  # its EvalResults cascade
    return calls
