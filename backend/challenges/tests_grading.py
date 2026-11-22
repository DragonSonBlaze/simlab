"""Unit tests for grading/. Messages are referenced by constant, never copied, so their wording can change freely."""

import json
import zlib
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from .checks import fmt, number_tokens
from .grading import GRADERS, grade, messages, numeric
from .grading.choice import grade_choice
from .grading.numeric import grade_numeric
from .grading.standardize import standardize
from .grading.text import MAX_LENGTH, grade_text
from .grading.text_llm import score_prefix
from .guardrails import GRADING_FAILED
from .llm import LLMError
from .models import Attempt, Challenge, Question

GRADER_KEYS = {"is_correct", "score", "feedback"}  # what each answer type's grader returns
KEYS = GRADER_KEYS | {"review_reasons", "injection_signals"}  # what grade() returns: the attempt's fields


def choice_question(**fields):
    defaults = {
        "answer_type": "choice",
        "choices": ["It gets shorter", "It stays the same", "It gets longer"],
        "answer": 1,
        "choice_feedback": ["Compare the two effects.", "Right: mass cancels.", "Time 10 swings at each mass."],
    }
    return Question(**{**defaults, **fields})  # unsaved: the graders only read fields


def text_question(**fields):
    defaults = {
        "answer_type": "text",
        "answer": ["Mass cancels, so the period doesn't depend on it.", "The mass cancels out."],
        "rubric": "Mass cancels\nPeriod depends only on length and g",
    }
    return Question(**{**defaults, **fields})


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
                self.assertEqual(result, {"is_correct": False, "score": None, "feedback": messages.CHOICE_INVALID})

    def test_missing_or_bad_key(self):
        for answer in [None, 3, -1, True, "1"]:
            with self.subTest(answer=answer):
                result = grade_choice(choice_question(answer=answer), 1)
                self.assertEqual(result, {"is_correct": False, "score": None, "feedback": messages.NO_KEY})


def ai_metadata(pick=1, agrees=True, usable=True, status="ok"):
    """Stored choice metadata whose suggestions are "AI 1", "AI 2", "AI 3"."""
    options = [{"idea": "", "suggested_feedback": f"AI {i + 1}", "usable": usable} for i in range(3)]
    return {"status": status, "data": {"model_pick": pick, "agrees": agrees, "options": options}}


class ChoiceMetadataTests(SimpleTestCase):
    def feedback(self, index, **fields):
        return grade_choice(choice_question(**fields), index)["feedback"]

    def test_the_authors_feedback_wins_over_a_suggestion(self):
        self.assertEqual(self.feedback(2, metadata=ai_metadata()), "Time 10 swings at each mass.")
        self.assertEqual(self.feedback(1, metadata=ai_metadata()), "Right: mass cancels.")

    def test_blank_author_feedback_uses_a_usable_agreeing_suggestion(self):
        blank = {"choice_feedback": ["", "  ", "Time 10 swings at each mass."], "metadata": ai_metadata()}
        self.assertEqual(self.feedback(0, **blank), "AI 1")
        self.assertEqual(self.feedback(1, **blank), "AI 2")
        self.assertEqual(self.feedback(2, **blank), "Time 10 swings at each mass.")

    def test_otherwise_the_fallback(self):
        cases = {
            "the model disagreed": ai_metadata(pick=2, agrees=False),
            "agrees but a different pick": ai_metadata(pick=2, agrees=True),
            "unusable suggestion": ai_metadata(usable=False),
            "failed call": {"status": "failed", "data": None},
            "metadata off": {"status": "off"},
            "no metadata": {},
            "too few options": {"status": "ok", "data": {"model_pick": 1, "agrees": True, "options": []}},
            "not a dict": None,
        }
        for name, metadata in cases.items():
            with self.subTest(name):
                fields = {"choice_feedback": ["", "", ""], "metadata": metadata}
                self.assertEqual(self.feedback(0, **fields), messages.CHOICE_WRONG_FALLBACK)
                self.assertEqual(self.feedback(1, **fields), messages.CHOICE_RIGHT_FALLBACK)

    def test_grading_a_choice_question_makes_no_llm_call(self):
        with mock.patch("openai.OpenAI") as client_class:
            grade(choice_question(choice_feedback=["", "", ""], metadata=ai_metadata()), 0)
            grade(choice_question(), 2)
        client_class.assert_not_called()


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

    def test_far_off_gets_a_generic_message(self):
        result = self.grade("3")
        self.assertEqual((result["is_correct"], result["score"]), (False, 0.0))
        self.assertIn(result["feedback"], messages.NUMERIC_WRONG_MESSAGES)

    def test_old_times_ten_case_is_now_generic(self):
        # 11.79 used to get a "factor of 10" hint; the automatic mistakes table is gone.
        self.assertIn(self.grade("11.79")["feedback"], messages.NUMERIC_WRONG_MESSAGES)

    def test_all_five_generic_messages_are_reachable(self):
        seen = {self.grade(str(3 + i / 10))["feedback"] for i in range(100)}
        self.assertEqual(seen, set(messages.NUMERIC_WRONG_MESSAGES))
        self.assertEqual(len(messages.NUMERIC_WRONG_MESSAGES), 5)

    def test_same_answer_same_message(self):
        self.assertEqual(self.grade("3")["feedback"], self.grade("3")["feedback"])
        self.assertEqual(self.grade("3")["feedback"], self.grade(3.0)["feedback"])  # the parsed number decides
        # Stable across processes: crc32 of "<question pk>:<the number>", never Python's hash().
        expected = messages.NUMERIC_WRONG_MESSAGES[zlib.crc32(b"None:3.0") % 5]
        self.assertEqual(self.grade("3")["feedback"], expected)

    def test_message_depends_on_the_question_too(self):
        picks = {grade_numeric(numeric_question(pk=pk), "3")["feedback"] for pk in range(1, 40)}
        self.assertGreater(len(picks), 1)

    def test_key_zero(self):
        self.assertIn(self.grade("50", answer=0, tolerance=0.1)["feedback"], messages.NUMERIC_WRONG_MESSAGES)
        self.assertTrue(self.grade("0.05", answer=0, tolerance=0.1)["is_correct"])

    def test_docstring_describes_the_order(self):
        doc = numeric.__doc__
        steps = ["correct", "common wrong answers", "close", "generic"]
        self.assertEqual([doc.index(step) for step in steps], sorted(doc.index(step) for step in steps))
        self.assertNotIn("known mistake", doc)

    def test_not_a_number(self):
        expected = messages.with_unit(messages.NUMERIC_INVALID, "s")
        for response in ["abc", "", "  ", "inf", "-inf", "nan", None, True, "1.2 s", "1,2", [1.2]]:
            with self.subTest(response=response):
                self.assertEqual(self.grade(response), {"is_correct": False, "score": None, "feedback": expected})

    def test_blank_unit_invalid_message_has_no_unit(self):
        feedback = self.grade("abc", unit="")["feedback"]
        self.assertEqual(feedback, messages.NUMERIC_INVALID_NO_UNIT)
        self.assertNotIn("{unit}", feedback)
        self.assertNotIn(" in ", feedback)

    def test_missing_key_or_tolerance(self):
        for fields in [{"tolerance": None}, {"tolerance": 0}, {"tolerance": -1}, {"answer": None}, {"answer": "1.179"}]:
            with self.subTest(fields=fields):
                result = self.grade("1.179", **fields)
                self.assertEqual(result, {"is_correct": False, "score": None, "feedback": messages.NO_KEY})

    def test_feedback_never_contains_the_key_or_tolerance(self):
        key, tol = 1.179, 0.05
        responses = ["1.18", "1.25", "11.79", "117.9", "-1.179", "0.5895", "7.408", "67.55", "3", "abc", ""]
        for response in responses:
            with self.subTest(response=response):
                tokens = number_tokens(self.grade(response)["feedback"])
                self.assertNotIn(fmt(key), tokens)
                self.assertNotIn(fmt(tol), tokens)
        for message in messages.NUMERIC_WRONG_MESSAGES:
            self.assertEqual(number_tokens(message), set())  # no number at all, so never the key

    def test_every_result_has_exactly_three_keys(self):
        for response in ["1.18", "1.25", "11.79", "3", "abc"]:
            self.assertEqual(set(self.grade(response)), GRADER_KEYS)
        self.assertEqual(set(self.grade("1", tolerance=None)), GRADER_KEYS)


class StandardizeTests(SimpleTestCase):
    def test_case_and_punctuation(self):
        self.assertEqual(standardize("Mass cancels!"), standardize("mass cancels"))
        self.assertEqual(standardize("Mass cancels!"), "mass cancels")

    def test_apostrophes_are_deleted(self):
        self.assertEqual(standardize("doesn't"), "doesnt")
        self.assertEqual(standardize("doesn\u2019t"), "doesnt")
        self.assertEqual(standardize("doesnt"), "doesnt")

    def test_symbols_split_words(self):
        self.assertEqual(standardize("mass-cancels"), "mass cancels")
        self.assertEqual(standardize("T = 2\u03c0\u221a(L/g)"), "t 2\u03c0 l g")

    def test_whitespace(self):
        self.assertEqual(standardize("  mass \n\n  cancels\t "), "mass cancels")

    def test_none(self):
        self.assertEqual(standardize(None), "")


def all_met(evidence, count):
    """A valid fake grading output with every point met, quoting `evidence` from the answer."""
    return {
        "points": [{"id": i + 1, "evidence": evidence, "credit": "met"} for i in range(count)],
        "diagnosis": {"type": "none", "point": 0, "misconception_id": "", "step_from": "", "step_to": ""},
        "feedback": {"right": "", "next": ""},
    }


def fake_llm(**complete_json):
    """Patch the grading call, its prompt and the moderation check (all clear), so no test reaches OpenAI."""
    call = mock.patch("challenges.grading.text_llm.complete_json", **complete_json)
    prompt = mock.patch("challenges.grading.text_llm.load_prompt", return_value="TEST PROMPT")
    all_clear = mock.patch("challenges.guardrails.output.moderation_flags", side_effect=lambda texts, **log: [False] * len(texts))
    return call, MultiPatch(prompt, all_clear)


class MultiPatch:
    """Several patches entered as one `with` item."""

    def __init__(self, *patches):
        self.patches = patches

    def __enter__(self):
        return [patch.__enter__() for patch in self.patches]

    def __exit__(self, *exc):
        for patch in reversed(self.patches):
            patch.__exit__(*exc)


class TextTests(SimpleTestCase):
    def setUp(self):
        cache.clear()  # graded text answers are cached

    def test_empty(self):
        for response in ["", "   \n ", None, "?!"]:
            with self.subTest(response=response):
                self.assertEqual(
                    grade_text(text_question(), response),
                    {"is_correct": False, "score": None, "feedback": messages.TEXT_EMPTY, "review_reasons": []},
                )

    def test_too_long(self):
        result = grade_text(text_question(), "a" * (MAX_LENGTH + 1))
        self.assertEqual(result["feedback"], messages.TEXT_TOO_LONG.format(limit=f"{MAX_LENGTH:,}"))
        self.assertIsNone(result["score"])
        self.assertNotIn("{limit}", result["feedback"])

    def test_exact_match_ignores_case_and_punctuation(self):
        result = grade_text(text_question(), "  mass CANCELS so the period doesn\u2019t depend on it ")
        expected = {"is_correct": True, "score": 1.0, "feedback": score_prefix(1.0) + messages.TEXT_EXACT_MATCH, "review_reasons": []}
        self.assertEqual(result, expected)
        self.assertTrue(grade_text(text_question(), "The mass cancels out")["is_correct"])  # the second reference

    def test_old_string_answer_still_matches(self):
        question = text_question(answer="The mass cancels out.")
        self.assertTrue(grade_text(question, "the mass cancels out")["is_correct"])

    def test_anything_else_calls_the_llm_once(self):
        call, prompt = fake_llm(return_value=all_met("gravity is the same", 2))
        with call as complete_json, prompt:
            result = grade_text(text_question(), "Because gravity is the same.")
        self.assertEqual(complete_json.call_count, 1)
        self.assertEqual(result["score"], 1.0)


class GradeTests(SimpleTestCase):
    def test_unknown_type_has_no_key(self):
        result = grade(Question(answer_type="", answer=None), "anything")
        self.assertEqual(result, {"is_correct": False, "score": None, "feedback": messages.NO_KEY, "review_reasons": [], "injection_signals": []})

    def test_a_bug_is_not_graded_and_does_not_raise(self):
        broken = mock.Mock(side_effect=ValueError("bug"))
        with mock.patch.dict(GRADERS, {"numeric": broken}), self.assertLogs("challenges.grading", "ERROR"):
            result = grade(numeric_question(), "1.18")
        # A bug leaves the answer ungraded, so a teacher should know.
        expected = {"is_correct": False, "score": None, "feedback": messages.NOT_GRADED, "review_reasons": [GRADING_FAILED], "injection_signals": []}
        self.assertEqual(result, expected)

    def test_not_implemented_passes_through(self):
        with mock.patch.dict(GRADERS, {"text": mock.Mock(side_effect=NotImplementedError)}):
            with self.assertRaises(NotImplementedError):
                grade(text_question(), "Because gravity is the same.")

    def test_every_branch_returns_exactly_the_attempt_keys(self):
        cases = [
            (Question(answer_type=""), "x"),
            (choice_question(), 1),
            (choice_question(), "x"),
            (numeric_question(), "1.18"),
            (numeric_question(), "11.79"),
            (numeric_question(), "abc"),
            (text_question(), ""),
            (text_question(), "The mass cancels out."),
        ]
        for question, response in cases:
            with self.subTest(answer_type=question.answer_type, response=response):
                result = grade(question, response)
                self.assertEqual(set(result), KEYS)
                self.assertIsInstance(result["is_correct"], bool)
                self.assertTrue(result["score"] is None or isinstance(result["score"], float))
                self.assertIsInstance(result["feedback"], str)
                self.assertEqual(result["review_reasons"], [])


class AttemptViewTests(TestCase):
    fixtures = ["examples"]

    def setUp(self):
        cache.clear()  # graded text answers are cached

    def test_numeric_attempt_is_graded_and_saved(self):
        challenge = Challenge.objects.create(title="Grading", status="ready", simulation_id=1)
        question = Question.objects.create(
            challenge=challenge, prompt="Measure the period.", answer_type="numeric", answer=1.179, tolerance=0.05, unit="s"
        )
        response = APIClient().post(f"/api/questions/{question.id}/attempts/", {"response": "1.25"}, format="json")
        self.assertEqual(response.status_code, 201)
        attempt = Attempt.objects.get(question=question)
        self.assertEqual(attempt.score, 0.5)
        self.assertFalse(attempt.is_correct)
        self.assertEqual(attempt.feedback, messages.NUMERIC_CLOSE)
        self.assertEqual(response.data["feedback"], messages.NUMERIC_CLOSE)

    def post_text_answer(self, **complete_json):
        challenge = Challenge.objects.create(title="Grading", status="ready", simulation_id=1)
        question = Question.objects.create(
            challenge=challenge, prompt="Explain.", answer_type="text", answer=["Mass cancels."], rubric="Mass cancels"
        )
        call, prompt = fake_llm(**complete_json)
        with call, prompt:
            response = APIClient().post(f"/api/questions/{question.id}/attempts/", {"response": "Gravity."}, format="json")
        self.assertEqual(response.status_code, 201)
        return Attempt.objects.get(question=question), json.loads(response.content)

    def test_text_answer_graded_by_the_llm_is_saved(self):
        attempt, body = self.post_text_answer(return_value=all_met("Gravity", 1))
        self.assertEqual(attempt.score, 1.0)
        self.assertTrue(attempt.feedback.startswith("10/10. "))
        self.assertEqual(body["score"], 1.0)

    def test_text_answer_is_saved_ungraded_when_the_llm_fails(self):
        attempt, body = self.post_text_answer(side_effect=LLMError("timeout"))
        self.assertIsNone(attempt.score)
        self.assertEqual(attempt.feedback, messages.NOT_GRADED)
        self.assertIsNone(body["score"])  # sent as null, not 0

    def test_review_reasons_are_saved_but_never_sent_to_the_student(self):
        attempt, body = self.post_text_answer(side_effect=LLMError("timeout"))
        self.assertEqual(attempt.review_reasons, [GRADING_FAILED])
        self.assertIsNone(attempt.reviewed_at)
        self.assertNotIn("review_reasons", body)
        self.assertNotIn("reviewed_at", body)

    def test_ungraded_attempts_return_a_null_score(self):
        challenge = Challenge.objects.create(title="Grading", status="ready", simulation_id=1)
        numeric = Question.objects.create(
            challenge=challenge, prompt="Measure.", answer_type="numeric", answer=1.179, tolerance=0.05, unit="s"
        )
        placeholder = Question.objects.get(challenge_id=1)  # the starter's question: answer_type ""
        client = APIClient()
        for question, answer in [(numeric, "abc"), (placeholder, "0")]:
            with self.subTest(question=question.id):
                response = client.post(f"/api/questions/{question.id}/attempts/", {"response": answer}, format="json")
                self.assertEqual(response.status_code, 201)
                self.assertIsNone(json.loads(response.content)["score"])
        wrong = client.post(f"/api/questions/{numeric.id}/attempts/", {"response": "3"}, format="json")
        self.assertEqual(json.loads(wrong.content)["score"], 0.0)  # a real wrong answer is still 0


class NullScoreTests(SimpleTestCase):
    def test_every_ungraded_path_has_a_null_score(self):
        broken = mock.Mock(side_effect=ValueError("bug"))
        cases = [
            (Question(answer_type=""), "x", messages.NO_KEY),
            (choice_question(answer=None), 1, messages.NO_KEY),
            (numeric_question(tolerance=None), "1.18", messages.NO_KEY),
            (choice_question(), "1", messages.CHOICE_INVALID),
            (numeric_question(), "abc", messages.with_unit(messages.NUMERIC_INVALID, "s")),
            (text_question(), "  ", messages.TEXT_EMPTY),
            (text_question(), "a" * (MAX_LENGTH + 1), messages.TEXT_TOO_LONG.format(limit=f"{MAX_LENGTH:,}")),
        ]
        for question, response, feedback in cases:
            with self.subTest(feedback=feedback):
                expected = {"is_correct": False, "score": None, "feedback": feedback, "review_reasons": [], "injection_signals": []}
                self.assertEqual(grade(question, response), expected)
        with mock.patch.dict(GRADERS, {"numeric": broken}), self.assertLogs("challenges.grading", "ERROR"):
            self.assertIsNone(grade(numeric_question(), "1.18")["score"])

    def test_real_answers_keep_their_scores(self):
        self.assertEqual(grade(numeric_question(), "1.18")["score"], 1.0)
        self.assertEqual(grade(numeric_question(), "1.25")["score"], 0.5)
        self.assertEqual(grade(numeric_question(), "3")["score"], 0.0)
        self.assertEqual(grade(choice_question(), 0)["score"], 0.0)


EARTH = "That's the period with Earth's gravity. Check that the Gravity menu is set to Planet X."
HALF = "Period Trace shows a full swing, there and back. Check you didn't time only half of it."
EXAMPLE_WRONG_ANSWERS = [{"value": 1.419, "feedback": EARTH}, {"value": 0.59, "feedback": HALF}]


class WrongAnswerTests(SimpleTestCase):
    def grade(self, response, wrong_answers=EXAMPLE_WRONG_ANSWERS, **fields):
        return grade_numeric(numeric_question(wrong_answers=wrong_answers, **fields), response)

    def test_author_hint_within_the_tolerance(self):
        for x in ["1.419", "1.469", "1.369"]:  # the edges count, like a right answer's
            with self.subTest(x=x):
                self.assertEqual(self.grade(x), {"is_correct": False, "score": 0.0, "feedback": EARTH})
        self.assertEqual(self.grade("0.6")["feedback"], HALF)
        self.assertIn(self.grade("1.5")["feedback"], messages.NUMERIC_WRONG_MESSAGES)  # outside every row

    def test_author_hint_beats_close(self):
        rows = [{"value": 1.26, "feedback": "Specific hint."}]
        self.assertEqual(self.grade("1.25", rows), {"is_correct": False, "score": 0.0, "feedback": "Specific hint."})

    def test_author_hint_beats_the_generic_messages(self):
        self.assertEqual(self.grade("0.5895")["feedback"], HALF)  # without the row: a generic message
        rows = [{"value": 11.79, "feedback": "Divide by the 10 swings you timed."}]
        self.assertEqual(self.grade("11.79", rows)["feedback"], "Divide by the 10 swings you timed.")

    def test_correct_beats_an_author_row(self):
        rows = [{"value": 1.19, "feedback": "Should never show."}]
        self.assertEqual(self.grade("1.18", rows)["feedback"], messages.NUMERIC_CORRECT)

    def test_author_order_decides_ties(self):
        rows = [{"value": 1.5, "feedback": "First."}, {"value": 1.52, "feedback": "Second."}]
        self.assertEqual(self.grade("1.51", rows)["feedback"], "First.")
        self.assertEqual(self.grade("1.51", list(reversed(rows)))["feedback"], "Second.")

    def test_malformed_rows_are_skipped(self):
        good = {"value": 1.5, "feedback": "Good row."}
        junk = ["x", None, {"value": "1.5", "feedback": "S"}, {"value": True, "feedback": "B"}, {"value": 1.5}]
        junk += [{"value": 1.5, "feedback": "  "}, {"value": 1.5, "feedback": 7}]
        self.assertEqual(self.grade("1.5", junk + [good])["feedback"], "Good row.")
        for rows in [junk, None, "junk", {"value": 1.5}]:
            with self.subTest(rows=str(rows)[:40]):
                self.assertIn(self.grade("1.5", rows)["feedback"], messages.NUMERIC_WRONG_MESSAGES)

    def test_hint_never_contains_the_key_unless_the_author_wrote_it(self):
        for x in ["1.419", "0.59", "1.25", "11.79", "3"]:
            with self.subTest(x=x):
                self.assertNotIn(fmt(1.179), number_tokens(self.grade(x)["feedback"]))
        rows = [{"value": 2, "feedback": "The answer is 1.179, said the author."}]
        self.assertIn(fmt(1.179), number_tokens(self.grade("2", rows)["feedback"]))  # the author's words, as written
