"""The text grader (grading/text_points.py, text_llm.py, text.py), with the LLM always faked."""

import json

from django.test import SimpleTestCase

from .grading import messages
from .grading.text_llm import (
    CODE_TYPE,
    build_payload,
    code_diagnosis,
    finish,
    first_error,
    quote_found,
    score_of,
    score_prefix,
    validator,
)
from .grading.standardize import standardize
from .grading.text_points import hidden_numbers, misconceptions_for, points_for, references
from .models import Question

RUBRIC = "Mass cancels\n\n  Period depends only on length and g  \n"


def text_question(metadata=None, **fields):
    defaults = {
        "answer_type": "text",
        "prompt": "Explain why changing the mass doesn't change the period.",
        "setup_instructions": "Change Mass 1 and watch Period Trace.",
        "answer": ["Mass cancels, so the period doesn't depend on it.", "The mass cancels out."],
        "rubric": RUBRIC,
        "metadata": metadata or {},
    }
    return Question(**{**defaults, **fields})  # unsaved: no challenge, no database


def ok(**data):
    return {"status": "ok", "data": data}


class PointsTests(SimpleTestCase):
    def test_points_come_from_the_rubric_lines(self):
        points = points_for(text_question())
        self.assertEqual([p["id"] for p in points], [1, 2])
        self.assertEqual([p["text"] for p in points], ["Mass cancels", "Period depends only on length and g"])
        self.assertEqual([p["marks"] for p in points], [1, 1])
        self.assertEqual(points_for(text_question(rubric="")), [])

    def test_extras_are_used_only_when_ok_and_lined_up(self):
        extras = [{"partial_if": " says mass doesn't matter ", "not_enough": "x"}, {"partial_if": "", "not_enough": 3}]
        points = points_for(text_question(ok(points=extras)))
        self.assertEqual(points[0]["partial_if"], "says mass doesn't matter")
        self.assertEqual(points[0]["not_enough"], "x")
        self.assertEqual(points[1]["not_enough"], "")  # not text
        for metadata in [ok(points=extras[:1]), {"status": "failed", "data": {"points": extras}}, {}]:
            with self.subTest(metadata=metadata):
                for point in points_for(text_question(metadata)):
                    self.assertEqual((point["partial_if"], point["not_enough"], point["hint"]), ("", "", ""))

    def test_a_hint_is_kept_only_when_usable(self):
        extras = [{"hint": "Compare the pull and the inertia.", "hint_usable": True}, {"hint": "Leaky.", "hint_usable": "yes"}]
        points = points_for(text_question(ok(points=extras)))
        self.assertEqual([p["hint"] for p in points], ["Compare the pull and the inertia.", ""])

    def test_misconceptions_are_checked(self):
        items = [
            {"id": "heavy_faster", "statement": "Heavier swings faster", "breaks_point": 1, "feedback": "Try it.", "feedback_usable": True},
            {"id": "heavy_faster", "statement": "duplicate", "breaks_point": 2},
            {"id": "", "breaks_point": 1},
            {"statement": "no id", "breaks_point": 1},
            {"id": "out_of_range", "breaks_point": 3},
            {"id": "a_bool", "breaks_point": True},
            {"id": "no_usable_feedback", "statement": "s", "breaks_point": 2, "feedback": "Hidden.", "feedback_usable": False},
            "not a dict",
        ]
        found = misconceptions_for(text_question(ok(misconceptions=items)), 2)
        self.assertEqual(list(found), ["heavy_faster", "no_usable_feedback"])
        self.assertEqual(
            found["heavy_faster"],
            {"id": "heavy_faster", "statement": "Heavier swings faster", "breaks_point": 1, "feedback": "Try it."},
        )
        self.assertEqual(found["no_usable_feedback"]["feedback"], "")
        self.assertEqual(misconceptions_for(text_question(ok(misconceptions="nope")), 2), {})

    def test_hidden_numbers_of_an_unsaved_question_is_empty_without_the_database(self):
        # A SimpleTestCase fails on any database query, so this also proves there is none.
        self.assertEqual(hidden_numbers(text_question()), set())


# --- finish() and the feedback order: a 3-point question and an answer that really contains the quotes ---

THREE_POINTS = "Mass cancels\nMore pull but more inertia\nPeriod depends only on length and g"
ANSWER = "A heavier bob is pulled harder, but it is harder to speed up, so the mass cancels and the period depends on length."
ANSWER_QUOTES = ["the mass cancels", "harder to speed up", "the period depends on length"]
NEXT = "Which quantity did you change in the sim?"


def raw(credits, evidence=None, diagnosis=None, right="", next=NEXT):
    """A fake model output: one point per credit."""
    evidence = evidence or ["" if c == "missing" else ANSWER_QUOTES[i] for i, c in enumerate(credits)]
    return {
        "points": [{"id": i + 1, "evidence": e, "credit": c} for i, (c, e) in enumerate(zip(credits, evidence))],
        "diagnosis": diagnosis or code_diagnosis(credits),
        "feedback": {"right": right, "next": next},
    }


def three_points(hints=("", "", "")):
    points = points_for(text_question(rubric=THREE_POINTS))
    for point, hint in zip(points, hints):
        point["hint"] = hint
    return points


def run(output, points=None, misconceptions=None, hidden=(), refs=None, answer=ANSWER):
    """finish() on the 3-point question, with this file's defaults."""
    refs = references(text_question()) if refs is None else refs
    return finish(output, answer, points or three_points(), misconceptions or {}, set(hidden), refs)


def diagnosis(kind, point, misconception_id="", step_from="", step_to=""):
    return {"type": kind, "point": point, "misconception_id": misconception_id, "step_from": step_from, "step_to": step_to}


class PayloadTests(SimpleTestCase):
    def test_payload_keys_in_order_and_nothing_secret(self):
        points = three_points(hints=("SECRET HINT", "", ""))
        misconceptions = {"heavy": {"id": "heavy", "statement": "Heavier is faster", "breaks_point": 1, "feedback": "SECRET FEEDBACK"}}
        payload = build_payload(text_question(rubric=THREE_POINTS), ANSWER, points, misconceptions)
        self.assertEqual(
            list(payload),
            ["question", "setup_instructions", "reference_answers", "points", "misconceptions", "student_answer"],
        )
        self.assertEqual(list(payload["points"][0]), ["id", "text", "partial_if", "not_enough"])
        self.assertEqual(payload["misconceptions"], [{"id": "heavy", "statement": "Heavier is faster", "breaks_point": 1}])
        text = json.dumps(payload)
        for secret in ["SECRET HINT", "SECRET FEEDBACK", '"marks"', '"hint"', '"feedback"']:
            self.assertNotIn(secret, text)
        self.assertEqual(payload["student_answer"], ANSWER)

    def test_validator(self):
        validate = validator(3)
        validate({"points": [{"id": 1}, {"id": 2}, {"id": 3}]})
        for ids in [[1, 2], [1, 3, 2], []]:
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                validate({"points": [{"id": i} for i in ids]})


class FinishTests(SimpleTestCase):
    def test_all_met(self):
        grade = run(raw(["met", "met", "met"]))
        self.assertEqual((grade.path, grade.score, grade.is_correct), ("llm", 1.0, True))
        self.assertTrue(grade.feedback.startswith("10/10. "))
        self.assertEqual(grade.evidence, ANSWER_QUOTES)

    def test_met_partly_missing_is_half(self):
        grade = run(raw(["met", "partly", "missing"]))
        self.assertEqual((grade.score, grade.is_correct), (0.5, False))
        self.assertTrue(grade.feedback.startswith("5/10. "))
        self.assertEqual(grade.evidence[2], "")

    def test_weighted_marks(self):
        self.assertEqual(score_of(["met", "missing"], [3, 1]), 0.75)

    def test_a_quote_not_in_the_answer_becomes_missing_and_drops_the_models_text(self):
        output = raw(["met", "met", "met"], evidence=["mass is irrelevant", ANSWER_QUOTES[1], ANSWER_QUOTES[2]], right="Good start.")
        grade = run(output)
        self.assertEqual(grade.credits, ["missing", "met", "met"])
        self.assertEqual(grade.quote_failures, [1])
        self.assertIn(grade.feedback_source, ("hint", "fallback"))
        self.assertNotIn(NEXT, grade.feedback)
        self.assertNotIn("Good start.", grade.feedback)

    def test_quote_matching_ignores_case_and_punctuation_but_not_part_words(self):
        answer_std = standardize("So the mass cancels, and that's it.")
        self.assertTrue(quote_found("Mass CANCELS!", answer_std))
        self.assertFalse(quote_found("mass can", answer_std))
        self.assertFalse(quote_found("", answer_std))

    def test_a_wrong_point_with_a_real_quote_stays_wrong(self):
        grade = run(raw(["wrong", "met", "met"]))
        self.assertEqual(grade.credits[0], "wrong")
        self.assertEqual(grade.score, 2 / 3)

    def test_the_models_diagnosis_is_kept_when_it_fits(self):
        grade = run(raw(["met", "missing", "met"], diagnosis=diagnosis("missing_idea", 2)))
        self.assertEqual(grade.diagnosis_source, "llm")
        self.assertEqual(grade.diagnosis["type"], "missing_idea")

    def test_a_diagnosis_that_doesnt_fit_is_rebuilt(self):
        cases = {
            "a later point than the first error": (["met", "missing", "missing"], diagnosis("missing_idea", 3)),
            "incomplete on a missing point": (["met", "missing", "met"], diagnosis("incomplete", 2)),
            "none while a point is missing": (["met", "missing", "met"], diagnosis("none", 0)),
            "off_topic while a point is met": (["met", "missing", "missing"], diagnosis("off_topic", 0)),
        }
        for name, (credits, model_diagnosis) in cases.items():
            with self.subTest(name):
                grade = run(raw(credits, diagnosis=model_diagnosis, right="Nice."))
                self.assertEqual(grade.diagnosis_source, "code")
                self.assertEqual(grade.diagnosis["type"], CODE_TYPE[credits[grade.diagnosis["point"] - 1]])
                self.assertNotIn(NEXT, grade.feedback)
                self.assertNotIn("Nice.", grade.feedback)

    def test_a_wrong_point_beats_an_earlier_missing_one(self):
        self.assertEqual(first_error(["missing", "wrong"]), 2)
        self.assertEqual(first_error(["partly", "missing"]), 2)
        self.assertEqual(first_error(["met", "met"]), 0)

    def test_misconception_id_is_kept_only_when_known_and_the_type_fits(self):
        known = {"heavy": {"id": "heavy", "statement": "s", "breaks_point": 1, "feedback": ""}}
        credits = ["wrong", "met", "met"]
        kept = run(raw(credits, diagnosis=diagnosis("misconception", 1, "heavy")), misconceptions=known)
        self.assertEqual((kept.diagnosis["misconception_id"], kept.diagnosis_source), ("heavy", "llm"))
        unknown = run(raw(credits, diagnosis=diagnosis("misconception", 1, "nope")), misconceptions=known)
        self.assertEqual((unknown.diagnosis["misconception_id"], unknown.diagnosis_source), ("", "llm"))
        wrong_type = run(raw(credits, diagnosis=diagnosis("contradiction", 1, "heavy")), misconceptions=known)
        self.assertEqual(wrong_type.diagnosis["misconception_id"], "")

    def test_steps_not_in_the_answer_are_blanked(self):
        model = diagnosis("missing_idea", 2, step_from="A heavier bob is pulled harder", step_to="so it falls faster")
        grade = run(raw(["met", "missing", "met"], diagnosis=model))
        self.assertEqual(grade.diagnosis["step_from"], "A heavier bob is pulled harder")
        self.assertEqual(grade.diagnosis["step_to"], "")


class FeedbackOrderTests(SimpleTestCase):
    def test_stored_misconception_feedback_comes_first(self):
        known = {"heavy": {"id": "heavy", "statement": "s", "breaks_point": 1, "feedback": "Compare two masses."}}
        grade = run(raw(["wrong", "met", "met"], diagnosis=diagnosis("misconception", 1, "heavy")), misconceptions=known)
        self.assertEqual(grade.feedback_source, "misconception")
        self.assertTrue(grade.feedback.endswith("Compare two masses."))
        self.assertNotIn(NEXT, grade.feedback)

    def test_the_models_sentences_when_they_pass(self):
        grade = run(raw(["met", "partly", "missing"], right="You saw that the mass cancels."))
        self.assertEqual(grade.feedback_source, "llm")
        self.assertEqual(grade.feedback, f"5/10. You saw that the mass cancels. {NEXT}")

    def test_right_is_dropped_when_nothing_is_met_or_partly(self):
        grade = run(raw(["wrong", "missing", "missing"], right="Something right."))
        self.assertEqual(grade.feedback, f"0/10. {NEXT}")

    def test_a_too_long_next_falls_back_to_the_hint_then_the_fallback(self):
        long_next = "x" * 301
        with_hint = run(raw(["met", "missing", "met"], next=long_next), points=three_points(hints=("", "Think about inertia.", "")))
        self.assertEqual((with_hint.feedback_source, with_hint.feedback), ("hint", "6.7/10. Think about inertia."))
        without = run(raw(["met", "missing", "met"], next=long_next))
        self.assertEqual((without.feedback_source, without.feedback), ("fallback", "6.7/10. " + messages.TEXT_FALLBACK))

    def test_a_hidden_number_is_never_shown(self):
        grade = run(raw(["met", "missing", "met"], next="Planet X has g = 14.2, check it."), hidden={"14.2"})
        self.assertEqual(grade.feedback_source, "fallback")

    def test_a_pasted_reference_or_point_is_never_shown(self):
        credits = ["met", "missing", "met"]
        reference = run(raw(credits, next="Remember: the mass cancels out."), refs=["The mass cancels out."])
        self.assertEqual(reference.feedback_source, "fallback")
        point = run(raw(credits, next="Hint: period depends only on length and g."), refs=[])
        self.assertEqual(point.feedback_source, "fallback")
        short = run(raw(credits, next="Why does mass cancel out?"), refs=["mass cancel out"])
        self.assertEqual(short.feedback_source, "llm")

    def test_all_met_with_an_unusable_next_says_correct(self):
        grade = run(raw(["met", "met", "met"], next=""))
        self.assertEqual((grade.feedback_source, grade.feedback), ("fallback", "10/10. " + messages.TEXT_EXACT_MATCH))

    def test_score_prefix(self):
        self.assertEqual(score_prefix(1.0), "10/10. ")
        self.assertEqual(score_prefix(0.8333), "8.3/10. ")
        self.assertEqual(score_prefix(0.5), "5/10. ")
        self.assertEqual(score_prefix(0.0), "0/10. ")
