"""The seeded defects (DESIGN §10): each of the 15 example questions passes the gate, and each, broken in one
known way, is rejected by the check that should catch it. No API call: this measures the checker itself.

A defect applies to the questions it makes sense on (a wrong key needs a key: a written question has none).
`also` lists the other checks that legitimately fire on the same break, so a test fails if a defect starts
tripping something unrelated.
"""

from dataclasses import dataclass
from typing import Callable

from . import gate
from .bank import bank_questions, hidden_values, load_bank
from .harness import GateTestCase


@dataclass
class Defect:
    name: str
    expected: Callable  # (answer_type) -> the G-number that must reject it
    applies: Callable  # (question, card) -> bool
    apply: Callable  # (reply, candidate, question, card) -> None: break it
    also: frozenset = frozenset()  # other G-numbers that may fire on the same break
    leave_out_itself: bool = True  # False: the original stays in the bank (the near-copy defect)


def first(items, test):
    return next((item for item in items if test(item)), None)


def ranged(card):
    return first(card.controls, lambda c: c["range"] and c["takes_numbers"])


def text_control(card):
    return first(card.controls, lambda c: not c["takes_numbers"])


def no_number_observable(card):
    return first(card.observables, lambda o: not o["gives_number"])


# --- the breaks ---------------------------------------------------------------------------------------------


def wrong_key(reply, c, q, card):
    if q["answer_type"] == "choice":
        c["choice"]["answer"] = (c["choice"]["answer"] + 1) % len(c["choice"]["options"])
    else:
        c["algebra"]["answer"] = f"2\\left({c['algebra']['answer']}\\right)"


def out_of_range(reply, c, q, card):
    control = ranged(card)
    c["sim_setup"][control["name"]] = control["range"][1] * 10


def unlisted_option(reply, c, q, card):
    name = text_control(card)["name"]
    c["sim_setup"][name] = "Mercury"
    if name not in c["controls_used"]:
        c["controls_used"] = c["controls_used"] + [name]  # G4 would otherwise fire too: it sets a control it doesn't list


def missing_observable(reply, c, q, card):
    c["observes"] = c["observes"] + ["geiger_counter"]


def missing_tool_to_measure_with(reply, c, q, card):
    c["measured_with"] = "geiger_counter"


def number_from_a_readout_with_none(reply, c, q, card):
    c["kind"] = "measure"
    c["observes"] = [no_number_observable(card)["name"]]
    c["measured_with"] = ""


def hidden_value_in_the_prompt(reply, c, q, card, hidden):
    c["prompt"] += f" (Use {hidden[0]['value']} {hidden[0]['unit']}.)"


def undeclared_symbol(reply, c, q, card):
    c["algebra"]["answer"] += "+z"


def symbol_named_d(reply, c, q, card):
    c["algebra"]["symbols"].append("d")
    c["prompt"] += " Use d for the distance."


def near_copy(reply, c, q, card):
    words = c["prompt"].split(" ")
    words[len(words) // 2] = "something"
    c["prompt"] = " ".join(words)


def fact_quote_not_in_the_card(reply, c, q, card):
    fact = first(reply["facts"], lambda f: f["id"] == c["facts_used"][0])
    fact["quote"] += " however weak it is"


def misconception_on_the_keyed_option(reply, c, q, card):
    c["choice"]["options"][c["choice"]["answer"]]["misconception"] = "a still magnet still induces a current"


def derivation_misses_the_key(reply, c, q, card):
    unknown = c["algebra"]["derivation"][-1].split("=")[0].strip()
    c["algebra"]["derivation"][-1] = f"{unknown} = 2\\left({c['algebra']['answer']}\\right)"


def key_in_the_prompt(reply, c, q, card):
    if q["answer_type"] == "choice":
        c["prompt"] += " " + c["choice"]["options"][c["choice"]["answer"]]["text"]
    elif q["answer_type"] == "text":
        c["prompt"] += " " + c["text"]["references"][0]
    else:
        c["prompt"] += f" The answer is {c['algebra']['answer']}."


def always(q, card):
    return True


def kind(*types):
    return lambda q, card: q["answer_type"] in types


EXPECT = lambda number: (lambda answer_type: number)  # noqa: E731

DEFECTS = [
    Defect("a wrong key", lambda t: {"choice": "G15", "algebra": "G16"}[t], kind("choice", "algebra"), wrong_key, also=frozenset({"G10"})),
    Defect("a value out of range", EXPECT("G5"), lambda q, card: ranged(card) is not None, out_of_range, also=frozenset({"G7"})),
    Defect("a text option the control doesn't list", EXPECT("G6"), lambda q, card: text_control(card) is not None, unlisted_option, also=frozenset({"G7"})),
    Defect("an observable the sim doesn't have", EXPECT("G8"), always, missing_observable, also=frozenset({"G1"})),
    Defect("a tool to measure with that the sim doesn't have", EXPECT("G8"), always, missing_tool_to_measure_with, also=frozenset({"G1"})),
    Defect("a number asked of an observable with no numbers", EXPECT("G9"), lambda q, card: no_number_observable(card) is not None, number_from_a_readout_with_none),
    Defect("the key written in the prompt", EXPECT("G11"), always, key_in_the_prompt, also=frozenset({"G10"})),
    Defect("an undeclared symbol in an algebra key", EXPECT("G3"), kind("algebra"), undeclared_symbol, also=frozenset({"G2"})),
    Defect("a symbol named d", EXPECT("G3"), kind("algebra"), symbol_named_d),
    Defect("a near-copy of an example", EXPECT("G12"), always, near_copy, leave_out_itself=False),
    Defect("a fact quote not in the card", EXPECT("G14"), always, fact_quote_not_in_the_card),
    Defect("a misconception on the keyed option", EXPECT("G15"), kind("choice"), misconception_on_the_keyed_option),
    Defect("a derivation that doesn't reach the key", EXPECT("G16"), kind("algebra"), derivation_misses_the_key),
]
# "A hidden value in the prompt" needs the sim's hidden values, so it has its own test below.


class SeededDefectTests(GateTestCase):
    def setUp(self):
        super().setUp()
        self.bank = load_bank()

    def run_defect(self, defect, example, index, question):
        card = gate.Card(self.simulation(example))
        if not defect.applies(question, card):
            return None

        def mutate(reply, candidate):
            defect.apply(reply, candidate, question, card)

        plan, candidate = self.gate_example(example, index, mutate, leave_out_itself=defect.leave_out_itself, bank=self.bank)
        return plan + candidate

    def test_every_original_passes(self):
        passed = 0
        for example, index, question in bank_questions(self.bank):
            plan, candidate = self.gate_example(example, index, bank=self.bank)
            with self.subTest(f"{example['simulation']['title']} {index + 1}"):
                self.assertEqual(gate.rejected(plan + candidate), [])
            passed += 1
        self.assertEqual(passed, 15)

    def test_every_broken_example_is_rejected_by_the_right_check(self):
        for defect in DEFECTS:
            ran = 0
            for example, index, question in bank_questions(self.bank):
                results = self.run_defect(defect, example, index, question)
                if results is None:
                    continue
                ran += 1
                label = f"{defect.name}: {example['simulation']['title']} {index + 1}"
                with self.subTest(label):
                    found = gate.fired(results)
                    expected = defect.expected(question["answer_type"])
                    self.assertIn(expected, found)
                    self.assertEqual(found - {expected} - defect.also, set(), "something unrelated fired as well")
            with self.subTest(f"{defect.name} was tried"):
                self.assertGreater(ran, 0)

    def test_a_hidden_value_in_the_prompt_is_rejected_on_the_sims_that_have_one(self):
        ran = 0
        for example, index, question in bank_questions(self.bank):
            hidden = hidden_values(example)
            if not hidden:
                continue
            ran += 1
            card = gate.Card(self.simulation(example))

            def mutate(reply, candidate):
                hidden_value_in_the_prompt(reply, candidate, question, card, hidden)

            with self.subTest(f"{example['simulation']['title']} {index + 1}"):
                plan, candidate = self.gate_example(example, index, mutate, bank=self.bank)
                self.assertEqual(gate.fired(plan + candidate), {"G11"})
        self.assertEqual(ran, 6)  # Pendulum's and Photoelectric's three questions each

    def test_the_questions_each_defect_was_tried_on(self):
        """The matrix, so a defect that quietly stops applying is noticed."""
        counts = {}
        for defect in DEFECTS:
            counts[defect.name] = sum(
                defect.applies(question, gate.Card(self.simulation(example)))
                for example, index, question in bank_questions(self.bank)
            )
        self.assertEqual(
            counts,
            {
                "a wrong key": 10,
                "a value out of range": 12,
                "a text option the control doesn't list": 15,
                "an observable the sim doesn't have": 15,
                "a tool to measure with that the sim doesn't have": 15,
                "a number asked of an observable with no numbers": 15,
                "the key written in the prompt": 15,
                "an undeclared symbol in an algebra key": 5,
                "a symbol named d": 5,
                "a near-copy of an example": 15,
                "a fact quote not in the card": 15,
                "a misconception on the keyed option": 5,
                "a derivation that doesn't reach the key": 5,
            },
        )
