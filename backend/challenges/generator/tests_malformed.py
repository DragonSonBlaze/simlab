"""The gate never crashes: a malformed reply stops at G1, and a card that can't be used is a G13 reject before
anything else (the b1 review's finding 3)."""

from ..models import Simulation
from . import gate
from .bank import example_for, load_bank
from .harness import GateTestCase

FARADAY = "Faraday's Electromagnetic Lab: Pickup Coil"


class MalformedReplyTests(GateTestCase):
    def setUp(self):
        super().setUp()
        self.bank = load_bank()
        self.example = example_for(self.bank, FARADAY)

    def check(self, reply):
        return gate.check_reply(self.simulation(self.example), reply, self.slots(self.example), bank=self.bank)

    def assertStopsAtG1(self, reply):
        result = self.check(reply)  # must not raise
        self.assertEqual(result["slots"], [], "no candidate is checked when the plan can't be read")
        self.assertIn("G1", gate.fired(result["plan"]))

    def test_a_reply_that_isnt_an_object(self):
        for reply in ("not json", None, [], 42):
            with self.subTest(reply=reply):
                self.assertStopsAtG1(reply)

    def test_a_plan_field_that_is_null(self):
        for name in ("facts", "learning_goals", "storyline", "title", "statement", "slots"):
            with self.subTest(name):
                reply = self.reply(self.example)
                reply[name] = None
                self.assertStopsAtG1(reply)

    def test_a_plan_field_that_is_missing(self):
        for name in ("facts", "learning_goals", "slots"):
            with self.subTest(name):
                reply = self.reply(self.example)
                del reply[name]
                self.assertStopsAtG1(reply)

    def test_facts_of_the_wrong_kind(self):
        reply = self.reply(self.example)
        reply["facts"] = ["f1", 2, None]
        self.assertStopsAtG1(reply)

    def test_a_slot_whose_candidates_are_null(self):
        reply = self.reply(self.example)
        reply["slots"][0]["candidates"] = None
        self.assertStopsAtG1(reply)

    def test_a_candidate_that_is_null(self):
        reply = self.reply(self.example)
        reply["slots"][1]["candidates"][0] = None
        self.assertStopsAtG1(reply)

    def test_a_candidate_with_a_null_field_is_rejected_alone(self):
        reply = self.reply(self.example)
        reply["slots"][0]["candidates"][0]["prompt"] = None
        result = self.check(reply)
        self.assertEqual(gate.rejected(result["plan"]), [])
        self.assertIn("G1", gate.fired(result["slots"][0][0]))
        twin = result["slots"][0][1]
        self.assertNotIn("G1", gate.fired(twin), "its twin is still read")
        # The twin is the example question itself, so the only reject is G12 (a copy of the example bank):
        # proof that the checks after G1 ran on it.
        self.assertEqual(gate.fired(twin), {"G12"})

    def test_a_well_formed_reply_still_goes_all_the_way(self):
        result = self.check(self.reply(self.example))
        self.assertEqual(len(result["slots"]), 3)
        self.assertEqual(gate.rejected(result["plan"]), [])


class UnusableCardTests(GateTestCase):
    def setUp(self):
        super().setUp()
        self.bank = load_bank()
        self.example = example_for(self.bank, FARADAY)

    def check(self, simulation):
        return gate.check_reply(simulation, self.reply(self.example), self.slots(self.example), bank=self.bank)

    def test_a_card_with_nothing_to_observe(self):
        bare = Simulation.objects.create(title="Bare", parameters=[{"name": "x", "label": "X", "unit": "m", "min": 0, "max": 1}])
        result = self.check(bare)  # must not raise
        self.assertEqual(result["slots"], [])
        self.assertEqual(gate.fired(result["plan"]), {"G13"})
        self.assertIn("nothing can be observed", result["plan"][0].reason)

    def test_a_card_with_nothing_to_set(self):
        still = Simulation.objects.create(title="Still", readouts=[{"name": "r", "label": "R", "unit": "m"}])
        result = self.check(still)
        self.assertEqual(gate.fired(result["plan"]), {"G13"})
        self.assertIn("nothing to set up", result["plan"][0].reason)
