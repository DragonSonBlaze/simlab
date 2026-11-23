"""The evaluator's criteria, option types and bands (criteria.py, EVALUATE_CALL §5). Pure code."""

from django.test import SimpleTestCase

from . import criteria
from .criteria import NO, UNSURE, YES, Verifier, apply_type_rules, criteria_for, grade_part

QUESTION_TEXT = ["The magnet sits still in the middle of the coil. What does the bulb do?", "It stays dark."]
FOUND = "magnet sits still"  # in QUESTION_TEXT
NOT_FOUND = "the bulb explodes"


def checks_for(part, answer_type="choice", *, right=False, **overrides):
    """Every criterion of the part answered yes, with `name=(met, quote)` overrides."""
    out = []
    for name, _ in criteria_for(part, answer_type, right=right):
        met, quote = overrides.get(name, (YES, ""))
        out.append({"criterion": name, "met": met, "quote": quote})
    return out


class TheCriteriaTests(SimpleTestCase):
    def core(self, part, answer_type="choice", **kw):
        return [name for name, core in criteria_for(part, answer_type, **kw) if core]

    def test_the_core_criteria_are_the_ones_marked_in_the_spec(self):
        self.assertEqual(self.core("answer"), ["key_follows_from_card"])
        self.assertEqual(self.core("answer", "text"), ["references_correct", "blind_answer_agrees_in_substance"])
        self.assertEqual(self.core("sim_can_show_it"), ["steps_doable", "effect_visible"])
        self.assertEqual(self.core("question"), ["one_task", "one_defensible_answer", "nothing_missing"])
        self.assertEqual(self.core("option"), ["is_what_it_claims"])
        self.assertEqual(self.core("feedback"), ["correct_physics", "no_giveaway"])
        # Core since 2026-11-23, so the challenge's drop rule can rest on evidence (D.2)
        self.assertEqual(self.core("fits_the_sim"), ["story_belongs_to_this_sim", "every_question_belongs_to_this_sim"])
        for part in ("sim_needed", "value", "options_as_a_set", "builds", "goals_covered"):
            self.assertEqual(self.core(part), [], part)

    def test_written_questions_have_the_written_answer_criteria(self):
        self.assertEqual([n for n, _ in criteria_for("answer", "text")], ["references_correct", "blind_answer_agrees_in_substance", "holds_for_real_setup"])
        self.assertEqual([n for n, _ in criteria_for("answer", "algebra")], ["key_follows_from_card", "explanation_supports_key", "holds_for_real_setup"])

    def test_conventions_stated_is_for_algebra_only(self):
        for kind, expected in (("choice", False), ("text", False), ("algebra", True)):
            names = [n for n, _ in criteria_for("question", kind)]
            self.assertEqual("conventions_stated" in names, expected, kind)

    def test_no_giveaway_is_for_a_wrong_options_feedback_only(self):
        self.assertIn("no_giveaway", [n for n, _ in criteria_for("feedback")])
        self.assertNotIn("no_giveaway", [n for n, _ in criteria_for("feedback", right=True)])

    def test_the_question_parts_by_type(self):
        self.assertEqual(criteria.required_parts("choice"), ["answer", "sim_can_show_it", "sim_needed", "question", "value", "options_as_a_set"])
        for kind in ("text", "algebra"):
            self.assertEqual(criteria.required_parts(kind), ["answer", "sim_can_show_it", "sim_needed", "question", "value"])

    def test_the_option_types_and_every_criterion_name_is_listed_once(self):
        self.assertEqual(len(criteria.OPTION_TYPES), 8)
        self.assertIn("also_correct", criteria.OPTION_TYPES)
        self.assertEqual(len(criteria.ALL_CRITERIA), len(set(criteria.ALL_CRITERIA)))
        for rows in criteria.CRITERIA.values():
            for name, _ in rows:
                self.assertIn(name, criteria.ALL_CRITERIA)


class VerifierTests(SimpleTestCase):
    def test_a_quote_is_found_ignoring_case_spacing_quotes_and_the_punctuation_around_it(self):
        verify = Verifier(["The magnet  sits still in the coil.", "It isn’t moving."])
        self.assertTrue(verify("MAGNET sits   still"))
        self.assertTrue(verify("\"The magnet sits still in the coil.\""))
        self.assertTrue(verify("It isn't moving"))

    def test_a_quote_that_isnt_there_or_is_too_short_or_not_text_isnt_found(self):
        verify = Verifier(["The magnet sits still in the coil."])
        for quote in ("the bulb explodes", "", "  ", "a", "ma", None, 5, ["the magnet"]):
            self.assertFalse(verify(quote), repr(quote))

    def test_a_quote_starts_and_ends_on_a_word_boundary_and_sits_inside_one_text(self):
        verify = Verifier(["The magnet sits still", "in the coil"])
        self.assertFalse(verify("magnet sits stil"))
        self.assertFalse(verify("agnet sits still"))
        self.assertFalse(verify("sits still in the coil"))  # stitched from two texts

    def test_the_card_counts_as_a_source(self):
        class Card:
            def folded_segments(self):
                return ["a stationary magnet gives no emf, however strong it is."]

        self.assertTrue(Verifier(["x"], card=Card())("stationary magnet gives no emf"))
        self.assertFalse(Verifier(["x"])("stationary magnet gives no emf"))


class TheBandsTests(SimpleTestCase):
    """EVALUATE_CALL §5.3, one row each."""

    verify = Verifier(QUESTION_TEXT)

    def band(self, part="question", answer_type="algebra", grade=9, **overrides):
        rows = criteria_for(part, answer_type)
        return grade_part(rows, checks_for(part, answer_type, **overrides), grade, self.verify)

    def test_every_criterion_yes_is_9_to_10(self):
        banded = self.band()
        self.assertEqual(banded.band, (9, 10))
        self.assertEqual((banded.grade, banded.flags), (9, []))
        self.assertEqual(self.band(grade=10).grade, 10)

    def test_every_core_yes_and_one_other_not_yes_is_7_to_8(self):
        for other in (NO, UNSURE):
            banded = self.band(grade=9, basic_level=(other, ""))
            self.assertEqual(banded.band, (7, 8), other)
            self.assertEqual(banded.grade, 8, "a 9 is capped at the band's top")
            self.assertTrue(any("capped from 9 to 8" in f for f in banded.flags))

    def test_every_core_yes_and_more_than_one_other_not_yes_is_5_to_6(self):
        banded = self.band(grade=8, basic_level=(NO, ""), serves_goal=(UNSURE, ""))
        self.assertEqual(banded.band, (5, 6))
        self.assertEqual(banded.grade, 6)

    def test_a_core_unsure_is_3_to_4(self):
        banded = self.band(grade=9, one_task=(UNSURE, ""))
        self.assertEqual(banded.band, (3, 4))
        self.assertEqual(banded.grade, 4)

    def test_a_core_no_with_a_verified_quote_is_1_to_2(self):
        banded = self.band(grade=9, one_task=(NO, FOUND))
        self.assertEqual(banded.band, (1, 2))
        self.assertEqual(banded.grade, 2, "a 9 with a verified core no becomes 2")
        self.assertEqual([c["verified"] for c in banded.checks if c["criterion"] == "one_task"], [True])

    def test_an_unverified_core_no_counts_as_unsure_so_at_most_4(self):
        for quote in (NOT_FOUND, ""):
            banded = self.band(grade=9, one_task=(NO, quote))
            self.assertEqual(banded.band, (3, 4), quote)
            self.assertEqual(banded.grade, 4)
            row = next(c for c in banded.checks if c["criterion"] == "one_task")
            self.assertEqual((row["verified"], row["counts_as"]), (False, "unverified_no"))

    def test_a_verified_core_no_outranks_a_core_unsure(self):
        banded = self.band(grade=9, one_task=(NO, FOUND), nothing_missing=(UNSURE, ""))
        self.assertEqual(banded.band, (1, 2))

    def test_a_non_core_no_needs_no_quote(self):
        banded = self.band(grade=8, basic_level=(NO, ""))
        self.assertEqual(banded.band, (7, 8))

    def test_a_grade_below_its_band_is_kept_and_flagged(self):
        banded = self.band(grade=3)
        self.assertEqual(banded.grade, 3)
        self.assertIn("lower than its checks", banded.flags)
        self.assertTrue(banded.lower_than_checks)
        self.assertFalse(banded.capped)

    def test_a_bare_1_or_2_is_raised_to_3_without_evidence(self):
        """D.2, evidence before a drop: a grade that would drop the question needs a verified core no behind it."""
        for grade in (1, 2):
            banded = self.band(grade=grade)  # every check yes: band 9-10
            self.assertEqual((banded.given, banded.grade), (grade, 3))
            self.assertTrue(banded.raised)
            self.assertIn("lower than its checks", banded.flags)
            self.assertTrue(any(f.startswith(f"raised from {grade} to 3") for f in banded.flags))
        doubtful = self.band(grade=2, one_task=(UNSURE, ""))  # band 3-4: a core doubt is not evidence
        self.assertEqual((doubtful.band, doubtful.grade), ((3, 4), 3))

    def test_a_verified_core_no_can_still_be_graded_1_or_2(self):
        for grade in (1, 2):
            banded = self.band(grade=grade, one_task=(NO, FOUND))
            self.assertEqual((banded.band, banded.grade), ((1, 2), grade))
            self.assertFalse(banded.raised)

    def test_the_floor_stays_above_drop_below(self):
        from django.conf import settings

        self.assertGreater(criteria.NO_EVIDENCE_FLOOR, settings.GENERATOR_EVALUATOR["drop_below"])

    def test_a_grade_inside_its_band_has_no_flag(self):
        banded = self.band(grade=7, basic_level=(NO, ""))
        self.assertEqual((banded.grade, banded.flags), (7, []))

    def test_a_part_with_no_core_criterion_is_banded_by_its_other_criteria_alone(self):
        verify = self.verify
        rows = criteria_for("value")
        for overrides, band in (
            ({}, (9, 10)),
            ({"idea_is_new": (NO, "")}, (7, 8)),
            ({"idea_is_new": (NO, ""), "tests_a_real_idea": (UNSURE, "")}, (5, 6)),
        ):
            self.assertEqual(grade_part(rows, checks_for("value", **overrides), 10, verify).band, band)

    def test_a_single_criterion_part(self):
        rows = criteria_for("goals_covered")
        self.assertEqual(grade_part(rows, checks_for("goals_covered"), 9, self.verify).band, (9, 10))
        self.assertEqual(grade_part(rows, checks_for("goals_covered", every_goal_served=(NO, "")), 9, self.verify).band, (7, 8))

    def test_a_missing_or_repeated_check_is_read_safely(self):
        rows = criteria_for("question", "choice")
        missing = [c for c in checks_for("question") if c["criterion"] != "one_task"]
        self.assertEqual(grade_part(rows, missing, 9, self.verify).band, (3, 4), "a missing core check counts as unsure")
        banded = grade_part(rows, missing, 9, self.verify)
        self.assertIn("one_task is missing: counts as unsure", banded.flags)
        self.assertEqual([c["criterion"] for c in banded.checks if c["missing"]], ["one_task"])
        repeated = checks_for("question") + [{"criterion": "one_task", "met": NO, "quote": FOUND}]
        self.assertEqual(grade_part(rows, repeated, 9, self.verify).band, (9, 10), "the first one counts")

    def test_odd_input_does_not_raise(self):
        rows = criteria_for("question", "choice")
        for checks in (None, "x", [None], [{}], [{"criterion": "one_task", "met": "maybe", "quote": 5}]):
            banded = grade_part(rows, checks, 7, self.verify)
            self.assertEqual(banded.band, (3, 4))
        odd = grade_part(rows, [], "x", self.verify)  # a grade that isn't a number counts as 1, then the floor applies
        self.assertEqual((odd.given, odd.grade), (1, 3))


class TheTypeRulesTests(SimpleTestCase):
    verify = Verifier(["The plate melts."])

    def checks(self, **overrides):
        return checks_for("option", **overrides)

    def banded(self, option_type, **overrides):
        checks, flags = apply_type_rules(option_type, self.checks(**overrides))
        return grade_part(criteria_for("option"), checks, 9, self.verify), flags

    def test_also_correct_forces_is_what_it_claims_to_no(self):
        banded, flags = self.banded("also_correct")
        row = next(c for c in banded.checks if c["criterion"] == "is_what_it_claims")
        self.assertEqual(row["met"], NO)
        self.assertEqual(banded.band, (3, 4), "forced, but no quote found: not a drop")
        self.assertIn("typed also_correct, so is_what_it_claims is no", flags)

    def test_also_correct_with_a_verified_quote_is_1_to_2(self):
        banded, _ = self.banded("also_correct", is_what_it_claims=(YES, "the plate melts"))
        self.assertEqual((banded.band, banded.grade), ((1, 2), 2))

    def test_filler_forces_plausible_to_no(self):
        banded, flags = self.banded("filler")
        row = next(c for c in banded.checks if c["criterion"] == "plausible")
        self.assertEqual(row["met"], NO)
        self.assertEqual(banded.band, (7, 8), "plausible isn't core: one other not yes")
        self.assertIn("typed filler, so plausible is no", flags)

    def test_the_other_types_change_nothing(self):
        for option_type in ("misconception", "misread_sim", "procedural_slip", "reversal", "partial_truth"):
            banded, flags = self.banded(option_type)
            self.assertEqual((banded.band, flags), ((9, 10), []), option_type)

    def test_the_rules_are_for_wrong_options(self):
        checks, flags = apply_type_rules("also_correct", self.checks(), is_key=True)
        self.assertEqual(checks, self.checks())
        self.assertEqual(flags, ["the keyed option is typed also_correct"])
        _, flags = apply_type_rules("key", self.checks())
        self.assertEqual(flags, ["a wrong option is typed key"])
        self.assertEqual(apply_type_rules("key", self.checks(), is_key=True), (self.checks(), []))
