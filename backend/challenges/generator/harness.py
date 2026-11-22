"""Shared set-up for the generator's tests: the five sim cards from the fixture, and the example bank run
through the gate. Not a test module (its name doesn't start with "test")."""

import copy
from unittest import mock

from django.test import TestCase, override_settings

from ..models import Simulation
from . import gate
from .bank import load_bank
from .convert import example_as_reply, example_candidate
from .exampleruns import gate_example
from .fakes import FakeLLM

STORYLINE = "The questions build on each other, from a prediction to the law behind it."


class GateTestCase(TestCase):
    fixtures = ["examples"]  # the five PhET sim cards, ids 1 to 5, and one challenge on the pendulum

    # b1 makes no LLM call and no moderation request: any attempt to reach either fails the test. The evaluator's
    # tests (tests_evaluator.EvaluatorTestCase) narrow this list: they reach a fake client, never OpenAI.
    blocked = (
        "challenges.llm.complete_json",
        "challenges.llm.moderate",
        "challenges.guardrails.output.moderation_flags",
        "openai.OpenAI",
    )

    def setUp(self):
        for target in self.blocked:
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


# --- Shared by the crash tests (tests_malformed, tests_never_crash, tests_convert) -------------------------------

DELETE = object()  # the operation "remove the key or list item", as a value in the lists below


def hostile_values():
    """The values every field is broken with, in this order (a fresh list each time, because a test may keep one)."""
    return [
        None, "", "x", "‮\u0000", 0, -1, 1.5, 10**30, float("nan"), True, [], {}, [None], [[]], [{}], {"a": 1},
    ]


def card_fields(**overrides):
    """The fields of a small, usable card; `overrides` replace some. A value of DELETE removes the field."""
    fields = {
        "title": "Cart",
        "description": "A cart on a track.",
        "physics_model": "Newton's second law: F = m a",
        "parameters": [{"name": "x", "label": "X", "unit": "m", "min": 0, "max": 1, "control": "slider"}],
        "readouts": [{"name": "r", "label": "R", "unit": "m", "note": "n"}],
        "tools": [{"name": "t", "label": "T", "reads": "length in cm"}],
    }
    fields.update(overrides)
    return {key: value for key, value in fields.items() if value is not DELETE}


def card_sim(**overrides):
    """An unsaved Simulation with those fields (not saved: a bad card in the database would be read by level
    (a)'s guard for every other sim, and some values, like NaN, can't be stored as JSON anyway)."""
    return Simulation(**card_fields(**overrides))


def request_variants():
    """Slots that can't be used as a request."""
    good = {"slot": 1, "pattern": "p", "answer_type": "choice"}
    return [
        [], None, "x", 5, {}, [None], [{}], [{"slot": 1}],
        [{"slot": 1, "pattern": "p", "answer_type": "numeric"}],
        [{"slot": "1", "pattern": "p", "answer_type": "choice"}],
        [{"slot": 2, "pattern": "p", "answer_type": "choice"}],
        [{"slot": True, "answer_type": "choice"}],
        [{**good, "slot": n} for n in range(1, 7)],
        [{"slot": 1, "pattern": ["x"], "answer_type": "choice"}],
    ]


def unusable_card_variants():
    """(label, unsaved Simulation) for cards that can't be used for generation: a G13 reject, never a crash."""
    base, found = card_fields(), []
    groups = ("parameters", "readouts", "tools")
    for group in groups:
        for value in ("abc", 5, {"a": 1}, [5], ["x"], [[]], [None]):
            found.append((f"{group} = {value!r}", card_sim(**{group: value})))
        for name in (5, ["a"], {}, True, "has space", "é", "5x", "a" * 65):
            found.append((f"{group} item name {name!r}", card_sim(**{group: [{**base[group][0], "name": name}]})))
    found.append(("duplicate control", card_sim(parameters=base["parameters"] * 2)))
    found.append(("duplicate readout", card_sim(readouts=base["readouts"] * 2)))
    found.append(("a tool named like a readout", card_sim(tools=[{**base["tools"][0], "name": "r"}])))
    for group, fields in (("parameters", ("label", "unit", "control")), ("readouts", ("label", "unit", "note")), ("tools", ("label", "reads"))):
        for field in fields:
            for value in (5, 1.5, [], {}, True, 0):
                found.append((f"{group}.{field} = {value!r}", card_sim(**{group: [{**base[group][0], field: value}]})))
    for field in ("description", "physics_model"):
        for value in (5, [], {}, True, 0):
            found.append((f"{field} = {value!r}", card_sim(**{field: value})))
    return found


def clean_card_variants():
    """(label, unsaved Simulation) for cards with odd but harmless values: no G13, everything still works."""
    base, found = card_fields(), []
    for field in ("min", "max", "default"):
        for value in ("0", [], float("nan"), None, True):
            found.append((f"{field} = {value!r}", card_sim(parameters=[{**base["parameters"][0], field: value}])))
    for group, fields in (("parameters", ("label", "unit", "control")), ("readouts", ("label", "unit", "note")), ("tools", ("label", "reads"))):
        for field in fields:
            found.append((f"{group}.{field} = None", card_sim(**{group: [{**base[group][0], field: None}]})))
    for name in (None, ""):
        found.append((f"an item named {name!r}", card_sim(parameters=base["parameters"] + [{"name": name, "label": "?"}])))
    found.append(("readouts = None", card_sim(readouts=None)))
    found.append(("tools = None", card_sim(tools=None)))
    found.append(("description and physics_model None", card_sim(description=None, physics_model=None)))
    return found


def fit_to_card_sim(reply):
    """The reply with its candidates rewritten to the names of card_fields()'s sim (x, r, t), so the checks go on
    past G1 and reach level (a)'s code. Choice, text and algebra questions keep their own blocks."""
    reply = copy.deepcopy(reply)
    for slot in reply["slots"]:
        for candidate in slot["candidates"]:
            candidate.update(sim_setup={"x": 0.5}, controls_used=["x"], observes=["r"], measured_with="t")
    return reply


# --- The evaluator's tests: real complete_json, a fake client, nothing else ------------------------------------------


@override_settings(LLM_CALLS_IN_TESTS=True)
class EvaluatorTestCase(GateTestCase):
    """Reaches llm.complete_json for real, through a fake client (FakeLLM): no test reaches OpenAI. Moderation stays
    blocked (the evaluator makes no moderation request), and so do level (a)'s grade(), grade_algebra_detailed and
    explain, which can make an LLM call on a wrong answer: the evaluator must never call them."""

    blocked = (
        "challenges.llm.moderate",
        "challenges.guardrails.output.moderation_flags",
        "challenges.grading.grade",
        "challenges.grading.algebra.grade_algebra_detailed",
        "challenges.grading.algebra.explain.explain",
    )

    def setUp(self):
        super().setUp()
        patcher = mock.patch("openai.OpenAI")
        self.client_class = patcher.start()
        self.addCleanup(patcher.stop)
        self.create = self.client_class.return_value.with_options.return_value.responses.create
        self.fake = FakeLLM()
        self.create.side_effect = self.fake

    def prepare(self, example, *, per_slot=2, seed=7):
        """(simulation, reply, slots, gated) for an example activity; the fake model answers from that example."""
        self.fake.example = example
        simulation = self.simulation(example)
        reply, slots, gated = gate_example(simulation, example, per_slot=per_slot)
        return simulation, reply, slots, gated
