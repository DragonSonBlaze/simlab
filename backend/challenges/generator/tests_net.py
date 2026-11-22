"""The last-resort net (safety.py): off while tests run, so a bug fails its test; on, an unexpected exception inside
a public entry point is logged and becomes an INTERNAL result (or a brief error). The net is turned on here and
nowhere else, with override_settings(GENERATOR_NET_IN_TESTS=True)."""

from unittest import mock

from django.test import override_settings

from . import brief, gate, safety, schema
from .bank import example_for, load_bank
from .brief import Card, build_brief, default_slots
from .convert import example_candidate
from .harness import GateTestCase

FARADAY = "Faraday's Electromagnetic Lab: Pickup Coil"


class NetTests(GateTestCase):
    def setUp(self):
        super().setUp()
        self.bank = load_bank()
        self.example = example_for(self.bank, FARADAY)
        self.sim = self.simulation(self.example)
        self.reply_ = self.reply(self.example)
        self.request = self.slots(self.example)
        self.context = gate.make_context(self.sim, self.request[0], self.reply_, bank=self.bank)
        self.candidate = example_candidate(self.example, 0, Card(self.sim))

    def internal(self, results, level=gate.REJECT):
        found = [r for r in results if r.check == "INTERNAL"]
        self.assertEqual(len(found), 1, results)
        self.assertEqual(found[0].level, level)
        return found[0]

    def test_net_is_off_in_tests(self):
        self.assertFalse(safety.net_on())
        with mock.patch.object(gate, "g4_names", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                gate.check_candidate(self.candidate, self.context)

    @override_settings(GENERATOR_NET_IN_TESTS=True)
    def test_a_crash_in_a_candidate_is_an_internal_reject_and_is_logged_once(self):
        self.assertTrue(safety.net_on())
        with mock.patch.object(gate, "g4_names", side_effect=RuntimeError("boom")):
            with self.assertLogs("challenges.generator", "ERROR") as logged:
                results = gate.check_candidate(self.candidate, self.context)
        result = self.internal(results)
        self.assertEqual((result.where, "RuntimeError" in result.reason, "boom" in result.reason), ("the candidate", True, True))
        self.assertEqual(len(logged.records), 1)
        self.assertTrue(logged.records[0].exc_info)
        self.assertTrue(len(results) > 1 or results[0].check == "INTERNAL")

    @override_settings(GENERATOR_NET_IN_TESTS=True)
    def test_a_crash_in_a_plan_keeps_what_was_found_before_it(self):
        self.enterContext(self.assertLogs("challenges.generator", "ERROR"))  # the net logs; keep it off the test output
        self.reply_["facts"][0]["quote"] = "invented words that are nowhere on the card"
        with mock.patch.object(gate, "guard_plan", side_effect=RuntimeError("boom")):
            results = gate.check_plan(self.reply_, self.request, self.context)
        self.assertEqual(self.internal(results).where, "the plan")
        self.assertEqual(gate.fired(results), {"G14", "INTERNAL"}, "the G14 reject found before the crash is kept")

    @override_settings(GENERATOR_NET_IN_TESTS=True)
    def test_a_crash_in_the_reply_is_one_internal_reject(self):
        self.enterContext(self.assertLogs("challenges.generator", "ERROR"))  # the net logs; keep it off the test output
        with mock.patch.object(gate, "make_context", side_effect=KeyError("slot")):
            result = gate.check_reply(self.sim, self.reply_, self.request, bank=self.bank)
        self.assertEqual(set(result), {"plan", "slots"})
        self.assertEqual(result["slots"], [])
        self.assertEqual(len(result["plan"]), 1)
        self.assertEqual((result["plan"][0].check, result["plan"][0].level, result["plan"][0].where), ("INTERNAL", "reject", "the reply"))

    @override_settings(GENERATOR_NET_IN_TESTS=True)
    def test_one_crashing_candidate_does_not_discard_its_siblings(self):
        self.enterContext(self.assertLogs("challenges.generator", "ERROR"))  # the net logs; keep it off the test output
        real = gate.g4_names
        calls = []

        def crash_once(candidate, ctx):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("boom")
            return real(candidate, ctx)

        with mock.patch.object(gate, "g4_names", crash_once):
            result = gate.check_reply(self.sim, self.reply_, self.request, bank=self.bank)
        checks = [[{r.check for r in candidate} for candidate in slot] for slot in result["slots"]]
        self.assertIn("INTERNAL", checks[0][0])
        self.assertNotIn("INTERNAL", checks[0][1])
        self.assertEqual(len(result["slots"]), 3)

    @override_settings(GENERATOR_NET_IN_TESTS=True)
    def test_a_crash_between_questions_is_one_internal_warning(self):
        self.enterContext(self.assertLogs("challenges.generator", "ERROR"))  # the net logs; keep it off the test output
        other = example_candidate(self.example, 1, Card(self.sim))
        with mock.patch.object(gate.novelty, "similarity", side_effect=ValueError("boom")):
            found = gate.check_between(self.reply_, [self.candidate, other])
        self.assertEqual(self.internal(found, gate.WARN).where, "the checks between questions")
        self.assertEqual(len(found), 1)
        self.assertEqual(gate.rejected(found), [])

    @override_settings(GENERATOR_NET_IN_TESTS=True)
    def test_a_crash_building_the_brief_is_an_error_on_the_brief(self):
        self.enterContext(self.assertLogs("challenges.generator", "ERROR"))  # the net logs; keep it off the test output
        with mock.patch.object(brief, "pick_examples", side_effect=RuntimeError("boom")):
            built = build_brief(self.sim, slots=default_slots(3), seed=1)
        self.assertTrue(built.error.startswith("the brief couldn't be built"))
        self.assertIsNone(built.payload)

    @override_settings(GENERATOR_NET_IN_TESTS=True)
    def test_a_crash_checking_the_request_is_a_message(self):
        self.enterContext(self.assertLogs("challenges.generator", "ERROR"))  # the net logs; keep it off the test output
        with mock.patch.object(brief, "screen", side_effect=RuntimeError("boom")):
            self.assertEqual(brief.check_inputs("a topic", default_slots(1)), ["The request couldn't be read."])

    @override_settings(GENERATOR_NET_IN_TESTS=True)
    def test_a_crash_checking_the_card_is_one_message_and_a_g13_reject(self):
        self.enterContext(self.assertLogs("challenges.generator", "ERROR"))  # the net logs; keep it off the test output
        with mock.patch.object(schema, "strict_problems", side_effect=RuntimeError("boom")):
            problems = schema.card_problems(Card(self.sim))
            result = gate.check_reply(self.sim, self.reply_, self.request, bank=self.bank)
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("the card couldn't be read (RuntimeError"))
        self.assertEqual(gate.fired(result["plan"]), {"G13"})
        self.assertEqual(result["slots"], [])

    @override_settings(GENERATOR_NET_IN_TESTS=True)
    def test_known_good_input_never_trips_the_net(self):
        with mock.patch.object(gate, "crash", wraps=gate.crash) as spy:
            for example in self.bank:
                with self.subTest(example["simulation"]["title"]):
                    sim = self.simulation(example)
                    chosen = [example_candidate(example, i, Card(sim)) for i in range(3)]
                    for i in range(3):
                        self.gate_example(example, i)
                    gate.check_between(self.reply(example), chosen)
                    gate.check_reply(sim, self.reply(example), self.slots(example), bank=self.bank)
        spy.assert_not_called()
