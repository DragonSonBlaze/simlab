"""The text grader (grading/text_points.py, text_llm.py, text.py), with the LLM always faked."""

from django.test import SimpleTestCase

from .grading.text_points import hidden_numbers, misconceptions_for, points_for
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
