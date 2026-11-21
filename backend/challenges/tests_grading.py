"""Unit tests for grading/. Messages are referenced by constant, never copied, so Max can reword them."""

import math

from django.test import SimpleTestCase

from .checks import fmt, number_tokens
from .grading import messages
from .grading.choice import grade_choice
from .grading.numeric import grade_numeric
from .models import Question

KEYS = {"is_correct", "score", "feedback"}


def choice_question(**fields):
    defaults = {
        "answer_type": "choice",
        "choices": ["It gets shorter", "It stays the same", "It gets longer"],
        "answer": 1,
        "choice_feedback": ["Compare the two effects.", "Right: mass cancels.", "Time 10 swings at each mass."],
    }
    return Question(**{**defaults, **fields})  # unsaved: the graders only read fields


def numeric_question(**fields):
    defaults = {"answer_type": "numeric", "answer": 1.179, "tolerance": 0.05, "unit": "s"}
    return Question(**{**defaults, **fields})


class ChoiceTests(SimpleTestCase):
    def test_right_uses_author_feedback(self):
        result = grade_choice(choice_question(), 1)
        self.assertEqual(result, {"is_correct": True, "score": 1.0, "feedback": "Right: mass cancels."})

    def test_wrong_uses_author_feedback(self):
        result = grade_choice(choice_question(), 2)
        self.assertEqual(result, {"is_correct": False, "score": 0.0, "feedback": "Time 10 swings at each mass."})

    def test_blank_feedback_falls_back(self):
        question = choice_question(choice_feedback=["", "  ", ""])
        self.assertEqual(grade_choice(question, 1)["feedback"], messages.CHOICE_RIGHT_FALLBACK)
        self.assertEqual(grade_choice(question, 0)["feedback"], messages.CHOICE_WRONG_FALLBACK)

    def test_short_feedback_list_falls_back(self):
        question = choice_question(choice_feedback=["Compare the two effects."])
        self.assertEqual(grade_choice(question, 2)["feedback"], messages.CHOICE_WRONG_FALLBACK)
        self.assertEqual(grade_choice(question, 1)["feedback"], messages.CHOICE_RIGHT_FALLBACK)

    def test_invalid_responses(self):
        for response in [True, False, "1", 5, -1, 1.0, None]:
            with self.subTest(response=response):
                result = grade_choice(choice_question(), response)
                self.assertEqual(result, {"is_correct": False, "score": 0.0, "feedback": messages.CHOICE_INVALID})

    def test_missing_or_bad_key(self):
        for answer in [None, 3, -1, True, "1"]:
            with self.subTest(answer=answer):
                self.assertEqual(grade_choice(choice_question(answer=answer), 1)["feedback"], messages.NO_KEY)


class NumericTests(SimpleTestCase):
    def grade(self, response, **fields):
        return grade_numeric(numeric_question(**fields), response)

    def test_on_the_tolerance_edge_is_correct(self):
        self.assertEqual(self.grade("1.229"), {"is_correct": True, "score": 1.0, "feedback": messages.NUMERIC_CORRECT})
        self.assertTrue(self.grade("1.129")["is_correct"])
        self.assertTrue(self.grade(1.18)["is_correct"])  # a JSON number works as well as a string

    def test_just_inside_twice_the_tolerance_is_close(self):
        self.assertEqual(self.grade("1.27"), {"is_correct": False, "score": 0.5, "feedback": messages.NUMERIC_CLOSE})
        self.assertEqual(self.grade("1.279")["score"], 0.5)  # exactly 2x is still close

    def test_one_case_per_mistake_row(self):
        key = 1.179
        cases = [
            (-key, messages.MISTAKE_SIGN),
            (key * 10, messages.MISTAKE_TEN),
            (key / 10, messages.MISTAKE_TEN),
            (key * 100, messages.with_unit(messages.MISTAKE_UNIT, "s", factor=100)),
            (key / 1000, messages.with_unit(messages.MISTAKE_UNIT, "s", factor=1000)),
            (key / 2, messages.MISTAKE_HALF),
            (key * 2, messages.MISTAKE_HALF),
            (key * 2 * math.pi, messages.MISTAKE_TWO_PI),
            (key * 180 / math.pi, messages.MISTAKE_DEGREES),
            (key * math.pi / 180, messages.MISTAKE_DEGREES),
        ]
        for x, feedback in cases:
            with self.subTest(x=x):
                self.assertEqual(self.grade(str(x)), {"is_correct": False, "score": 0.0, "feedback": feedback})

    def test_unit_factor_is_never_shown_as_a_fraction(self):
        feedback = self.grade(str(1.179 / 100))["feedback"]
        self.assertEqual(feedback, messages.with_unit(messages.MISTAKE_UNIT, "s", factor=100))
        self.assertNotIn("0.01", feedback)

    def test_far_off_is_wrong(self):
        self.assertEqual(self.grade("3"), {"is_correct": False, "score": 0.0, "feedback": messages.NUMERIC_WRONG})

    def test_key_zero_skips_mistakes(self):
        # 50 would match the x1000 unit row (|50 - 0| <= 1000 * 0.1) if mistakes were checked.
        self.assertEqual(self.grade("50", answer=0, tolerance=0.1)["feedback"], messages.NUMERIC_WRONG)
        self.assertTrue(self.grade("0.05", answer=0, tolerance=0.1)["is_correct"])

    def test_not_a_number(self):
        expected = messages.with_unit(messages.NUMERIC_INVALID, "s")
        for response in ["abc", "", "  ", "inf", "-inf", "nan", None, True, "1.2 s", "1,2", [1.2]]:
            with self.subTest(response=response):
                self.assertEqual(self.grade(response), {"is_correct": False, "score": 0.0, "feedback": expected})

    def test_blank_unit_invalid_message_has_no_unit(self):
        feedback = self.grade("abc", unit="")["feedback"]
        self.assertEqual(feedback, messages.NUMERIC_INVALID_NO_UNIT)
        self.assertNotIn("{unit}", feedback)
        self.assertNotIn(" in ", feedback)

    def test_blank_unit_mistake_message_has_no_unit(self):
        feedback = self.grade(str(2 * 100), answer=2, tolerance=0.5, unit="")["feedback"]
        self.assertEqual(feedback, messages.MISTAKE_UNIT_NO_UNIT.format(factor=100))
        self.assertNotIn("{unit}", feedback)

    def test_missing_key_or_tolerance(self):
        for fields in [{"tolerance": None}, {"tolerance": 0}, {"tolerance": -1}, {"answer": None}, {"answer": "1.179"}]:
            with self.subTest(fields=fields):
                self.assertEqual(self.grade("1.179", **fields)["feedback"], messages.NO_KEY)

    def test_feedback_never_contains_the_key_or_tolerance(self):
        key, tol = 1.179, 0.05
        responses = ["1.18", "1.25", "11.79", "117.9", "-1.179", "0.5895", "7.408", "67.55", "3", "abc", ""]
        for response in responses:
            with self.subTest(response=response):
                tokens = number_tokens(self.grade(response)["feedback"])
                self.assertNotIn(fmt(key), tokens)
                self.assertNotIn(fmt(tol), tokens)

    def test_every_result_has_exactly_three_keys(self):
        for response in ["1.18", "1.25", "11.79", "3", "abc"]:
            self.assertEqual(set(self.grade(response)), KEYS)
        self.assertEqual(set(self.grade("1", tolerance=None)), KEYS)
