from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .grading import grade
from .models import Attempt, Challenge, Question, Simulation
from .serializers import (
    AttemptCreateSerializer,
    AttemptSerializer,
    ChallengeDetailSerializer,
    ChallengeSummarySerializer,
    SimulationCardSerializer,
    SimulationEventSerializer,
    SimulationSummarySerializer,
)


class SimulationListView(APIView):
    def get(self, request):
        simulations = Simulation.objects.order_by("kind", "id")
        kind = request.query_params.get("kind")
        if kind:
            simulations = simulations.filter(kind=kind)
        return Response(SimulationSummarySerializer(simulations, many=True).data)


class SimulationDetailView(APIView):
    def get(self, request, pk):
        simulation = get_object_or_404(Simulation.objects.prefetch_related("challenges"), pk=pk)
        return Response(SimulationCardSerializer(simulation).data)


class ChallengeListView(APIView):
    def get(self, request):
        challenges = Challenge.objects.select_related("simulation").order_by("-created_at")
        return Response(ChallengeSummarySerializer(challenges, many=True).data)


class ChallengeDetailView(APIView):
    def get(self, request, pk):
        challenge = get_object_or_404(
            Challenge.objects.select_related("simulation").prefetch_related("questions"), pk=pk
        )
        return Response(ChallengeDetailSerializer(challenge).data)


class AttemptCreateView(APIView):
    def post(self, request, pk):
        question = get_object_or_404(Question.objects.select_related("challenge"), pk=pk)
        serializer = AttemptCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            graded = grade(question, serializer.validated_data["response"])
        except NotImplementedError:
            graded = {"feedback": "Answer saved. Grading is not implemented yet."}
        attempt = Attempt.objects.create(
            question=question,
            response=serializer.validated_data["response"],
            sim_state=serializer.validated_data["sim_state"],
            **graded,
        )
        return Response(AttemptSerializer(attempt).data, status=status.HTTP_201_CREATED)


class SimulationEventCreateView(APIView):
    def post(self, request, pk):
        simulation = get_object_or_404(Simulation, pk=pk)
        serializer = SimulationEventSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        question = serializer.validated_data.get("question")
        if question and question.challenge.simulation_id != simulation.id:
            return Response({"question": ["Question does not use this simulation."]}, status=status.HTTP_400_BAD_REQUEST)
        serializer.save(simulation=simulation)
        return Response(serializer.data, status=status.HTTP_201_CREATED)
