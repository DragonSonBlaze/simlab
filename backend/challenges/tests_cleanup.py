from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from .models import Attempt, Challenge, Question, Simulation


class CleanupTestDataTests(TestCase):
    """The cleanup command only deletes test challenges, and only with --yes."""

    fixtures = ["examples"]  # the seeded sims and the placeholder challenge (id 1)

    def setUp(self):
        sim = Simulation.objects.get(pk=1)
        self.e2e = Challenge.objects.create(title="[e2e] Gravity on Planet X", simulation=sim, status="ready")
        question = Question.objects.create(challenge=self.e2e, prompt="Q", answer_type="numeric", answer=1.0)
        Attempt.objects.create(question=question, response="1")
        self.real = Challenge.objects.create(title="Gravity on Planet X", simulation=sim, status="ready")

    def run_command(self, *args):
        out = StringIO()
        call_command("cleanup_test_data", *args, stdout=out)
        return out.getvalue()

    def test_dry_run_deletes_nothing(self):
        out = self.run_command()
        self.assertIn("[e2e] Gravity on Planet X", out)
        self.assertIn("1 questions, 1 attempts", out)
        self.assertTrue(Challenge.objects.filter(pk=self.e2e.pk).exists())

    def test_default_deletes_only_e2e_challenges(self):
        self.run_command("--yes")
        self.assertFalse(Challenge.objects.filter(pk=self.e2e.pk).exists())
        self.assertFalse(Attempt.objects.exists())  # cascaded with its question
        self.assertTrue(Challenge.objects.filter(pk=self.real.pk).exists())
        self.assertTrue(Challenge.objects.filter(pk=1).exists())

    def test_all_authored_keeps_only_the_seeded_examples(self):
        self.run_command("--all-authored", "--yes")
        self.assertEqual(list(Challenge.objects.values_list("pk", flat=True)), [1])
        self.assertEqual(Simulation.objects.count(), 5)

    def test_nothing_to_delete(self):
        self.run_command("--all-authored", "--yes")
        self.assertIn("Nothing to delete.", self.run_command())
