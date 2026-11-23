"""report.py: the plain dict a run stores (EVALUATE_CALL §7)."""

import json

from django.conf import settings

from . import report
from .evaluate import evaluate, evaluate_report
from .tests_evaluate import EvaluateBase, drop, quote_of, timeout


class ReportTests(EvaluateBase):
    def make(self):
        return evaluate_report(self.simulation_, self.reply_, self.slots_, self.gated, seed=7)

    def test_the_report_is_json_safe_and_has_every_section(self):
        made = self.make()
        self.assertEqual(json.loads(json.dumps(made)), made)
        self.assertEqual(list(made), ["status", "error", "plan", "slots", "candidates", "challenge", "calls", "pass_a_failures", "pass_b_failures", "counts", "versions"])

    def test_a_failed_pass_keeps_the_last_reply_it_refused_and_a_good_run_keeps_none(self):
        made = self.make()
        self.assertEqual((made["pass_a_failures"], made["pass_b_failures"]), ([], []))
        bad = lambda payload, honest: honest["questions"][0]["answer"].update(grade=11) or honest
        self.fake.script["evaluate_audit"] = [bad, bad]
        made = self.make()
        self.assertEqual(made["pass_a_failures"], [])
        (failure,) = made["pass_b_failures"]
        self.assertEqual(failure["call"], 1)
        self.assertTrue(failure["error"].startswith("invalid: c1: answer's grade must be a whole number from 1 to 10"), failure["error"])
        self.assertIn('"grade": 11', failure["reply_excerpt"])
        self.assertLessEqual(len(failure["reply_excerpt"]), 4003)
        self.assertEqual(json.loads(json.dumps(made)), made)
        broken = lambda payload, honest: {"candidates": honest["candidates"][:-1]}
        self.fake.script["evaluate_solve"] = [broken, broken]
        made = self.make()
        (failure,) = made["pass_a_failures"]
        self.assertTrue(failure["error"].startswith("invalid: c5 not answered") or failure["error"].startswith("invalid:"), failure["error"])
        self.assertTrue(failure["reply_excerpt"].startswith('{"candidates"'))
        self.assertEqual(made["pass_b_failures"], [], "pass B never ran")

    def test_per_slot(self):
        made = self.make()
        self.assertEqual([(s["slot"], s["status"], s["chosen"], s["overall"], s["display"], s["set_by"]) for s in made["slots"]], [
            (1, "kept", "c1", 9, "Strong", ["answer", "sim_can_show_it", "question", "options_as_a_set", "option of option 0", "feedback of option 0", "option of option 1", "feedback of option 1", "option of option 2", "feedback of option 2", "option of option 3", "feedback of option 3"]),
            (2, "kept", "c3", 9, "Strong", ["answer", "sim_can_show_it", "question"]),
            (3, "kept", "c5", 9, "Strong", ["answer", "sim_can_show_it", "question"]),
        ])

    def test_per_candidate_everything_about_a_kept_one(self):
        made = self.make()
        first = next(c for c in made["candidates"] if c["id"] == "c1")
        self.assertEqual((first["slot"], first["index"], first["answer_type"], first["status"]), (1, 0, "choice", "kept"))
        self.assertEqual(first["permutation"], sorted(first["permutation"], key=first["permutation"].index))
        self.assertEqual(sorted(first["permutation"]), [0, 1, 2, 3])
        self.assertEqual(first["pass_a"]["comparison"], "agreed")
        self.assertEqual(first["pass_a"]["facts"][0]["verified"], True)
        self.assertEqual(first["pass_b"]["resolution"], "agreed")
        answer = first["pass_b"]["parts"]["answer"]
        self.assertEqual((answer["given"], answer["grade"], answer["confidence"], answer["fix"]), (9, 9, "high", ""))
        self.assertEqual(answer["checks"][0], {"criterion": "key_follows_from_card", "core": True, "met": "yes", "quote": "", "verified": None, "counts_as": "yes", "missing": False})
        self.assertIn("reason", answer)
        self.assertEqual(first["flags"], [])
        twin = next(c for c in made["candidates"] if c["id"] == "c2")
        self.assertEqual((twin["status"], twin["pass_b"], twin["pass_a"]["comparison"]), ("not_chosen", None, "agreed"))

    def test_the_gate_rejected_candidates_are_listed(self):
        self.reject_candidate(2, 0)
        made = self.make()
        rejected = [c for c in made["candidates"] if c["status"] == "gate_rejected"]
        self.assertEqual([(c["slot"], c["index"], c["id"]) for c in rejected], [(2, 0, None)])
        self.assertIn("G3 reject: broken on purpose", rejected[0]["gate"]["rejects"][0])
        self.assertEqual(made["counts"]["gate"]["reject"], {"G3": 1})

    def test_a_dropped_candidate_has_its_flags_and_the_part_that_set_it(self):
        self.fake.script["evaluate_audit"] = [drop("c1")]
        made = self.make()
        dropped = next(c for c in made["candidates"] if c["id"] == "c1")
        self.assertEqual(dropped["status"], "dropped")
        self.assertEqual((dropped["pass_b"]["overall"], dropped["pass_b"]["set_by"]), (2, ["question"]))
        self.assertTrue(any("question: capped from 9 to 2" in f for f in dropped["flags"]))
        self.assertEqual(next(s for s in made["slots"] if s["slot"] == 1)["chosen"], "c2")

    def test_an_unverified_quote_and_a_grade_below_its_band_are_flagged(self):
        def edit(payload, honest):
            for question in honest["questions"]:
                if question["id"] == "c3":
                    part = question["question"]
                    part["checks"][0].update(met="no", quote="words nobody wrote")
                    part["grade"] = 2
            return honest

        self.fake.edits["evaluate_audit"] = edit
        made = self.make()
        flags = next(c for c in made["candidates"] if c["id"] == "c3")["flags"]
        self.assertIn("question: the quote for one_task isn't in the text", flags)
        self.assertIn("question: lower than its checks", flags)
        self.assertEqual(made["counts"]["unverified_quotes"], 1)
        self.assertEqual(made["counts"]["grades_lower_than_their_checks"], 1)

    def test_the_challenge(self):
        made = self.make()
        self.assertEqual((made["challenge"]["display"], made["challenge"]["grade"], list(made["challenge"]["parts"])), ("Kept", 9, ["builds", "fits_the_sim", "goals_covered"]))

    def test_the_counts(self):
        self.fake.script["evaluate_audit"] = [drop("c1")]
        made = self.make()
        counts = made["counts"]
        self.assertEqual(counts["comparisons"], {"agreed": 4, "in_substance": 2})
        self.assertEqual(counts["resolutions"], {"agreed": 4})
        self.assertEqual(counts["questions"], {"strong": 3, "review": 0, "dropped": 1, "not_evaluated": 0})
        self.assertEqual(counts["drops_by_part"], {"question": 1})
        self.assertEqual(counts["slots"], {"kept": 3})
        self.assertEqual(counts["calls"], {"evaluate_solve": 1, "evaluate_audit": 2})
        self.assertEqual(counts["calls_failed"], 0)
        self.assertEqual(counts["gate"]["reject"], {})
        self.assertEqual(counts["gate"]["warn"], {"G5": 6})
        self.assertEqual(counts["grades_above_their_band_capped"], 1)

    def test_counts_when_a_call_failed(self):
        self.fake.script["evaluate_audit"] = [timeout()]
        made = self.make()
        self.assertEqual(made["counts"]["questions"]["not_evaluated"], 3)
        self.assertEqual(made["counts"]["calls_failed"], 1)
        self.assertEqual(made["calls"][1], {"stage": "evaluate_audit", "ok": False, "error": "timeout", "audited": ["c1", "c3", "c5"], "chosen": ["c1", "c3", "c5"]})
        self.assertEqual(made["status"], "pass_b_failed")

    def test_the_versions(self):
        versions = self.make()["versions"]
        self.assertEqual(versions["generator"], "generate_challenge_v1")
        self.assertEqual((versions["solve"]["prompt"], versions["solve"]["model"], versions["solve"]["model_settings"], versions["solve"]["max_output_tokens"], versions["solve"]["deadline_s"]), ("solve_blind_v1", "gpt-5.4-mini", {"reasoning": {"effort": "low"}}, 6000, 60))
        self.assertEqual((versions["audit"]["prompt"], versions["audit"]["max_output_tokens"], versions["audit"]["deadline_s"]), ("audit_challenge_v1", 10000, 90))
        self.assertEqual(versions["seed"], 7)
        self.assertEqual(versions["thresholds"], settings.GENERATOR_EVALUATOR)
        self.assertEqual(len(versions["bank"]), 16)
        self.assertEqual(versions["bank"], report.bank_hash(), "the same bank, the same hash")

    def test_the_report_of_a_run_that_crashed_is_still_a_report(self):
        from unittest import mock

        with mock.patch("challenges.generator.evaluate.ranked_by_slot", side_effect=RuntimeError("boom")), self.settings(GENERATOR_NET_IN_TESTS=True), self.assertLogs("challenges.generator", "ERROR"):
            made = self.make()
        self.assertEqual(made["status"], "INTERNAL")
        json.dumps(made)

    def test_a_run_with_nothing_to_evaluate_reports_the_empty_slots(self):
        for slot in (1, 2, 3):
            self.reject_candidate(slot, 0)
            self.reject_candidate(slot, 1)
        made = self.make()
        self.assertEqual([s["status"] for s in made["slots"]], ["empty"] * 3)
        self.assertEqual(made["calls"], [])
        self.assertTrue(made["challenge"]["dropped"])
        self.assertEqual(made["counts"]["gate"]["reject"], {"G3": 6})
