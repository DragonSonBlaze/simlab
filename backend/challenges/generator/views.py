"""POST /api/author/generate/: "Generate with AI". Synchronous (one to two minutes); nothing is saved."""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from ..add_challenge_views import AUTHOR_PERMISSIONS
from ..models import Simulation
from . import generate as generator

MAX_TOPIC = 200


class GenerateView(APIView):
    permission_classes = AUTHOR_PERMISSIONS
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "author"

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        topic = data.get("topic", "")
        if topic is None:
            topic = ""
        if not isinstance(topic, str) or len(topic) > MAX_TOPIC:
            return Response({"error": f"The topic must be text of at most {MAX_TOPIC} characters."}, status=status.HTTP_400_BAD_REQUEST)
        sim_id = data.get("simulation")
        simulation = Simulation.objects.filter(pk=sim_id).first() if isinstance(sim_id, int) and not isinstance(sim_id, bool) else None
        if simulation is None:
            return Response({"error": "Pick a simulation that exists."}, status=status.HTTP_400_BAD_REQUEST)
        return Response(generator.generate(simulation, topic=topic))
