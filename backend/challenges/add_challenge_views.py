"""Author API: list, read (with answer keys), create, update and delete challenges.

Student endpoints are in views.py and never expose answer keys; these do, so they are kept apart.
"""

from django.db.models import Count, Prefetch
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .author_serializers import AuthorChallengeSerializer, AuthorChallengeSummarySerializer, ChallengeWriteSerializer
from .authoring import save_challenge
from .checks import check_challenge
from .metadata import build_metadata
from .models import Challenge, Question

# The one place to lock the author API down: swap AllowAny for an IsAuthor permission once logins exist.
AUTHOR_PERMISSIONS = [AllowAny]


def save_response(request, challenge=None, status_code=status.HTTP_200_OK):
    """Validate (400 on errors, nothing written), make the metadata, save, then add the warnings."""
    serializer = ChallengeWriteSerializer(data=request.data, context={"challenge": challenge})
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    # LLM calls first, outside any transaction: a call takes seconds, and a database transaction
    # must not stay open across a network call. Unchanged questions reuse what's stored.
    existing = dict(challenge.questions.values_list("id", "metadata")) if challenge else {}
    metadata, metadata_warnings = build_metadata(
        data["questions"], data["simulation"], existing, challenge, topics=data["learning_goals"]
    )
    challenge, question_ids = save_challenge(data, challenge, metadata)
    warnings = check_challenge(data, challenge.simulation) + metadata_warnings
    body = {"id": challenge.id, "question_ids": question_ids, "warnings": warnings, "metadata": metadata}
    return Response(body, status=status_code)


class AuthorChallengeListView(APIView):
    permission_classes = AUTHOR_PERMISSIONS
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "author"

    def get(self, request):
        # Counted in SQL. distinct=True because the attempts join repeats each question row.
        challenges = (
            Challenge.objects.select_related("simulation")
            .annotate(
                question_count=Count("questions", distinct=True),
                attempt_count=Count("questions__attempts", distinct=True),
            )
            .order_by("-created_at")
        )
        return Response(AuthorChallengeSummarySerializer(challenges, many=True).data)

    def post(self, request):
        return save_response(request, status_code=status.HTTP_201_CREATED)


class AuthorChallengeDetailView(APIView):
    permission_classes = AUTHOR_PERMISSIONS
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "author"

    def get(self, request, pk):
        # attempt_count per question lets the editor warn before removing a question students answered.
        questions = Question.objects.annotate(attempt_count=Count("attempts")).order_by("order", "id")
        challenge = get_object_or_404(Challenge.objects.prefetch_related(Prefetch("questions", queryset=questions)), pk=pk)
        return Response(AuthorChallengeSerializer(challenge).data)

    def put(self, request, pk):
        challenge = get_object_or_404(Challenge, pk=pk)
        return save_response(request, challenge)

    def delete(self, request, pk):
        challenge = get_object_or_404(Challenge, pk=pk)
        challenge.delete()  # the database cascades to its questions and their attempts
        return Response(status=status.HTTP_204_NO_CONTENT)
