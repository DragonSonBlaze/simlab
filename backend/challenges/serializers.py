from rest_framework import serializers

from .models import Attempt, Challenge, Question, Simulation, SimulationEvent


class SimulationSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Simulation
        fields = ["id", "kind", "title", "description", "embed_path", "parameters", "readouts", "tools"]


class SimulationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Simulation
        fields = ["id", "kind", "title", "description", "embed_path", "html", "parameters", "readouts", "tools"]


class SimulationCardSerializer(serializers.ModelSerializer):
    challenge_ids = serializers.PrimaryKeyRelatedField(source="challenges", many=True, read_only=True)

    class Meta:
        model = Simulation
        fields = [
            "id",
            "kind",
            "title",
            "description",
            "embed_path",
            "html",
            "parameters",
            "readouts",
            "tools",
            "physics_model",
            "challenge_ids",
        ]


class ChallengeSummarySerializer(serializers.ModelSerializer):
    simulation_kind = serializers.CharField(source="simulation.kind", default=None, read_only=True)

    class Meta:
        model = Challenge
        fields = ["id", "title", "status", "error", "simulation_kind", "created_at"]


class QuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Question
        # symbols: the LaTeX symbols an algebra answer may use. Never the answer itself.
        fields = ["id", "order", "kind", "prompt", "setup_instructions", "sim_setup", "answer_type", "choices", "unit", "symbols"]


class ChallengeDetailSerializer(serializers.ModelSerializer):
    simulation = SimulationSerializer(read_only=True, allow_null=True)
    questions = QuestionSerializer(many=True, read_only=True)

    class Meta:
        model = Challenge
        fields = [
            "id",
            "title",
            "status",
            "error",
            "statement",
            "learning_goals",
            "simulation",
            "questions",
            "created_at",
        ]


class AttemptCreateSerializer(serializers.Serializer):
    response = serializers.JSONField()
    sim_state = serializers.JSONField(required=False, default=dict)


class AttemptSerializer(serializers.ModelSerializer):
    class Meta:
        model = Attempt
        fields = ["id", "question", "response", "is_correct", "score", "feedback", "created_at"]


class SimulationEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = SimulationEvent
        fields = ["id", "question", "kind", "params", "readouts", "sim_time", "created_at"]
        read_only_fields = ["id", "created_at"]
