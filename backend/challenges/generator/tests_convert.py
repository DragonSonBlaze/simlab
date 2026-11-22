"""The two converters: an example into the reply's shape, and a reply candidate into the author API's payload."""

import copy

from django.test import SimpleTestCase, TestCase

from ..author_serializers import ChallengeWriteSerializer
from ..models import Simulation
from .bank import load_bank
from .brief import Card
from .harness import hostile_values
from .convert import challenge_payload, example_as_reply, example_candidate, question_payload, without_unset

# What the author API takes: an example's question without its meta and why.
API_FIELDS = [
    "kind", "answer_type", "prompt", "setup_instructions", "sim_setup", "measured_with", "answer", "choices",
    "choice_feedback", "rubric", "symbols",
]


def api_question(question):
    return {field: question[field] for field in API_FIELDS}


class ExampleIntoTheReplysShapeTests(SimpleTestCase):
    def setUp(self):
        self.bank = {e["simulation"]["title"]: e for e in load_bank()}
        self.faraday = self.bank["Faraday's Electromagnetic Lab: Pickup Coil"]

    def test_a_choice_question_has_an_empty_misconception_on_the_right_option_only(self):
        for example in self.bank.values():
            block = example_candidate(example, 0)["choice"]
            with self.subTest(example["simulation"]["title"]):
                empty = [i for i, o in enumerate(block["options"]) if o["misconception"] == ""]
                self.assertEqual(empty, [block["answer"]])

    def test_the_wrong_options_get_the_misconceptions_in_order(self):
        block = example_candidate(self.faraday, 0)["choice"]
        wrong = [o["misconception"] for i, o in enumerate(block["options"]) if i != block["answer"]]
        self.assertEqual(wrong, self.faraday["challenge"]["questions"][0]["meta"]["misconceptions"])
        self.assertEqual([o["text"] for o in block["options"]], self.faraday["challenge"]["questions"][0]["choices"])
        self.assertTrue(block["why_right"].startswith("f1:"))

    def test_a_written_question_pairs_each_rubric_line_with_its_fact(self):
        block = example_candidate(self.faraday, 1)["text"]
        self.assertEqual([row["fact"] for row in block["points"]], ["seen", "f1", "f2"])
        self.assertEqual(len(block["references"]), 2)

    def test_an_algebra_question_carries_its_symbols_derivation_and_key(self):
        block = example_candidate(self.faraday, 2)["algebra"]
        self.assertEqual(block["symbols"], ["N", "\\Phi", "t"])
        self.assertEqual(block["answer"], "\\frac{N\\Phi}{t}")
        self.assertEqual(len(block["derivation"]), 3)

    def test_only_the_slots_answer_block_is_filled(self):
        for i, kind in enumerate(("choice", "text", "algebra")):
            candidate = example_candidate(self.faraday, i)
            self.assertEqual([k for k in ("choice", "text", "algebra") if candidate[k] is not None], [kind])

    def test_the_why_goes_first_into_the_candidate(self):
        candidate = example_candidate(self.faraday, 0)
        self.assertEqual((candidate["goal"], candidate["facts_used"]), (1, ["f1"]))
        self.assertEqual(candidate["meta"], {"topic": "a still magnet induces nothing", "concepts": [
            "induction needs a changing magnetic flux", "a steady field gives no emf"]})

    def test_the_whole_activity_is_a_reply_with_one_slot_per_question(self):
        reply = example_as_reply(self.faraday, with_patterns=True)
        self.assertEqual([s["slot"] for s in reply["slots"]], [1, 2, 3])
        self.assertEqual([s["pattern"] for s in reply["slots"]], ["predict", "observe_explain", "derive"])
        self.assertEqual(reply["title"], self.faraday["challenge"]["title"])
        self.assertEqual(len(example_as_reply(self.faraday, candidates_per_slot=2)["slots"][0]["candidates"]), 2)

    def test_a_broken_example_is_noticed(self):
        broken = copy.deepcopy(self.faraday)
        broken["challenge"]["questions"][1]["why"]["point_facts"].pop()
        with self.assertRaises(ValueError):
            example_candidate(broken, 1)


class RoundTripTests(TestCase):
    """example -> reply candidate -> author API question gives back the example's own question."""

    fixtures = ["examples"]

    def test_all_fifteen_questions_come_back_unchanged(self):
        for example in load_bank():
            card = Card(Simulation.objects.get(title=example["simulation"]["title"]))
            for i, question in enumerate(example["challenge"]["questions"]):
                with self.subTest(f"{card.title} {i + 1}"):
                    candidate = example_candidate(example, i, card)
                    self.assertEqual(question_payload(candidate, question["answer_type"]), api_question(question))

    def test_every_converted_question_is_accepted_by_level_as_serializer(self):
        for example in load_bank():
            sim = Simulation.objects.get(title=example["simulation"]["title"])
            card = Card(sim)
            chosen = [
                (example_candidate(example, i, card), q["answer_type"])
                for i, q in enumerate(example["challenge"]["questions"])
            ]
            plan = example_as_reply(example)
            with self.subTest(card.title):
                serializer = ChallengeWriteSerializer(data=challenge_payload(sim.pk, plan, chosen))
                self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_every_bank_file_loads_and_converts(self):
        bank = load_bank()
        self.assertEqual(len(bank), 5)
        for example in bank:
            title = example["simulation"]["title"]
            with self.subTest(title):
                card = Card(Simulation.objects.get(title=title))
                reply = example_as_reply(example, card, candidates_per_slot=2)
                self.assertEqual(len(reply["slots"]), len(example["challenge"]["questions"]))


class ReplyIntoTheAuthorsPayloadTests(SimpleTestCase):
    def setUp(self):
        self.example = next(e for e in load_bank() if e["simulation"]["title"].startswith("Photoelectric"))

    def test_options_become_choices_and_feedback_and_the_key_stays(self):
        out = question_payload(example_candidate(self.example, 0), "choice")
        question = self.example["challenge"]["questions"][0]
        self.assertEqual((out["choices"], out["choice_feedback"], out["answer"]), (question["choices"], question["choice_feedback"], 2))
        self.assertEqual((out["rubric"], out["symbols"]), ("", []))

    def test_rubric_points_become_the_rubric_one_per_line_and_references_the_answer(self):
        out = question_payload(example_candidate(self.example, 1), "text")
        question = self.example["challenge"]["questions"][1]
        self.assertEqual(out["rubric"], question["rubric"])
        self.assertEqual(out["answer"], question["answer"])
        self.assertEqual((out["choices"], out["choice_feedback"]), ([], []))

    def test_a_point_with_a_newline_in_it_stays_one_rubric_line(self):
        candidate = example_candidate(self.example, 1)
        candidate["text"]["points"][0]["point"] = "Says what was seen:\n  the current  stops\r\nat the cutoff"
        rubric = question_payload(candidate, "text")["rubric"]
        lines = rubric.split("\n")
        self.assertEqual(len(lines), len(candidate["text"]["points"]))
        self.assertEqual(lines[0], "Says what was seen: the current stops at the cutoff")

    def test_symbols_and_key_carry_over_for_algebra(self):
        out = question_payload(example_candidate(self.example, 2), "algebra")
        self.assertEqual((out["answer"], out["symbols"]), ("\\frac{hf-\\phi}{e}", ["h", "f", "\\phi", "e"]))

    def test_the_misconceptions_facts_and_why_stay_out(self):
        out = question_payload(example_candidate(self.example, 0), "choice")
        self.assertEqual(set(out), set(API_FIELDS))

    def test_a_control_the_model_left_null_is_not_in_the_set_up(self):
        candidate = example_candidate(self.example, 0)
        candidate["sim_setup"]["extra"] = None
        self.assertNotIn("extra", question_payload(candidate, "choice")["sim_setup"])
        self.assertIn("extra", candidate["sim_setup"])  # the original isn't changed
        self.assertNotIn("extra", without_unset(candidate)["sim_setup"])

    def test_the_challenge_payload_has_the_plans_title_statement_and_goals(self):
        plan = example_as_reply(self.example)
        chosen = [(example_candidate(self.example, i), q["answer_type"]) for i, q in enumerate(self.example["challenge"]["questions"])]
        payload = challenge_payload(3, plan, chosen)
        self.assertEqual((payload["simulation"], payload["title"]), (3, self.example["challenge"]["title"]))
        self.assertEqual(payload["learning_goals"], self.example["challenge"]["learning_goals"])
        self.assertEqual([q["answer_type"] for q in payload["questions"]], ["choice", "text", "algebra"])


QUESTION_KEYS = set(API_FIELDS)


class ConvertersAreTotalTests(TestCase):
    """question_payload and challenge_payload accept anything: a rejected candidate may still be kept (D5)."""

    fixtures = ["examples"]

    def setUp(self):
        self.example = next(e for e in load_bank() if e["simulation"]["title"].startswith("Faraday"))
        self.card = Card(Simulation.objects.get(title=self.example["simulation"]["title"]))
        self.good = example_candidate(self.example, 0, self.card)

    def candidates(self):
        """None, strings, empty objects, a good candidate with each top-level field set to each hostile value, and
        with each of choice, text and algebra set to None, [], "x" and {}."""
        yield None
        yield "x"
        yield {}
        for field in self.good:
            for value in hostile_values():
                found = copy.deepcopy(self.good)
                found[field] = value
                yield found
        for block in ("choice", "text", "algebra"):
            for value in (None, [], "x", {}):
                found = copy.deepcopy(self.good)
                found[block] = value
                yield found

    def assertQuestion(self, question):
        self.assertIsInstance(question, dict)
        self.assertEqual(set(question), QUESTION_KEYS)
        for field in ("choices", "choice_feedback", "symbols"):
            self.assertIsInstance(question[field], list, field)
        self.assertIsInstance(question["rubric"], str)
        self.assertIsInstance(question["sim_setup"], dict)

    def test_a_question_is_made_of_any_candidate(self):
        for candidate in self.candidates():
            for answer_type in ("choice", "text", "algebra", "numeric", None):
                self.assertQuestion(question_payload(candidate, answer_type))

    def test_the_input_is_not_changed(self):
        candidate = copy.deepcopy(self.good)
        question_payload(candidate, "choice")
        self.assertEqual(candidate, self.good)

    def test_a_bad_choice_answer_is_none_not_a_bool_or_a_text(self):
        for answer in (True, "1", 1.0, None, [1]):
            candidate = copy.deepcopy(self.good)
            candidate["choice"]["answer"] = answer
            self.assertIsNone(question_payload(candidate, "choice")["answer"], answer)
        self.assertEqual(question_payload(self.good, "choice")["answer"], 2)

    def test_an_unknown_answer_type_has_no_answer(self):
        question = question_payload(self.good, "numeric")
        self.assertEqual((question["answer"], question["choices"], question["rubric"], question["symbols"]), (None, [], "", []))

    def test_a_challenge_is_made_of_any_plan_and_any_choice_of_questions(self):
        plans = [None, "x", 5, [], {}] + [{"title": v, "statement": v, "learning_goals": v} for v in hostile_values()]
        plans.append({"title": "T", "statement": "S", "learning_goals": [1, "g", None]})
        for plan in plans:
            for chosen in ([(self.good, "choice")], None, [None], ["x"], [(1,)], 5, [(self.good, "choice", 3)], [[self.good, "text"]]):
                payload = challenge_payload(1, plan, chosen)
                self.assertIsInstance(payload["questions"], list)
                self.assertTrue(all(isinstance(g, str) for g in payload["learning_goals"]))
                self.assertIsInstance(payload["title"], str)
                for question in payload["questions"]:
                    self.assertQuestion(question)
        self.assertEqual(len(challenge_payload(1, {}, [(self.good, "choice"), None])["questions"]), 2)

    def test_without_unset_of_a_non_object_is_empty(self):
        for value in (None, "x", 5, [], [1]):
            self.assertEqual(without_unset(value), {})
