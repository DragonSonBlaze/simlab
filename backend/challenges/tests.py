from django.test import TestCase
from rest_framework.test import APIClient

from .models import Challenge, Question, Simulation, SimulationEvent


def make_generated_simulation():
    return Simulation.objects.create(kind="generated", title="Generated", html="<!doctype html><html><body></body></html>")


class SimulationApiTests(TestCase):
    fixtures = ["examples"]

    def setUp(self):
        self.client = APIClient()

    def test_library_lists_phet_simulations(self):
        response = self.client.get("/api/simulations/")
        self.assertEqual(response.status_code, 200)
        kinds = {item["kind"] for item in response.data}
        self.assertEqual(kinds, {"phet"})
        self.assertNotIn("html", response.data[0])

    def test_library_filters_by_kind(self):
        response = self.client.get("/api/simulations/?kind=phet")
        self.assertTrue(response.data)
        self.assertTrue(all(item["kind"] == "phet" for item in response.data))
        self.assertTrue(all(item["embed_path"].startswith("/phet/") for item in response.data))

    def test_sim_card(self):
        response = self.client.get("/api/simulations/1/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["physics_model"])
        self.assertTrue(response.data["tools"])
        self.assertIn(1, response.data["challenge_ids"])


class ChallengeApiTests(TestCase):
    fixtures = ["examples"]

    def setUp(self):
        self.client = APIClient()

    def test_examples_are_listed(self):
        response = self.client.get("/api/challenges/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(all(item["status"] == "ready" for item in response.data))
        self.assertEqual({item["simulation_kind"] for item in response.data}, {"phet"})

    def test_phet_challenge_detail(self):
        response = self.client.get("/api/challenges/1/")
        self.assertEqual(response.data["simulation"]["kind"], "phet")
        self.assertTrue(response.data["simulation"]["embed_path"])
        question = response.data["questions"][0]
        self.assertTrue(question["setup_instructions"])
        self.assertNotIn("answer", question)
        self.assertNotIn("rubric", question)
        self.assertNotIn("physics_model", response.data["simulation"])

    def test_generated_challenge_detail(self):
        challenge = Challenge.objects.create(title="Generated", status="ready", simulation=make_generated_simulation())
        response = self.client.get(f"/api/challenges/{challenge.id}/")
        self.assertTrue(response.data["simulation"]["html"])

    def test_detail_without_simulation(self):
        challenge = Challenge.objects.create(title="Pending", status="pending")
        response = self.client.get(f"/api/challenges/{challenge.id}/")
        self.assertIsNone(response.data["simulation"])

    def test_attempt_is_saved(self):
        question = Question.objects.filter(challenge_id=1).first()
        response = self.client.post(
            f"/api/questions/{question.id}/attempts/",
            {"response": "0", "sim_state": {"params": {"length": 0.7}}},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        attempt = question.attempts.get()
        self.assertEqual(attempt.response, "0")
        self.assertEqual(attempt.sim_state["params"]["length"], 0.7)


class SimulationEventTests(TestCase):
    fixtures = ["examples"]

    def setUp(self):
        self.client = APIClient()
        self.simulation = make_generated_simulation()
        self.challenge = Challenge.objects.create(title="Generated", status="ready", simulation=self.simulation)
        Question.objects.create(challenge=self.challenge, prompt="Q", sim_setup={"a": 1})

    def test_event_is_saved(self):
        question = self.challenge.questions.first()
        response = self.client.post(
            f"/api/simulations/{self.simulation.id}/events/",
            {"kind": "setup_applied", "question": question.id, "params": {"a": 1}},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(SimulationEvent.objects.get().params["a"], 1)

    def test_event_rejects_question_from_other_simulation(self):
        other = Question.objects.exclude(challenge__simulation=self.simulation).first()
        response = self.client.post(
            f"/api/simulations/{self.simulation.id}/events/",
            {"kind": "params_changed", "question": other.id},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_unknown_simulation(self):
        missing = Simulation.objects.count() + 100
        response = self.client.post(f"/api/simulations/{missing}/events/", {"kind": "params_changed"}, format="json")
        self.assertEqual(response.status_code, 404)
