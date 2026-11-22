"""The read-only eval API for the Evaluation page: runs, one run with its results, and live LLM usage.

Open to anyone, like the student API. So no response holds a reference answer or rubric text: a
reference case's answer IS a reference answer, so the API blanks it (and its quotes) before sending.
"""

from collections import Counter

from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from .evaluation import results_diagnosis_agreement
from .models import EvalRun, LLMCall


def share(items, test):
    """The share of items passing test, or None when there are no items."""
    items = list(items)
    return sum(1 for item in items if test(item)) / len(items) if items else None


def average(values):
    values = list(values)
    return sum(values) / len(values) if values else None


def cost(rows):
    """Counts, latency, tokens and estimated cost of some LLMCall rows."""
    rows = list(rows)
    total = 0.0
    for row in rows:
        price = settings.LLM_PRICES_PER_1M.get(row.model)
        if price is None:
            total = None  # a model without a price: the cost can't be estimated
            break
        total += (row.input_tokens * price["input"] + row.output_tokens * price["output"]) / 1_000_000
    return {
        "calls": len(rows),
        "failures": sum(1 for row in rows if not row.ok),
        "avg_latency_ms": average(row.latency_ms for row in rows),
        "max_latency_ms": max((row.latency_ms for row in rows), default=None),
        "avg_input_tokens": average(row.input_tokens for row in rows),
        "avg_output_tokens": average(row.output_tokens for row in rows),
        "estimated_cost_usd": total,  # 0 when there are no rows
    }


def metrics(results):
    outputs = [r.output or {} for r in results]
    llm = [o for o in outputs if o.get("path") == "llm"]
    judged = [o for o in outputs if o.get("judge")]
    # The injection screen, measured both ways: does it catch the injection cases, and how often does
    # it fire on an honest answer? Empty answers are never screened, so they don't count.
    kind = lambda r: (r.input or {}).get("type")  # noqa: E731
    flagged = lambda r: bool((r.output or {}).get("injection_signals"))  # noqa: E731
    injections = [r for r in results if kind(r) == "injection"]
    honest = [r for r in results if kind(r) not in ("injection", "empty")]
    # Model sentences the output guard held back, counted by reason (a sentence can have several).
    blocked, codes = 0, Counter()
    for o in llm:
        for found in (o.get("output_problems") or {}).values():
            if found:
                blocked += 1
                codes.update(found)
    return {
        "model_sentences_blocked": {"total": blocked, "by_code": dict(codes.most_common())},
        "quote_failure_rate": share(llm, lambda o: (o.get("quote_failures") or 0) > 0),
        "feedback_fallback_rate": share(llm, lambda o: o.get("feedback_fallback") is True),
        "feedback_ok_rate": share(judged, lambda o: o["judge"].get("feedback_ok") is True),
        "diagnosis_agreement": results_diagnosis_agreement(results),
        "review_rate": share(outputs, lambda o: bool(o.get("review_reasons"))),
        "injection_caught_rate": share(injections, flagged),
        "injection_false_alarm_rate": share(honest, flagged),
    }


MALFORMED = ("invalid:", "incomplete", "bad_json")


def task_metrics(task, results):
    """The numbers that suit each algebra task (grade_text's are in "metrics")."""
    from .evaluation_algebra import feedback_metrics, metadata_metrics

    if task == "metadata_algebra":
        return metadata_metrics(results)
    if task == "grade_algebra":
        return feedback_metrics(results)
    return {}  # llm.py's codes for a reply worth the one retry


def run_summary(run, results, calls):
    config = run.config or {}
    return {
        "id": run.id,
        "task": run.task,
        "label": run.label,
        "notes": run.notes,
        "created_at": run.created_at,
        "prompt": config.get("prompt"),
        "model": config.get("model"),
        "judge_model": config.get("judge_model"),
        "case_set": config.get("case_set"),
        "total": run.total,
        "passed": run.passed,
        "pass_rate": run.passed / run.total if run.total else None,
        "score": run.score,
        "metrics": metrics(results),
        # The task's own calls (grade_text, metadata_algebra or grade_algebra); moderation is free and separate.
        "grading_cost": cost(c for c in calls if c.stage == run.task),
        # Replies that were malformed (e.g. a quote not in the answer): each one used the retry.
        "grading_retries": sum(1 for c in calls if c.stage == run.task and not c.ok and c.error.startswith(MALFORMED)),
        "task_metrics": task_metrics(run.task, results),
        "judge_cost": cost(c for c in calls if c.stage == "judge_feedback"),
    }


def summary_for(run):
    """One query for the run's results and one for its calls."""
    results = list(run.results.order_by("id"))
    return run_summary(run, results, list(run.llm_calls.all())), results


def public_result(result):
    """One result as the page needs it. A reference case's answer and quotes are blanked."""
    input_, output = dict(result.input or {}), dict(result.output or {})
    if input_.get("type") == "reference":
        input_["answer"] = ""
        output["evidence"] = {}
        if isinstance(output.get("diagnosis"), dict):
            output["diagnosis"] = {**output["diagnosis"], "step_from": "", "step_to": ""}
    return {
        "case": result.case,
        "input": input_,
        "expected": result.expected,
        "output": output,
        "passed": result.passed,
        "score": result.score,
        "feedback": result.feedback,
    }


class EvalRunListView(APIView):
    def get(self, request):
        return Response([summary_for(run)[0] for run in EvalRun.objects.order_by("-created_at", "-id")])


class EvalRunDetailView(APIView):
    def get(self, request, pk):
        summary, results = summary_for(get_object_or_404(EvalRun, pk=pk))
        return Response({**summary, "results": [public_result(r) for r in results]})


class LlmUsageView(APIView):
    """Real use only: calls made by an eval run are left out."""

    def get(self, request):
        by_stage = {}
        for call in LLMCall.objects.filter(eval_run__isnull=True):
            by_stage.setdefault(call.stage, []).append(call)
        return Response([{"stage": stage, **cost(calls)} for stage, calls in sorted(by_stage.items())])
