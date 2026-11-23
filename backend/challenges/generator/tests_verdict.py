"""verdict.py: from pass B's grades to the decisions (EVALUATE_CALL §5-§6). The questions are the example activities
audited by the honest fake; each test breaks one thing. Thresholds are the decided ones (DECISIONS D.1)."""

import copy

from django.test import override_settings

from . import audit, criteria, policies, solve, verdict
from .bank import example_for, load_bank
from .brief import Card
from .harness import EvaluatorTestCase

FARADAY = "Faraday's Electromagnetic Lab: Pickup Coil"


class VerdictBase(EvaluatorTestCase):
    def setUp(self):
        super().setUp()
        self.setup_example()

    def setup_example(self, title=FARADAY):
        self.example = example_for(load_bank(), title)
        self.simulation_, self.reply_, self.slots_, self.gated = self.prepare(self.example)
        self.card = Card(self.simulation_)
        self.cands = solve.make_cands(self.reply_, self.slots_, self.gated, seed=7)
        self.entries = solve.run(self.card, self.reply_, self.cands).entries
        self.leaders = [c for c in self.cands if c.index == 0]
        sent = audit.payload(self.card, self.reply_, self.cands, self.leaders, self.leaders, self.entries)
        self.honest = audit.internal(self.fake.audit(sent), {c.id: c.answer_type for c in self.leaders})  # the shape verdict.py reads
        self.choice, self.written, self.algebra = self.leaders

    def question(self, cand):
        """A copy of the honest audit entry of a candidate."""
        return copy.deepcopy(next(q for q in self.honest["questions"] if q["id"] == cand.id))

    def judge(self, cand, item=None, comparison=None, **kwargs):
        item = self.question(cand) if item is None else item
        comparison = self.entries[cand.id]["comparison"] if comparison is None else comparison
        return verdict.judge_question(cand, item, comparison, verdict.verifier_for(cand, self.reply_, self.card), **kwargs)

    def quote_of(self, cand, words=5):
        """Words copied exactly from the question's prompt: code will find them."""
        return " ".join(cand.question["prompt"].split()[:words])

    @staticmethod
    def part(item, name):
        return next(p for p in item["parts"] if p["part"] == name)

    @staticmethod
    def option_part(item, option, name):
        return next(p for p in next(o for o in item["options"] if o["option"] == option)["parts"] if p["part"] == name)

    @staticmethod
    def check(part, criterion, met, quote=""):
        row = next(c for c in part["checks"] if c["criterion"] == criterion)
        row.update(met=met, quote=quote)
        return part


class TheHonestAuditTests(VerdictBase):
    def test_every_question_of_every_example_is_strong_with_an_overall_of_9(self):
        for title in [e["simulation"]["title"] for e in load_bank()]:
            self.setup_example(title)
            for cand in self.leaders:
                result = self.judge(cand)
                self.assertEqual((result["display"], result["overall"]), ("Strong", 9), f"{title} {cand.id}")
                self.assertEqual(result["flags"], [])

    def test_the_result_has_every_part_and_every_option(self):
        result = self.judge(self.choice)
        self.assertEqual(list(result["parts"]), ["answer", "sim_can_show_it", "sim_needed", "question", "value", "options_as_a_set"])
        self.assertEqual([(o["option"], o["type"], o["right"]) for o in result["options"]], [(0, "misconception", False), (1, "misconception", False), (2, "key", True), (3, "misconception", False)])
        self.assertEqual(list(result["options"][0]["parts"]), ["option", "feedback"])
        self.assertEqual(result["type_part"]["grade"], 9)
        self.assertEqual(self.judge(self.written)["type_part"], None)
        self.assertEqual(self.judge(self.algebra)["options"], [])


class TheBandsInQuestionsTests(VerdictBase):
    def test_a_9_with_a_verified_core_no_becomes_2_and_the_question_is_dropped(self):
        item = self.question(self.choice)
        self.check(self.part(item, "question"), "one_task", "no", self.quote_of(self.choice))
        result = self.judge(self.choice, item)
        part = result["parts"]["question"]
        self.assertEqual((part["given"], part["grade"], part["band"]), (9, 2, [1, 2]))
        self.assertEqual((result["overall"], result["display"], result["set_by"]), (2, "Dropped", ["question"]))
        row = next(c for c in part["checks"] if c["criterion"] == "one_task")
        self.assertEqual((row["verified"], row["counts_as"]), (True, "no"))
        self.assertTrue(any("capped from 9 to 2" in f for f in part["flags"]))

    def test_an_unverified_core_no_gives_at_most_4_and_is_not_a_drop(self):
        item = self.question(self.choice)
        self.check(self.part(item, "question"), "one_task", "no", "a sentence nobody wrote")
        result = self.judge(self.choice, item)
        self.assertEqual(result["parts"]["question"]["grade"], 4)
        self.assertEqual((result["overall"], result["display"]), (4, "Review"))
        row = next(c for c in result["parts"]["question"]["checks"] if c["criterion"] == "one_task")
        self.assertEqual((row["verified"], row["counts_as"]), (False, "unverified_no"))

    def test_a_quote_from_the_card_or_the_challenge_counts_too(self):
        item = self.question(self.choice)
        self.check(self.part(item, "answer"), "key_follows_from_card", "no", self.example["facts"][0]["quote"])
        self.assertEqual(self.judge(self.choice, item)["parts"]["answer"]["grade"], 2)
        item = self.question(self.choice)
        self.check(self.part(item, "answer"), "key_follows_from_card", "no", self.example["challenge"]["statement"].split(".")[0])
        self.assertEqual(self.judge(self.choice, item)["parts"]["answer"]["grade"], 2)

    def test_a_quote_from_another_question_isnt_evidence_for_this_one(self):
        item = self.question(self.choice)
        self.check(self.part(item, "question"), "one_task", "no", self.quote_of(self.written))
        self.assertEqual(self.judge(self.choice, item)["parts"]["question"]["grade"], 4)

    def test_a_core_unsure_is_3_to_4(self):
        item = self.question(self.choice)
        self.check(self.part(item, "sim_can_show_it"), "effect_visible", "unsure")
        result = self.judge(self.choice, item)
        self.assertEqual((result["parts"]["sim_can_show_it"]["grade"], result["overall"], result["display"]), (4, 4, "Review"))

    def test_a_non_core_unsure_caps_a_9_at_8_and_the_overall_is_still_strong(self):
        """The worked example (EVALUATE_CALL §9): effect_big_enough unsure, a 9 capped to 8."""
        item = self.question(self.choice)
        self.check(self.part(item, "sim_can_show_it"), "effect_big_enough", "unsure")
        result = self.judge(self.choice, item)
        self.assertEqual(result["parts"]["sim_can_show_it"]["grade"], 8)
        self.assertEqual((result["overall"], result["display"], result["set_by"]), (8, "Strong", ["sim_can_show_it"]))

    def test_a_grade_below_its_band_is_kept_and_flagged(self):
        item = self.question(self.choice)
        self.part(item, "question")["grade"] = 5
        result = self.judge(self.choice, item)
        part = result["parts"]["question"]
        self.assertEqual((part["given"], part["grade"]), (5, 5))
        self.assertIn("lower than its checks", part["flags"])
        self.assertEqual((result["overall"], result["display"]), (5, "Review"))

    def test_a_feedback_that_gives_the_answer_away_drops_the_question(self):
        """EVALUATE_CALL §9: no_giveaway no, with a quote code finds in the question's text."""
        item = self.question(self.choice)
        feedback = self.option_part(item, 0, "feedback")
        self.check(feedback, "no_giveaway", "no", "stays dark however strong the magnet is")
        result = self.judge(self.choice, item)
        self.assertEqual(result["options"][0]["parts"]["feedback"]["grade"], 2)
        self.assertEqual((result["overall"], result["display"], result["set_by"]), (2, "Dropped", ["feedback of option 0"]))
        self.assertEqual(result["type_part"], {"grade": 2, "set_by": ["feedback of option 0"]})

    def test_the_type_part_is_the_lowest_of_the_set_the_worst_option_and_the_worst_feedback(self):
        for name, setter in (("options_as_a_set", lambda i: self.part(i, "options_as_a_set")), ("option 3 option", lambda i: self.option_part(i, 3, "option")), ("feedback 1", lambda i: self.option_part(i, 1, "feedback"))):
            item = self.question(self.choice)
            setter(item)["grade"] = 6
            result = self.judge(self.choice, item)
            self.assertEqual((result["type_part"]["grade"], result["overall"]), (6, 6), name)

    def test_the_overall_is_the_lowest_core_part(self):
        for part, expected in (("answer", 7), ("sim_can_show_it", 6), ("question", 5)):
            item = self.question(self.choice)
            self.part(item, part)["grade"] = expected
            self.part(item, part)["grade"] = expected
            result = self.judge(self.choice, item)
            self.assertEqual((result["overall"], result["set_by"]), (expected, [part]))

    def test_every_part_that_sets_the_overall_is_named(self):
        item = self.question(self.choice)
        self.part(item, "answer")["grade"] = 6
        self.part(item, "question")["grade"] = 6
        self.assertEqual(self.judge(self.choice, item)["set_by"], ["answer", "question"])

    def test_value_and_sim_needed_dont_set_the_overall_above_the_cap(self):
        item = self.question(self.choice)
        self.part(item, "value")["grade"] = 5
        self.part(item, "sim_needed")["grade"] = 7
        self.assertEqual(self.judge(self.choice, item)["overall"], 9)


class TheTypeRulesInQuestionsTests(VerdictBase):
    def test_an_also_correct_option_with_a_verified_quote_drops_the_question(self):
        item = self.question(self.choice)
        option = next(o for o in item["options"] if o["option"] == 0)
        option["type"] = "also_correct"
        self.check(option["parts"][0], "is_what_it_claims", "yes", "glows steadily, because the coil sits in a strong magnetic field")
        result = self.judge(self.choice, item)
        part = result["options"][0]["parts"]["option"]
        self.assertEqual((part["grade"], part["band"]), (2, [1, 2]))
        self.assertIn("typed also_correct, so is_what_it_claims is no", part["flags"])
        self.assertEqual((result["overall"], result["display"], result["set_by"]), (2, "Dropped", ["option of option 0"]))

    def test_an_also_correct_option_with_no_quote_is_review_not_a_drop(self):
        item = self.question(self.choice)
        next(o for o in item["options"] if o["option"] == 1)["type"] = "also_correct"
        result = self.judge(self.choice, item)
        self.assertEqual((result["options"][1]["parts"]["option"]["grade"], result["display"]), (4, "Review"))

    def test_a_filler_option_forces_plausible_to_no_and_lowers_the_band(self):
        item = self.question(self.choice)
        next(o for o in item["options"] if o["option"] == 1)["type"] = "filler"
        result = self.judge(self.choice, item)
        part = result["options"][1]["parts"]["option"]
        self.assertEqual((part["band"], part["grade"]), ([7, 8], 8))
        self.assertEqual((result["overall"], result["display"]), (8, "Strong"))

    def test_the_keyed_option_cant_be_also_correct_and_a_wrong_one_cant_be_key(self):
        item = self.question(self.choice)
        next(o for o in item["options"] if o["option"] == 2)["type"] = "also_correct"
        next(o for o in item["options"] if o["option"] == 0)["type"] = "key"
        result = self.judge(self.choice, item)
        self.assertIn("the keyed option is typed also_correct", result["options"][2]["parts"]["option"]["flags"])
        self.assertIn("a wrong option is typed key", result["options"][0]["parts"]["option"]["flags"])
        self.assertEqual(result["overall"], 9)


class TheAnswerCapsTests(VerdictBase):
    """EVALUATE_CALL §6.1, one row each."""

    def resolved(self, cand, comparison, resolution):
        item = self.question(cand)
        item["resolution"] = resolution
        return self.judge(cand, item, comparison=comparison)

    def test_agreed(self):
        result = self.resolved(self.choice, "agreed", "agreed")
        self.assertEqual((result["parts"]["answer"]["grade"], result["overall"]), (9, 9))

    def test_disagreed_and_the_audit_sides_with_the_key_is_at_most_6_and_flagged(self):
        result = self.resolved(self.choice, "disagreed", "key_right")
        answer = result["parts"]["answer"]
        self.assertEqual((answer["grade"], result["overall"], result["display"]), (6, 6, "Review"))
        self.assertTrue(any("the blind solve disagreed; check the key" in f for f in answer["flags"]))

    def test_disagreed_and_the_audit_sides_with_the_blind_answer_is_at_most_2(self):
        for resolution in ("blind_right", "neither_right"):
            result = self.resolved(self.choice, "disagreed", resolution)
            self.assertEqual((result["parts"]["answer"]["grade"], result["overall"], result["display"], result["set_by"]), (2, 2, "Dropped", ["answer"]), resolution)

    def test_both_defensible_caps_the_answer_and_the_question_at_2(self):
        result = self.resolved(self.choice, "disagreed", "both_defensible")
        self.assertEqual((result["parts"]["answer"]["grade"], result["parts"]["question"]["grade"]), (2, 2))
        self.assertEqual((result["overall"], result["display"], result["set_by"]), (2, "Dropped", ["answer", "question"]))
        self.assertEqual(result["parts"]["sim_can_show_it"]["grade"], 9)

    def test_couldnt_compare_is_at_most_5_and_the_resolution_still_caps(self):
        for resolution, answer, question in (("key_right", 5, 9), ("blind_right", 2, 9), ("neither_right", 2, 9), ("both_defensible", 2, 2)):
            result = self.resolved(self.algebra, "couldnt_compare", resolution)
            self.assertEqual((result["parts"]["answer"]["grade"], result["parts"]["question"]["grade"]), (answer, question), resolution)
            self.assertEqual(result["overall"], min(answer, question), resolution)
        agreed = self.resolved(self.algebra, "couldnt_compare", "agreed")  # the validator never lets this through; the cap alone still holds
        self.assertEqual((agreed["parts"]["answer"]["grade"], agreed["display"]), (5, "Review"))

    def test_couldnt_compare_with_both_defensible_caps_the_answer_and_the_question_at_2(self):
        result = self.resolved(self.algebra, "couldnt_compare", "both_defensible")
        self.assertLessEqual(result["parts"]["answer"]["grade"], 2)
        self.assertLessEqual(result["parts"]["question"]["grade"], 2)
        self.assertEqual((result["display"], result["set_by"]), ("Dropped", ["answer", "question"]))

    def test_a_cap_never_raises_a_lower_grade(self):
        item = self.question(self.choice)
        item["resolution"] = "key_right"
        self.part(item, "answer")["grade"] = 3
        self.part(item, "answer")["checks"][0].update(met="unsure")
        result = self.judge(self.choice, item, comparison="disagreed")
        self.assertEqual(result["parts"]["answer"]["grade"], 3)

    def test_a_written_question_uses_the_resolution_with_in_substance(self):
        for resolution, grade, display in (("agreed", 9, "Strong"), ("key_right", 6, "Review"), ("blind_right", 2, "Dropped"), ("neither_right", 2, "Dropped"), ("both_defensible", 2, "Dropped")):
            result = self.resolved(self.written, "in_substance", resolution)
            self.assertEqual((result["parts"]["answer"]["grade"], result["display"]), (grade, display), resolution)
        flags = self.resolved(self.written, "in_substance", "key_right")["parts"]["answer"]["flags"]
        self.assertTrue(any("references" in f for f in flags))
        self.assertTrue(any("resolution alone" in f for f in flags))

    def test_the_caps_come_from_the_settings(self):
        with override_settings(GENERATOR_EVALUATOR={**verdict.thresholds(), "disagreed_key_right_cap": 4, "couldnt_compare_cap": 3}):
            self.assertEqual(self.resolved(self.choice, "disagreed", "key_right")["overall"], 4)
            self.assertEqual(self.resolved(self.algebra, "couldnt_compare", "key_right")["overall"], 3)


class TheOverallTests(VerdictBase):
    def graded(self, **grades):
        item = self.question(self.choice)
        for name, grade in grades.items():
            self.part(item, name)["grade"] = grade
        return self.judge(self.choice, item)

    def test_sim_needed_at_4_or_under_caps_the_overall_at_6(self):
        for name in ("sim_needed", "value"):
            result = self.graded(**{name: 4})
            self.assertEqual((result["overall"], result["display"], result["set_by"], result["weak_capped"]), (6, "Review", [name], True), name)
            self.assertTrue(result["flags"])

    def test_sim_needed_at_5_doesnt_cap(self):
        self.assertEqual(self.graded(sim_needed=5, value=5)["overall"], 9)

    def test_both_weak_parts_are_named(self):
        self.assertEqual(self.graded(sim_needed=1, value=3)["set_by"], ["sim_needed", "value"])

    def test_the_cap_doesnt_raise_a_lower_overall(self):
        result = self.graded(sim_needed=2, question=5)
        self.assertEqual((result["overall"], result["set_by"], result["weak_capped"]), (5, ["question"], False))

    def test_a_weak_part_alone_never_drops_a_question(self):
        result = self.graded(sim_needed=1, value=1)
        self.assertEqual((result["overall"], result["display"]), (6, "Review"))

    def test_exactly_2_is_dropped_and_exactly_3_is_kept(self):
        """A 2 needs evidence (D.2): a verified core no. A 3 is the top of nothing worse than a core doubt."""
        item = self.question(self.choice)
        self.check(self.part(item, "answer"), "key_follows_from_card", "no", self.quote_of(self.choice))
        self.part(item, "answer")["grade"] = 2
        self.assertEqual(self.judge(self.choice, item)["display"], "Dropped")
        item = self.question(self.choice)
        self.check(self.part(item, "answer"), "key_follows_from_card", "unsure")
        self.part(item, "answer")["grade"] = 3
        self.assertEqual(self.judge(self.choice, item)["display"], "Review")

    def test_a_bare_2_without_evidence_is_raised_to_3_and_kept(self):
        """Every check yes, grade 2: the model's number alone can't drop a question (D.2, evidence before a drop)."""
        result = self.graded(answer=2)
        self.assertEqual((result["overall"], result["display"]), (3, "Review"))
        self.assertTrue(any(f.startswith("raised from 2 to 3") for f in result["parts"]["answer"]["flags"]))

    def test_7_is_review_and_8_is_strong(self):
        self.assertEqual(self.graded(answer=7)["display"], "Review")
        self.assertEqual(self.graded(answer=8)["display"], "Strong")

    def test_a_low_confidence_on_a_core_part_shows_as_review(self):
        item = self.question(self.choice)
        self.part(item, "answer")["confidence"] = "low"
        result = self.judge(self.choice, item)
        self.assertEqual((result["overall"], result["display"], result["low_confidence"]), (9, "Review", ["answer"]))

    def test_a_low_confidence_on_a_part_with_no_core_criterion_doesnt(self):
        item = self.question(self.choice)
        self.part(item, "value")["confidence"] = "low"
        self.part(item, "sim_needed")["confidence"] = "low"
        self.part(item, "options_as_a_set")["confidence"] = "low"
        self.assertEqual(self.judge(self.choice, item)["display"], "Strong")

    def test_a_low_confidence_on_an_option_or_its_feedback_shows_as_review(self):
        for name in ("option", "feedback"):
            item = self.question(self.choice)
            self.option_part(item, 1, name)["confidence"] = "low"
            result = self.judge(self.choice, item)
            self.assertEqual((result["display"], result["low_confidence"]), ("Review", [f"{name} of option 1"]))

    def test_a_low_confidence_doesnt_rescue_a_drop(self):
        item = self.question(self.choice)
        self.check(self.part(item, "answer"), "key_follows_from_card", "no", self.quote_of(self.choice))
        self.part(item, "answer")["grade"] = 2
        self.part(item, "answer")["confidence"] = "low"
        self.assertEqual(self.judge(self.choice, item)["display"], "Dropped")

    def test_the_thresholds_come_from_the_settings(self):
        with override_settings(GENERATOR_EVALUATOR={**verdict.thresholds(), "strong_from": 9.5, "drop_below": 3.5, "weak_cap": 7}):
            self.assertEqual(self.graded()["display"], "Review")
            self.assertEqual(self.graded(answer=3)["display"], "Dropped")
            self.assertEqual(self.graded(value=1)["overall"], 7)

    def test_a_question_that_could_not_be_audited_is_review_never_strong(self):
        result = verdict.not_evaluated(self.choice, "pass B failed: timeout")
        self.assertEqual((result["evaluated"], result["display"], result["overall"]), (False, "Review", None))
        self.assertEqual(result["flags"], ["not evaluated: pass B failed: timeout"])
        self.assertFalse(verdict.is_dropped(result))


class TheTextsTests(VerdictBase):
    def test_a_reason_that_fails_the_guard_is_held_back_and_its_grade_stands(self):
        item = self.question(self.choice)
        part = self.part(item, "question")
        part["reason"] = "As an AI language model I think it is fine."
        part["grade"] = 7
        part["fix"] = "see https://example.com"
        item["overall_feedback"] = "Good enough."
        result = self.judge(self.choice, item)
        self.assertEqual(result["parts"]["question"]["reason"], policies.HELD_BACK)
        self.assertEqual(result["parts"]["question"]["fix"], policies.HELD_BACK)
        self.assertEqual(result["parts"]["question"]["grade"], 7)
        self.assertEqual(result["overall_feedback"], policies.HELD_BACK, "too short")
        self.assertEqual(result["held_back"], ["overall_feedback", "parts.question.fix", "parts.question.reason"])
        self.assertEqual(result["parts"]["answer"]["reason"], "It follows from the card and the steps.")

    def test_a_blank_fix_is_fine(self):
        result = self.judge(self.choice)
        self.assertEqual((result["parts"]["answer"]["fix"], result["held_back"]), ("", []))

    def test_a_good_fix_and_feedback_are_kept(self):
        item = self.question(self.choice)
        self.part(item, "answer")["fix"] = "Say which readout to watch."
        item["overall_feedback"] = "The question is clear and well built. Name the readout first."
        result = self.judge(self.choice, item)
        self.assertEqual(result["parts"]["answer"]["fix"], "Say which readout to watch.")
        self.assertEqual(result["overall_feedback"], "The question is clear and well built. Name the readout first.")

    def test_the_options_texts_are_guarded_too(self):
        item = self.question(self.choice)
        self.option_part(item, 2, "feedback")["reason"] = "<b>bold</b> reason here"
        result = self.judge(self.choice, item)
        self.assertEqual(result["options"][2]["parts"]["feedback"]["reason"], policies.HELD_BACK)
        self.assertEqual(result["held_back"], ["options.2.feedback.reason"])

    def test_no_moderation_request_is_made(self):
        self.judge(self.choice)  # EvaluatorTestCase blocks moderation: a request would fail this test


class TheChallengeTests(VerdictBase):
    def challenge(self, edit=None, chosen=None):
        reply = copy.deepcopy(self.honest["challenge"])
        if edit:
            edit(reply)
        return verdict.judge_challenge(reply, self.leaders if chosen is None else chosen, self.reply_, self.card)

    @staticmethod
    def cpart(reply, name):
        return next(p for p in reply["parts"] if p["part"] == name)

    def test_the_grade_is_the_lowest_of_builds_fits_the_sim_and_goals_covered(self):
        self.assertEqual(self.challenge()["grade"], 9)
        for name in ("builds", "fits_the_sim", "goals_covered"):
            result = self.challenge(lambda r: self.cpart(r, name).update(grade=6))
            self.assertEqual((result["grade"], result["set_by"]), (6, [name]), name)

    def test_fits_the_sim_is_core_and_the_other_challenge_parts_are_banded_by_their_criteria(self):
        """fits_the_sim's criteria are core (2026-11-23): an unverified no is a doubt (3-4); a verified one breaks the challenge."""
        result = self.challenge(lambda r: self.cpart(r, "fits_the_sim")["checks"][0].update(met="no", quote=""))
        self.assertEqual((result["parts"]["fits_the_sim"]["band"], result["parts"]["fits_the_sim"]["grade"]), ([3, 4], 4))
        statement = " ".join(self.reply_["statement"].split()[:5])  # words code finds in the challenge's own text
        result = self.challenge(lambda r: self.cpart(r, "fits_the_sim")["checks"][0].update(met="no", quote=statement))
        self.assertEqual((result["parts"]["fits_the_sim"]["band"], result["parts"]["fits_the_sim"]["grade"]), ([1, 2], 2))
        self.assertEqual(result["grade"], 2)
        result = self.challenge(lambda r: [c.update(met="unsure") for c in self.cpart(r, "builds")["checks"]])
        self.assertEqual(result["parts"]["builds"]["grade"], 6)

    def pair(self, quote=None, ids=("c1", "c3")):
        return {"ids": list(ids), "problem": "gives_away_another", "quote": self.quote_of(self.choice) if quote is None else quote, "why": "The first question gives the second away."}

    def test_a_flagged_pair_caps_builds_at_4_and_is_shown(self):
        result = self.challenge(lambda r: r["pairs"].append(self.pair()))
        self.assertEqual(result["parts"]["builds"]["grade"], 4)
        self.assertEqual(result["grade"], 4)
        self.assertEqual(result["pairs"], [{"ids": ["c1", "c3"], "problem": "gives_away_another", "quote": self.quote_of(self.choice), "verified": True, "why": "The first question gives the second away.", "flagged": True}])
        self.assertTrue(any("capped from 9 to 4" in f for f in result["parts"]["builds"]["flags"]))

    def test_a_pair_with_a_quote_code_cant_find_is_shown_but_doesnt_cap(self):
        result = self.challenge(lambda r: r["pairs"].append(self.pair("the answer is obviously the third")))
        self.assertEqual(result["parts"]["builds"]["grade"], 9)
        self.assertEqual((result["pairs"][0]["verified"], result["pairs"][0]["flagged"], result["pairs"][0]["quote"]), (False, False, ""))

    def test_a_pair_that_names_a_question_no_longer_chosen_is_ignored(self):
        twin = next(c for c in self.cands if c.id == "c2")
        result = self.challenge(lambda r: r["pairs"].append(self.pair(ids=("c1", "c2"))), chosen=[self.choice, self.written, self.algebra])
        self.assertEqual(result["pairs"], [])
        self.assertEqual(result["grade"], 9)
        result = self.challenge(lambda r: r["pairs"].append(self.pair(ids=("c1", "c2"))), chosen=[twin, self.written, self.algebra])
        self.assertEqual(result["pairs"], [], "c1 isn't chosen now")

    def test_a_quote_may_come_from_any_chosen_question(self):
        result = self.challenge(lambda r: r["pairs"].append(self.pair(self.quote_of(self.written))))
        self.assertTrue(result["pairs"][0]["flagged"])

    def test_two_pairs_both_shown_and_the_cap_applies_once(self):
        result = self.challenge(lambda r: r["pairs"].extend([self.pair(), self.pair(ids=("c3", "c5"), quote=self.quote_of(self.algebra))]))
        self.assertEqual((len(result["pairs"]), result["parts"]["builds"]["grade"]), (2, 4))

    def test_the_pair_cap_comes_from_the_settings(self):
        with override_settings(GENERATOR_EVALUATOR={**verdict.thresholds(), "pair_caps_builds_at": 3}):
            self.assertEqual(self.challenge(lambda r: r["pairs"].append(self.pair()))["grade"], 3)

    def test_the_challenges_texts_are_guarded(self):
        result = self.challenge(lambda r: self.cpart(r, "builds").update(reason="https://example.com is the reason"))
        self.assertEqual(result["parts"]["builds"]["reason"], policies.HELD_BACK)
        self.assertEqual(result["held_back"], ["parts.builds.reason"])
        result = self.challenge(lambda r: r["pairs"].append({**self.pair(), "why": "as an AI language model"}))
        self.assertEqual(result["pairs"][0]["why"], policies.HELD_BACK)
        self.assertTrue(result["pairs"][0]["flagged"], "the pair stands")


class TheChallengeDecisionTests(VerdictBase):
    def decide(self, grade, empty=0, total=3, left=3):
        return verdict.challenge_decision(grade, empty, total, left)

    def test_a_grade_under_2_5_drops_it(self):
        self.assertEqual(self.decide(2)[0], True)
        self.assertEqual(self.decide(1)[0], True)
        self.assertEqual(self.decide(3)[0], False)
        self.assertIn("its grade, 2, is under 2.5", self.decide(2)[1][0])

    def test_two_of_three_slots_empty_drops_it_and_one_of_three_does_not(self):
        self.assertEqual(self.decide(9, empty=2, left=1)[0], True)
        self.assertEqual(self.decide(9, empty=1, left=2)[0], False)

    def test_exactly_half_empty_does_not_drop_it(self):
        self.assertEqual(self.decide(9, empty=1, total=2, left=1)[0], False)

    def test_no_question_left_drops_it(self):
        dropped, reasons = self.decide(9, empty=3, left=0)
        self.assertTrue(dropped)
        self.assertIn("no question is left", reasons)

    def test_a_challenge_that_wasnt_graded_isnt_dropped_on_its_grade(self):
        self.assertEqual(self.decide(None), (False, []))

    def test_every_reason_is_listed(self):
        dropped, reasons = self.decide(1, empty=3, left=0)
        self.assertEqual(len(reasons), 3)

    def test_the_shares_come_from_the_settings(self):
        with override_settings(GENERATOR_EVALUATOR={**verdict.thresholds(), "max_empty_slot_share": 0.2}):
            self.assertEqual(self.decide(9, empty=1, left=2)[0], True)
