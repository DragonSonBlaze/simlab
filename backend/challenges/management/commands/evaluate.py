from django.core.management.base import BaseCommand, CommandError

from challenges.evaluation import run_evaluation


class Command(BaseCommand):
    help = "Run the evaluation of the LLM tasks."

    def add_arguments(self, parser):
        parser.add_argument("task", nargs="?")

    def handle(self, *args, **options):
        try:
            result = run_evaluation(options["task"])
        except NotImplementedError:
            raise CommandError("Evaluation is not implemented yet.")
        if result is not None:
            self.stdout.write(str(result))
