"""manage.py evaluate_examples, with the fake model: it must refuse without --yes, make the calls with it, print the
report and save nothing but the LLMCall rows. Nothing here reaches OpenAI."""

import io
import json
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from ..models import Challenge, LLMCall, Question, Simulation
from .bank import load_bank
from .fakes import FakeLLM


class AnswerEveryExample(FakeLLM):
    """The honest fake, for whichever example the request is about (found by the simulation's title)."""

    def __call__(self, **request):
        title = json.loads(request["input"])["simulation"]["title"]
        self.example = next(e for e in load_bank() if e["simulation"]["title"] == title)
        return super().__call__(**request)


@override_settings(LLM_CALLS_IN_TESTS=True)
class EvaluateExamplesTests(TestCase):
    fixtures = ["examples"]

    def run_command(self, *args, fake=None):
        out = io.StringIO()
        with mock.patch("openai.OpenAI") as client_class:
            self.fake = fake or AnswerEveryExample()
            client_class.return_value.with_options.return_value.responses.create.side_effect = self.fake
            self.client_class = client_class
            call_command("evaluate_examples", *args, stdout=out)
        return out.getvalue()

    def test_without_yes_it_only_says_what_it_would_do(self):
        out = self.run_command()
        self.assertIn("10 to 15 calls", out)
        self.assertIn("Run it again with --yes", out)
        self.assertEqual(self.client_class.call_count, 0)
        self.assertEqual(LLMCall.objects.count(), 0)

    def test_with_yes_it_runs_pass_a_and_pass_b_for_each_example_and_prints_the_report(self):
        out = self.run_command("--yes")
        self.assertEqual([stage for stage, _ in self.fake.calls], ["evaluate_solve", "evaluate_audit"] * 5, "ten calls")
        self.assertEqual(LLMCall.objects.count(), 10)
        for title in [e["simulation"]["title"] for e in load_bank()]:
            self.assertIn(f"{title}: evaluated", out)
        self.assertEqual(out.count("kept, Strong 9"), 15)
        self.assertEqual(out.count("challenge: Kept (grade 9)"), 5)
        self.assertIn("10 calls (0 failed)", out)
        self.assertIn("prompts solve_blind_v1 / audit_challenge_v1", out)

    def test_one_candidate_per_question_is_sent(self):
        self.run_command("--yes", "--only", "faraday")
        payload = self.fake.calls[0][1]
        self.assertEqual([c["id"] for c in payload["candidates"]], ["c1", "c2", "c3"])
        self.assertEqual(len(self.fake.calls), 2)

    def test_it_saves_nothing_but_the_llm_call_rows(self):
        before = (Simulation.objects.count(), Challenge.objects.count(), Question.objects.count())
        self.run_command("--yes")
        self.assertEqual((Simulation.objects.count(), Challenge.objects.count(), Question.objects.count()), before)

    def test_json_prints_the_whole_report(self):
        out = self.run_command("--yes", "--only", "pendulum", "--json", "--seed", "5")
        report = json.loads(out[: out.rindex("\n\n")])  # the report, then a blank line and the totals
        self.assertEqual(report["versions"]["seed"], 5)
        self.assertEqual(report["status"], "evaluated")

    def test_an_example_with_no_simulation_in_the_database_is_skipped(self):
        Simulation.objects.filter(title__icontains="Charges").delete()
        out = self.run_command("--yes", "--only", "charges")
        self.assertIn("no simulation with this title in the database; skipped", out)
        self.assertEqual(self.fake.calls, [])

    def test_a_title_that_matches_nothing_is_an_error(self):
        with self.assertRaises(CommandError):
            self.run_command("--yes", "--only", "no such sim")

    def test_a_failed_call_is_shown_as_not_evaluated(self):
        fake = AnswerEveryExample()
        fake.script["evaluate_solve"] = [RuntimeError("never raised: the net turns it into a failed pass")]
        with self.settings(GENERATOR_NET_IN_TESTS=True), self.assertLogs("challenges", "ERROR"):
            out = self.run_command("--yes", "--only", "faraday", fake=fake)
        self.assertIn("pass_a_failed", out)
        self.assertIn("not evaluated", out)
        self.assertIn("challenge: Not evaluated (not graded); pass A failed", out)
        self.assertNotIn("challenge: Kept", out)
