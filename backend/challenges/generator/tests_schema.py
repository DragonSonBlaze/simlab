"""Call 1's reply schema, built from the card, and the small checker for it (G1's engine)."""

import copy

from django.test import SimpleTestCase, TestCase

from ..models import Simulation
from . import schema
from .bank import load_bank
from .brief import Card
from .convert import example_candidate


def strict(node):
    """Every object lists all its properties as required and allows no others: what strict mode asks."""
    if "anyOf" in node:
        return all(strict(branch) for branch in node["anyOf"])
    if node.get("type") == "object":
        return (
            node["required"] == list(node["properties"])
            and node["additionalProperties"] is False
            and all(strict(sub) for sub in node["properties"].values())
        )
    if node.get("type") == "array":
        return strict(node["items"])
    return True


class BuiltFromTheCardTests(TestCase):
    fixtures = ["examples"]

    def setUp(self):
        self.card = Card(Simulation.objects.get(pk=2))
        self.candidate = schema.candidate_schema(self.card)["properties"]

    def test_the_schema_is_strict(self):
        self.assertTrue(strict(schema.reply_schema(self.card)))

    def test_the_plan_comes_first_then_the_slots(self):
        self.assertEqual(
            list(schema.reply_schema(self.card)["properties"]),
            ["facts", "learning_goals", "storyline", "title", "statement", "slots"],
        )

    def test_each_candidate_is_why_first_in_the_order_of_the_contract(self):
        self.assertEqual(
            list(self.candidate),
            ["goal", "facts_used", "scenario", "controls_used", "observes", "sim_setup", "setup_instructions",
             "measured_with", "kind", "prompt", "choice", "text", "algebra", "meta"],
        )

    def test_every_explanation_comes_before_the_decision_it_supports(self):
        choice = self.candidate["choice"]["anyOf"][0]["properties"]
        self.assertEqual(list(choice), ["options", "why_right", "answer"])
        self.assertEqual(list(choice["options"]["items"]["properties"]), ["misconception", "text", "feedback"])
        algebra = self.candidate["algebra"]["anyOf"][0]["properties"]
        self.assertEqual(list(algebra), ["symbols", "derivation", "answer"])
        text = self.candidate["text"]["anyOf"][0]["properties"]
        self.assertEqual(list(text), ["points", "references"])
        self.assertEqual(list(text["points"]["items"]["properties"]), ["fact", "point"])

    def test_the_cards_names_are_enums(self):
        controls = [c["name"] for c in self.card.controls]
        observables = [o["name"] for o in self.card.observables]
        self.assertEqual(self.candidate["controls_used"]["items"]["enum"], controls)
        self.assertEqual(self.candidate["observes"]["items"]["enum"], observables)
        self.assertEqual(self.candidate["measured_with"]["enum"], observables + [""])
        self.assertEqual(list(self.candidate["sim_setup"]["properties"]), controls)
        self.assertEqual(self.candidate["kind"]["enum"], ["predict", "experiment", "measure", "explain"])

    def test_another_sim_gets_its_own_enums(self):
        other = schema.candidate_schema(Card(Simulation.objects.get(pk=3)))["properties"]
        self.assertIn("wavelength", other["sim_setup"]["properties"])
        self.assertNotIn("loops", other["sim_setup"]["properties"])
        self.assertIn("current", other["observes"]["items"]["enum"])

    def test_a_card_with_nothing_to_observe_is_refused(self):
        bare = Simulation.objects.create(title="Bare", parameters=[{"name": "x", "label": "X", "unit": "m"}])
        schema.candidate_schema(Card(bare))  # must not raise: an empty enum, refused by card_problems
        self.assertTrue(any("nothing can be observed" in p for p in schema.card_problems(Card(bare))))

    def test_only_keywords_the_structured_output_api_accepts(self):
        allowed = {"type", "properties", "required", "additionalProperties", "items", "enum", "anyOf"}

        def keys(node):
            found = set(node)
            for sub in list(node.get("properties", {}).values()) + node.get("anyOf", []) + (
                [node["items"]] if "items" in node else []
            ):
                found |= keys(sub)
            return found

        self.assertEqual(keys(schema.reply_schema(self.card)) - allowed, set())


class CheckerTests(SimpleTestCase):
    S = schema.obj(a={"type": "integer"}, b={"type": "string", "enum": ["x", "y"]}, c=schema.nullable(schema.obj(d=schema.string())))

    def kinds(self, value):
        return [(i.path, i.kind) for i in schema.check(value, self.S)]

    def test_a_matching_value_has_no_issues(self):
        self.assertEqual(self.kinds({"a": 1, "b": "x", "c": None}), [])
        self.assertEqual(self.kinds({"a": 1, "b": "y", "c": {"d": "t"}}), [])

    def test_a_missing_field_a_wrong_type_an_extra_field_and_a_bad_enum_are_found(self):
        self.assertEqual(self.kinds({"b": "x", "c": None}), [("a", "missing")])
        self.assertEqual(self.kinds({"a": "1", "b": "x", "c": None}), [("a", "type")])
        self.assertEqual(self.kinds({"a": True, "b": "x", "c": None}), [("a", "type")])  # a bool isn't an integer
        self.assertEqual(self.kinds({"a": 1, "b": "z", "c": None}), [("b", "enum")])
        self.assertEqual(self.kinds({"a": 1, "b": "x", "c": None, "e": 1}), [("e", "extra")])

    def test_a_nullable_object_checks_its_inside_when_present(self):
        self.assertEqual(self.kinds({"a": 1, "b": "x", "c": {"d": 5}}), [("c.d", "type")])
        self.assertEqual(self.kinds({"a": 1, "b": "x", "c": 7}), [("c", "type")])

    def test_a_scalar_that_may_be_a_number_a_text_or_null(self):
        scalar = {"type": ["number", "string", "null"]}
        self.assertEqual(schema.check(3.5, scalar) + schema.check("Earth", scalar) + schema.check(None, scalar), [])
        self.assertTrue(schema.check([1], scalar))
        self.assertTrue(schema.check(True, scalar))


class TheExamplesFitTheSchemaTests(TestCase):
    fixtures = ["examples"]

    def test_every_example_question_matches_its_sims_schema(self):
        for example in load_bank():
            card = Card(Simulation.objects.get(title=example["simulation"]["title"]))
            candidate_schema = schema.candidate_schema(card)
            for i in range(3):
                with self.subTest(f"{card.title} {i + 1}"):
                    candidate = example_candidate(example, i, card)
                    self.assertEqual(schema.check(candidate, candidate_schema), [])

    def test_leaf_paths_name_every_field_once(self):
        paths = schema.leaf_paths(schema.reply_schema(Card(Simulation.objects.get(pk=2))))
        self.assertEqual(len(paths), len(set(paths)))
        self.assertIn("slots.*.candidates.*.choice.options.*.feedback", paths)
        self.assertIn("slots.*.candidates.*.sim_setup.*", paths)  # one entry, however many controls

    def test_a_sims_leaf_paths_do_not_depend_on_the_sim(self):
        a = schema.leaf_paths(schema.reply_schema(Card(Simulation.objects.get(pk=1))))
        b = schema.leaf_paths(schema.reply_schema(Card(Simulation.objects.get(pk=5))))
        self.assertEqual(a, b)

    def test_the_null_in_sim_setup_means_not_set(self):
        card = Card(Simulation.objects.get(pk=2))
        candidate = example_candidate(load_bank()[1], 0, card)
        self.assertIsNone(candidate["sim_setup"]["magnet_position"])
        broken = copy.deepcopy(candidate)
        del broken["sim_setup"]["magnet_position"]
        self.assertEqual([i.kind for i in schema.check(broken, schema.candidate_schema(card))], ["missing"])
