from django.core.management.base import BaseCommand, CommandError

from challenges.eval_cases import CaseFileError
from challenges.evaluation import delete_run, results_diagnosis_agreement, run_evaluation
from challenges.models import EvalRun


def percent(value):
    return "–" if value is None else f"{round(value * 100)}%"


def credits_text(credits):
    """{"1": "met", "2": "partly"} -> "[met, partly]", in point order."""
    credits = credits or {}
    return "[" + ", ".join(credits[k] for k in sorted(credits, key=int)) + "]"


class Command(BaseCommand):
    help = "Run the eval of an LLM task (grade_text, metadata_algebra or grade_algebra) against its hand-labelled cases, or delete a run."

    def add_arguments(self, parser):
        parser.add_argument("task", nargs="?")
        parser.add_argument("--prompt", help="the prompt path, e.g. prompts/grade_text_v2 (default: the stage's)")
        parser.add_argument("--model", help="the model (default: the stage's)")
        parser.add_argument("--label", default="")
        parser.add_argument("--notes", default="")
        parser.add_argument("--judge", action="store_true", help="also judge each LLM feedback (needs evals/judges/feedback_v1.md)")
        parser.add_argument("--limit", type=int, help="run only the first N cases")
        parser.add_argument("--delete", type=int, metavar="RUN_ID", help="delete a run and its LLM calls")

    def handle(self, *args, **options):
        if options["delete"] is not None:
            try:
                calls = delete_run(options["delete"])
            except EvalRun.DoesNotExist:
                raise CommandError(f"There is no run {options['delete']}.")
            self.stdout.write(f"Deleted run {options['delete']} and its {calls} LLM calls.")
            return

        run_options = {key: options[key] for key in ("prompt", "model", "label", "notes", "judge", "limit")}
        try:
            runs = run_evaluation(options["task"], **run_options)
        except (ValueError, CaseFileError) as error:  # CaseFileError is a ValueError; named for clarity
            raise CommandError(str(error))
        for run in runs:
            self.summary(run)

    def summary(self, run):
        results = list(run.results.order_by("id"))
        self.stdout.write(f"Run {run.id} ({run.label}): passed {run.passed}/{run.total}")
        if run.task != "grade_text":
            from challenges.eval_views import task_metrics

            name = "two calls agree, both right" if run.task == "metadata_algebra" else "step agreement"
            self.stdout.write(f"{name} {percent(run.score)}")
            for key, value in task_metrics(run.task, results).items():
                self.stdout.write(f"{key}: {percent(value) if isinstance(value, float) else value}")
            for result in results:
                if not result.passed:
                    failed = [k for k, ok in (result.output.get("checks") or {}).items() if not ok]
                    calls = result.output.get("calls") or []
                    detail = failed or [c.get("model_answer") or c.get("error") for c in calls]
                    self.stdout.write(f"  {result.case} failed: {detail}")
            return
        self.stdout.write(f"point agreement {percent(run.score)}")
        self.stdout.write(f"diagnosis agreement {percent(results_diagnosis_agreement(results))}")
        for result in results:
            if not result.passed:
                self.stdout.write(
                    f"  {result.case} [{result.input.get('type')}] expected {credits_text(result.expected.get('credits'))} "
                    f"got {credits_text(result.output.get('credits'))} ({result.output.get('path')})"
                )
