"""An example activity, run through the gate the way a generated reply would be: the evaluator's tests and
`manage.py evaluate_examples` start from here. No LLM.

check_reply compares every question with the bank, and the bank holds the example itself, so a reply made from an
example would be rejected as a near-copy of itself (G12). Here each slot is gated with its own example question
left out of the novelty references, as harness.gate_example does.
"""

from . import gate, schema
from .bank import load_bank
from .brief import Card
from .convert import example_as_reply

STORYLINE = "The questions build on each other, from a prediction to the law behind it."


def example_slots(example):
    return [
        {"slot": i + 1, "pattern": q["meta"]["pattern"], "answer_type": q["answer_type"]}
        for i, q in enumerate(example["challenge"]["questions"])
    ]


def gate_example(simulation, example, *, per_slot=2, bank=None):
    """(reply, slots, gated) for an example activity: its questions as a reply with `per_slot` copies of each, and
    the gate's results in check_reply's shape ({"plan": [...], "slots": [[results per candidate] per slot]})."""
    card = Card(simulation)
    slots = example_slots(example)
    reply = example_as_reply(example, card, candidates_per_slot=per_slot)
    reply["storyline"] = STORYLINE
    return reply, slots, gate_reply(simulation, example, reply, slots, bank=bank)


def gate_reply(simulation, example, reply, slots, *, bank=None):
    """The gate's results for a reply made from an example (possibly changed since): see gate_example."""
    bank = load_bank() if bank is None else bank
    title = example["simulation"]["title"]
    terms = {}
    plan_context = gate.make_context(simulation, slots[0], reply, bank=bank, term_cache=terms)
    plan = gate.check_plan(reply, slots, plan_context)
    if any(len(entry["candidates"]) != schema.CANDIDATES_PER_SLOT for entry in reply["slots"]):
        # an example run with fewer candidates than the generator asks for (the command sends one per question)
        plan = [r for r in plan if not (r.check == "G1" and r.reason.startswith("each slot needs"))]
    gated = {"plan": plan, "slots": []}
    for index, (slot, entry) in enumerate(zip(slots, reply["slots"])):
        context = gate.make_context(simulation, slot, reply, bank=bank, skip=(title, index), term_cache=terms)
        gated["slots"].append([gate.check_candidate(candidate, context) for candidate in entry["candidates"]])
    return gated
