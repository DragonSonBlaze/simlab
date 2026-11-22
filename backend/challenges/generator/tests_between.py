"""G17 and G18: what code checks between the chosen questions of a challenge (gate.check_between)."""

from . import gate
from .bank import load_bank
from .convert import example_candidate
from .harness import GateTestCase


class BetweenQuestionsTests(GateTestCase):
    def setUp(self):
        super().setUp()
        self.bank = load_bank()

    def chosen(self, example):
        card = gate.Card(self.simulation(example))
        return [example_candidate(example, i, card) for i in range(len(example["challenge"]["questions"]))]

    def test_the_example_activities(self):
        """No question in an example activity copies another; every goal is served, except Wave Interference's
        goal 1 (recognising the lines), which none of its three questions names as its goal."""
        unserved = {}
        for example in self.bank:
            results = gate.check_between(self.reply(example), self.chosen(example))
            self.assertEqual(gate.rejected(results), [], example["simulation"]["title"])
            numbers = [int(r.reason.rsplit(" ", 1)[1]) for r in results if r.check == "G17"]
            if numbers:
                unserved[example["simulation"]["title"]] = numbers
        self.assertEqual(unserved, {"Wave Interference: Interference": [1]})

    def test_a_repeated_question_is_rejected_in_the_later_slot(self):
        example = self.bank[0]
        chosen = self.chosen(example)
        chosen[2]["prompt"] = chosen[0]["prompt"]
        results = gate.check_between(self.reply(example), chosen)
        self.assertEqual([(r.check, r.level, r.where) for r in gate.rejected(results)], [("G18", gate.REJECT, "slots.2")])

    def test_an_unserved_goal_is_a_warning_not_a_reject(self):
        example = self.bank[0]
        chosen = self.chosen(example)
        for candidate in chosen:
            candidate["goal"] = 1
        results = gate.check_between(self.reply(example), chosen)
        self.assertEqual(gate.rejected(results), [])
        self.assertEqual(sorted(r.reason for r in results if r.check == "G17"),
                         ["no question serves learning goal 2", "no question serves learning goal 3"])

    def test_malformed_input_does_not_crash(self):
        for reply, chosen in (("x", [None, {}]), ({}, "x"), (None, None), ({"learning_goals": None}, [{}])):
            with self.subTest(reply=reply, chosen=chosen):
                gate.check_between(reply, chosen)
