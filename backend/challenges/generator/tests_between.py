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
        """No question in an example activity copies another, and every goal is served by one of its questions."""
        self.assertEqual(len(self.bank), 5)
        for example in self.bank:
            title = example["simulation"]["title"]
            with self.subTest(title):
                results = gate.check_between(self.reply(example), self.chosen(example))
                self.assertEqual(gate.rejected(results), [])
                self.assertEqual([str(r) for r in results if r.check == "G17"], [])

    def test_every_goal_of_every_example_is_named_by_a_question(self):
        for example in self.bank:
            goals = len(example["challenge"]["learning_goals"])
            named = {q["why"]["goal"] for q in example["challenge"]["questions"]}
            self.assertEqual(named, set(range(1, goals + 1)), example["simulation"]["title"])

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
