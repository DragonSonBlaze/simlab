"""The teacher's review list: attempts the guardrails marked for a human to look at.

Author-side (it shows students' answers), so it uses the same permissions and throttle as the author
API. The student still got their grade; this is how the teacher learns something needs checking.
"""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .add_challenge_views import AUTHOR_PERMISSIONS
from .guardrails import REVIEW_LABELS
from .models import Attempt

MAX_LISTED = 200  # newest first; enough for a class, and keeps one response small
STATUSES = ("open", "reviewed", "all")


def flagged():
    return Attempt.objects.exclude(review_reasons=[]).select_related("question__challenge")


def review_item(attempt):
    question, challenge = attempt.question, attempt.question.challenge
    return {
        "id": attempt.id,
        "created_at": attempt.created_at,
        "response": attempt.response,
        "is_correct": attempt.is_correct,
        "score": attempt.score,
        "feedback": attempt.feedback,
        # A code the page can style, plus the sentence a teacher reads.
        "reasons": [{"code": code, "label": REVIEW_LABELS.get(code, code)} for code in attempt.review_reasons],
        "injection_signals": attempt.injection_signals,  # the screen's phrase names, e.g. grading_command
        "reviewed_at": attempt.reviewed_at,
        "question": {"id": question.id, "number": question.order + 1, "prompt": question.prompt, "answer_type": question.answer_type},
        "challenge": {"id": challenge.id, "title": challenge.title},
    }


class ReviewListView(APIView):
    permission_classes = AUTHOR_PERMISSIONS
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "author"

    def get(self, request):
        status = request.query_params.get("status", "open")
        if status not in STATUSES:
            return Response({"status": [f"Use one of: {', '.join(STATUSES)}."]}, status=400)
        attempts = flagged()
        if status == "open":
            attempts = attempts.filter(reviewed_at__isnull=True)
        elif status == "reviewed":
            attempts = attempts.filter(reviewed_at__isnull=False)
        return Response(
            {
                "open_count": flagged().filter(reviewed_at__isnull=True).count(),
                "attempts": [review_item(a) for a in attempts.order_by("-created_at", "-id")[:MAX_LISTED]],
            }
        )


class ReviewDetailView(APIView):
    """POST {"reviewed": true} marks a flagged attempt reviewed; false reopens it. Nothing else changes."""

    permission_classes = AUTHOR_PERMISSIONS
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "author"

    def post(self, request, pk):
        attempt = get_object_or_404(flagged(), pk=pk)
        reviewed = request.data.get("reviewed")
        if not isinstance(reviewed, bool):
            return Response({"reviewed": ["Send true or false."]}, status=400)
        attempt.reviewed_at = timezone.now() if reviewed else None
        attempt.save(update_fields=["reviewed_at"])
        return Response(review_item(attempt))
