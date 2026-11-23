"""generate.py and POST /api/author/generate/: a fake client stands in for the model, nothing reaches OpenAI."""

from unittest import mock

import openai
from rest_framework.test import APIClient

from .bank import example_for, load_bank
from .harness import EvaluatorTestCase
from .tests_evaluate import FARADAY, REQUEST

URL = "/api/author/generate/"


class GenerateEndpointTests(EvaluatorTestCase):
    def setUp(self):
        super().setUp()
        example = example_for(load_bank(), FARADAY)
        self.simulation_, self.reply_, self.slots_, self.gated = self.prepare(example)
        for target, value in (
            ("challenges.generator.generate.gate.check_reply", lambda *a, **k: self.gated),  # the example is a near-copy of itself
            ("challenges.generator.generate.brief.default_slots", lambda count: self.slots_),
        ):
            patcher = mock.patch(target, side_effect=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.api = APIClient()

    def test_a_good_reply_gives_ok_and_a_payload_with_three_questions(self):
        self.fake.script["generate_challenge"] = [self.reply_]
        body = self.api.post(URL, {"simulation": self.simulation_.id}, format="json").json()
        self.assertTrue(body["ok"], body["error"])
        self.assertEqual(len(body["payload"]["questions"]), 3)
        self.assertEqual((body["summary"]["passed"], body["summary"]["of"]), (3, 3))

    def test_an_unknown_simulation_is_a_400(self):
        self.assertEqual(self.api.post(URL, {"simulation": 9999}, format="json").status_code, 400)
        self.assertEqual(self.api.post(URL, {"simulation": self.simulation_.id, "topic": "x" * 201}, format="json").status_code, 400)

    def test_a_failed_first_call_is_ok_false_with_an_error_not_an_exception(self):
        self.fake.script["generate_challenge"] = [openai.APITimeoutError(REQUEST)] * 2
        response = self.api.post(URL, {"simulation": self.simulation_.id}, format="json")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertFalse(body["ok"])
        self.assertIn("timeout", body["error"])
        self.assertIsNone(body["payload"])
