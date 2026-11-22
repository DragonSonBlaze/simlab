"""The permanent crash test (DESIGN §3 step 3, "Never a crash"): every field of a reply is broken in 16 ways plus
deletion, and every card and request that can't be used is tried. Nothing may raise (the net is off while tests
run, so a raw exception here is a real bug), every result has the right shape, and the code INTERNAL (the net's)
never appears.

Faraday's reply by default; FUZZ_FULL=1 repeats it for all five sims."""

import copy
import os
from unittest import skipUnless

from ..models import Simulation
from . import gate, schema
from .bank import load_bank
from .brief import Card, build_brief, default_slots
from .convert import challenge_payload, question_payload
from .harness import (
    DELETE,
    GateTestCase,
    card_sim,
    clean_card_variants,
    fit_to_card_sim,
    hostile_values,
    request_variants,
    unusable_card_variants,
)

FARADAY = "Faraday's Electromagnetic Lab: Pickup Coil"
QUESTION_KEYS = {
    "kind", "answer_type", "prompt", "setup_instructions", "sim_setup", "measured_with", "answer", "choices",
    "choice_feedback", "rubric", "symbols",
}
LEGAL_CHECKS = set(gate.CHECKS)


def walk(node, path=()):
    """Every path (a tuple of dict keys and list indexes) below `node`, depth first."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield path + (key,)
            yield from walk(value, path + (key,))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield path + (index,)
            yield from walk(value, path + (index,))


def fuzz_paths(reply):
    """The paths to break. Below slots[i].candidates[1] they are skipped (the twin mirrors candidate 0), but
    that candidate itself is kept."""
    return [
        path for path in walk(reply)
        if not (len(path) > 4 and path[0] == "slots" and path[2] == "candidates" and path[3] == 1)
    ]


def candidate_path(path):
    """(slot index, candidate index) when the path is inside a candidate (not the candidate itself)."""
    if len(path) > 4 and path[0] == "slots" and path[2] == "candidates":
        return path[1], path[3]
    return None


def broken(reply, path, value):
    """A copy of the reply with the value at `path` replaced (DELETE: removed)."""
    found = copy.deepcopy(reply)
    parent = found
    for step in path[:-1]:
        parent = parent[step]
    if value is DELETE:
        del parent[path[-1]]
    else:
        parent[path[-1]] = copy.deepcopy(value)
    return found


class Shapes:
    """The assertions on what the entry points return."""

    def assertResults(self, results):
        self.assertIsInstance(results, list)
        for result in results:
            self.assertIsInstance(result, gate.Result)
            self.assertIn(result.check, LEGAL_CHECKS, f"{result}: INTERNAL (the net) or an unknown check")
            self.assertIn(result.level, (gate.REJECT, gate.WARN))
            self.assertIsInstance(result.reason, str)

    def assertReply(self, result):
        self.assertEqual(set(result), {"plan", "slots"})
        self.assertResults(result["plan"])
        self.assertIsInstance(result["slots"], list)
        for slot in result["slots"]:
            self.assertIsInstance(slot, list)
            for candidate in slot:
                self.assertResults(candidate)

    def assertQuestion(self, question):
        self.assertEqual(set(question), QUESTION_KEYS)
        for field in ("choices", "choice_feedback", "symbols"):
            self.assertIsInstance(question[field], list)
        self.assertIsInstance(question["rubric"], str)
        self.assertIsInstance(question["sim_setup"], dict)


class ReplyFuzzTests(GateTestCase, Shapes):
    titles = (FARADAY,)

    def setUp(self):
        super().setUp()
        self.bank = load_bank()

    def run_fuzz(self, example):
        sim = self.simulation(example)
        reply = self.reply(example)
        slots = self.slots(example)
        card = gate.Card(sim)
        contexts = [gate.make_context(sim, slot, reply, bank=self.bank) for slot in slots]
        goods = [reply["slots"][i]["candidates"][0] for i in range(len(slots))]
        paths = fuzz_paths(reply)
        calls = 0

        control = gate.check_reply(sim, reply, slots, bank=self.bank)  # 5: the unmutated reply
        self.assertReply(control)
        self.assertEqual(gate.rejected(control["plan"]), [])
        self.assertEqual({r.check for slot in control["slots"] for c in slot for r in gate.rejected(c)} - {"G12"}, set())

        for path in paths:
            where = candidate_path(path)
            for value in hostile_values() + [DELETE]:
                with self.subTest(path=".".join(map(str, path)), value=repr(value)[:40]):
                    mutated = broken(reply, path, value)
                    calls += 1
                    if where is None:
                        result = gate.check_reply(sim, mutated, slots, bank=self.bank)
                        self.assertReply(result)
                        if any(issue.kind in gate.BLOCKING for issue in gate.plan_issues(mutated, contexts[0])):
                            self.assertEqual(result["slots"], [])
                            self.assertIn("G1", gate.fired(result["plan"]))
                        continue
                    i, j = where
                    candidate = mutated["slots"][i]["candidates"][j]
                    self.assertResults(gate.check_candidate(candidate, contexts[i]))
                    self.assertResults(gate.check_between(reply, [candidate, goods[(i + 1) % len(goods)], goods[(i + 2) % len(goods)]]))
                    atype = slots[i]["answer_type"]
                    self.assertQuestion(question_payload(candidate, atype))
                    payload = challenge_payload(sim.pk, reply, [(candidate, atype)])
                    self.assertEqual(len(payload["questions"]), 1)
                    self.assertQuestion(payload["questions"][0])
        return calls

    def test_nothing_in_a_reply_makes_the_gate_raise(self):
        for title in self.titles:
            example = next(e for e in self.bank if e["simulation"]["title"] == title)
            with self.subTest(title):
                self.assertGreater(self.run_fuzz(example), 1000)


@skipUnless(os.environ.get("FUZZ_FULL"), "set FUZZ_FULL=1 to break the replies of all five sims")
class FullReplyFuzzTests(ReplyFuzzTests):
    titles = tuple(e["simulation"]["title"] for e in load_bank())


class CardVariantTests(GateTestCase, Shapes):
    def setUp(self):
        super().setUp()
        self.bank = load_bank()
        faraday = next(e for e in self.bank if e["simulation"]["title"] == FARADAY)
        self.reply_ = self.reply(faraday)
        self.request = self.slots(faraday)

    def everything(self, sim, reply):
        result = gate.check_reply(sim, reply, self.request, bank=self.bank)
        self.assertReply(result)
        self.assertTrue(all(isinstance(p, str) for p in schema.card_problems(Card(sim))))
        self.assertIsInstance(Card(sim).text(), str)
        built = build_brief(sim, slots=default_slots(3), seed=1)
        self.assertTrue(built.error != "" or built.payload is not None)
        context = gate.make_context(sim, self.request[0], reply, bank=self.bank)  # never raises, whatever the card
        self.assertResults(gate.check_plan(reply, self.request, context))
        for slot in reply["slots"]:
            for candidate in slot["candidates"]:
                self.assertResults(gate.check_candidate(candidate, context))
        return result

    def test_a_card_that_cant_be_used_is_a_g13_reject(self):
        for label, sim in unusable_card_variants():
            with self.subTest(label):
                result = self.everything(sim, self.reply_)
                self.assertEqual(result["slots"], [])
                self.assertIn("G13", gate.fired(result["plan"]))

    def test_a_card_with_odd_but_harmless_values_is_checked_to_the_end(self):
        reply = fit_to_card_sim(self.reply_)
        for label, sim in clean_card_variants():
            with self.subTest(label):
                result = self.everything(sim, reply)
                self.assertNotIn("G13", gate.fired(result["plan"]))
                self.assertEqual(len(result["slots"]), 3)

    def test_a_card_with_nothing_on_it(self):
        for sim in (Simulation(title="Empty"), card_sim(parameters=None, readouts=None, tools=None, description=None, physics_model=None)):
            result = self.everything(sim, self.reply_)
            self.assertEqual(result["slots"], [])
            self.assertIn("G13", gate.fired(result["plan"]))


class RequestVariantTests(GateTestCase, Shapes):
    def test_a_request_that_cant_be_used_is_a_g13_reject(self):
        bank = load_bank()
        faraday = next(e for e in bank if e["simulation"]["title"] == FARADAY)
        sim, reply = self.simulation(faraday), self.reply(faraday)
        for value in request_variants():
            with self.subTest(value=value):
                result = gate.check_reply(sim, reply, value, bank=bank)
                self.assertReply(result)
                self.assertEqual(result["slots"], [])
                self.assertEqual(gate.fired(result["plan"]), {"G13"})
                built = build_brief(sim, slots=value, seed=1)
                self.assertTrue(built.error)
                self.assertIsNone(built.payload)
