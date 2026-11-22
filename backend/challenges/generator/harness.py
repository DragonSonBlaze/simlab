"""Shared set-up for the generator's tests: the five sim cards from the fixture, and the example bank run
through the gate. Not a test module (its name doesn't start with "test")."""

from unittest import mock

from django.test import TestCase

from ..models import Simulation
from . import gate
from .bank import load_bank
from .convert import example_as_reply, example_candidate

STORYLINE = "The questions build on each other, from a prediction to the law behind it."


class GateTestCase(TestCase):
    fixtures = ["examples"]  # the five PhET sim cards, ids 1 to 5, and one challenge on the pendulum

    def setUp(self):
        # b1 makes no LLM call and no moderation request: any attempt to reach either fails the test.
        for target in (
            "challenges.llm.complete_json",
            "challenges.llm.moderate",
            "challenges.guardrails.output.moderation_flags",
            "openai.OpenAI",
        ):
            patcher = mock.patch(target, side_effect=AssertionError(f"{target} was called: b1 must not reach an LLM"))
            patcher.start()
            self.addCleanup(patcher.stop)

    def simulation(self, example):
        return Simulation.objects.get(title=example["simulation"]["title"])

    def slots(self, example):
        return [self.slot(example, i) for i in range(len(example["challenge"]["questions"]))]

    def slot(self, example, index):
        q = example["challenge"]["questions"][index]
        return {"slot": index + 1, "pattern": q["meta"]["pattern"], "answer_type": q["answer_type"]}

    def reply(self, example):
        """The example as a whole reply: its plan and two copies of each question (the schema asks for two)."""
        reply = example_as_reply(example, gate.Card(self.simulation(example)), candidates_per_slot=2)
        reply["storyline"] = STORYLINE
        return reply

    def gate_example(self, example, index, mutate=None, *, leave_out_itself=True, bank=None, existing=()):
        """Run the gate on one example question; `mutate(reply, candidate)` breaks it first.

        Returns (plan results, candidate results). The question is left out of the novelty references (it
        would be a copy of itself), unless the test is about novelty."""
        bank = load_bank() if bank is None else bank
        simulation = self.simulation(example)
        reply = self.reply(example)
        candidate = example_candidate(example, index, gate.Card(simulation))
        if mutate:
            mutate(reply, candidate)
        skip = (example["simulation"]["title"], index) if leave_out_itself else None
        context = gate.make_context(simulation, self.slot(example, index), reply, bank=bank, skip=skip, existing=existing)
        plan_results = gate.check_plan(reply, self.slots(example), context)
        return plan_results, gate.check_candidate(candidate, context)
