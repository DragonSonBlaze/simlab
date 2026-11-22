"""The teacher's per-question results (stats_views.py)."""

from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Attempt, Challenge, Question


class StatsTests(TestCase):
    fixtures = ["examples"]

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.challenge = Challenge.objects.create(title="Photo", status="ready", simulation_id=3)
        self.choice = Question.objects.create(
            challenge=self.challenge, order=0, prompt="Predict.", answer_type="choice", choices=["a", "b", "c"], answer=2
        )
        self.text = Question.objects.create(challenge=self.challenge, order=1, prompt="Explain.", answer_type="text", rubric="x")
        for response, correct, score, feedback in [(2, True, 1.0, "Right."), (2, True, 1.0, "Right."), (0, False, 0.0, "Try."), (True, False, None, "Pick one.")]:
            Attempt.objects.create(question=self.choice, response=response, is_correct=correct, score=score, feedback=feedback)
        for score in [1.0, 2 / 3, 1 / 3, None]:
            Attempt.objects.create(
                question=self.text, response=f"answer {score}", is_correct=score == 1.0, score=score, feedback=f"fb {score}",
                review_reasons=["grading_failed"] if score is None else [],
            )
        self.url = f"/api/author/challenges/{self.challenge.id}/stats/"

    def stats(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_choice_counts_each_option(self):
        q = self.stats()["questions"][0]
        self.assertEqual((q["number"], q["attempts"], q["graded"], q["correct"]), (1, 4, 3, 2))
        self.assertEqual([(o["text"], o["count"], o["is_correct"]) for o in q["options"]], [("a", 1, False), ("b", 0, False), ("c", 2, True)])
        self.assertEqual(q["invalid"], 1)  # True isn't an option index
        self.assertAlmostEqual(q["average_score"], 2 / 3)
        self.assertEqual(q["feedback"][0], {"text": "Right.", "count": 2})

    def test_text_scores_answers_and_flags(self):
        q = self.stats()["questions"][1]
        self.assertNotIn("options", q)
        self.assertAlmostEqual(q["average_score"], 2 / 3)
        counts = {row["score"]: row["count"] for row in q["score_distribution"]}
        self.assertEqual((counts[10], counts[7], counts[3], sum(counts.values())), (1, 1, 1, 3))
        self.assertEqual(len(q["answers"]), 4)
        self.assertEqual(q["answers"][0]["response"], "answer None")  # newest first
        self.assertTrue(q["answers"][0]["flagged"])
        self.assertEqual(q["needs_review"], 1)

    def test_no_attempts_and_unknown_challenge(self):
        empty = Challenge.objects.create(title="Empty", status="ready", simulation_id=3)
        Question.objects.create(challenge=empty, prompt="p", answer_type="text")
        q = self.client.get(f"/api/author/challenges/{empty.id}/stats/").json()["questions"][0]
        self.assertEqual((q["attempts"], q["average_score"], q["answers"]), (0, None, []))
        self.assertEqual(self.client.get("/api/author/challenges/999999/stats/").status_code, 404)
