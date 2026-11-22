"""Per-question results for the teacher: what students submitted, how they scored, what feedback they got.

Author-side (it shows students' answers), so it uses the author API's permissions and throttle. One
query for the questions and one for the attempts; the counting is plain Python, which is fine at the
scale of a class.
"""

from collections import Counter

from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .add_challenge_views import AUTHOR_PERMISSIONS
from .models import Attempt, Challenge

MAX_ANSWERS = 50   # the latest answers listed per question
MAX_FEEDBACK = 10  # the most common feedback texts listed per question


def is_index(value, choices):
    # bool is a subclass of int in Python, so True would otherwise count as option 1.
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < len(choices)


def question_stats(question, attempts):
    """The numbers for one question. `attempts` are its attempts, newest first."""
    graded = [a for a in attempts if a.score is not None]
    distribution = Counter(round(a.score * 10) for a in graded)  # scores out of 10, to the nearest whole mark
    stats = {
        "id": question.id,
        "number": question.order + 1,
        "prompt": question.prompt,
        "answer_type": question.answer_type,
        "attempts": len(attempts),
        "graded": len(graded),
        "correct": sum(1 for a in attempts if a.is_correct),
        "needs_review": sum(1 for a in attempts if a.review_reasons and a.reviewed_at is None),
        "average_score": sum(a.score for a in graded) / len(graded) if graded else None,
        "score_distribution": [{"score": mark, "count": distribution.get(mark, 0)} for mark in range(11)],
        # What students were told, most common first: the teacher's view of the feedback.
        "feedback": [{"text": text, "count": count} for text, count in Counter(a.feedback for a in attempts if a.feedback).most_common(MAX_FEEDBACK)],
        "answers": [
            {
                "id": a.id,
                "response": a.response,
                "score": a.score,
                "is_correct": a.is_correct,
                "feedback": a.feedback,
                "created_at": a.created_at,
                "flagged": bool(a.review_reasons) and a.reviewed_at is None,
            }
            for a in attempts[:MAX_ANSWERS]
        ],
    }
    if question.answer_type == "choice":
        choices = question.choices or []
        picks = Counter(a.response for a in attempts if is_index(a.response, choices))
        stats["options"] = [
            {"index": i, "text": text, "count": picks.get(i, 0), "is_correct": i == question.answer}
            for i, text in enumerate(choices)
        ]
        stats["invalid"] = len(attempts) - sum(picks.values())
    return stats


class ChallengeStatsView(APIView):
    permission_classes = AUTHOR_PERMISSIONS
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "author"

    def get(self, request, pk):
        challenge = get_object_or_404(Challenge, pk=pk)
        questions = list(challenge.questions.order_by("order", "id"))
        by_question = {q.id: [] for q in questions}
        for attempt in Attempt.objects.filter(question__challenge=challenge).order_by("-created_at", "-id"):
            by_question[attempt.question_id].append(attempt)
        return Response(
            {
                "challenge": {"id": challenge.id, "title": challenge.title},
                "questions": [question_stats(q, by_question[q.id]) for q in questions],
            }
        )
