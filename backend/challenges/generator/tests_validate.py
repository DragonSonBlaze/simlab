"""Every field call 1 returns has a validator, or a named reason it needs none (GENERATE_CALL §4.4).

The pattern of level (a)'s tests_guard_coverage.py: walk the schema built from a card and fail when a field
is in it but not in the table, and when a text field the model writes has no output-guard policy.
"""

import copy
import re

from django.test import SimpleTestCase, TestCase

from ..models import Simulation
from . import gate, policies, schema, validate
from .bank import load_bank
from .brief import Card
from .convert import example_as_reply, example_candidate

# Text fields call 1 writes that need no output-guard policy, and why. Every other string field must have one.
EXEMPT = {
    "facts.*.id": "a format check: f and a number, unique (G1)",
    "facts.*.quote": "must be found on the card word for word, or the fact is rejected (G14)",
    "slots.*.candidates.*.facts_used.*": "must be the id of a fact of the plan (G15)",
    "slots.*.candidates.*.text.points.*.fact": "must be the id of a fact of the plan, or 'seen' (G15)",
}


def covered(schema_dict):
    """The leaf paths of the schema that the table doesn't mention."""
    return set(schema.leaf_paths(schema_dict)) - set(validate.FIELDS)


def string_leaves(node, prefix=""):
    """Dotted paths of the free-text string fields (enums and sim_setup values are checked against the card)."""
    if "anyOf" in node:
        return [p for branch in node["anyOf"] if branch.get("type") != "null" for p in string_leaves(branch, prefix)]
    kind = node.get("type")
    if kind == "object":
        if prefix.rstrip(".").endswith("sim_setup"):
            return []
        return [p for key, sub in node["properties"].items() for p in string_leaves(sub, f"{prefix}{key}.")]
    if kind == "array":
        return string_leaves(node["items"], f"{prefix}*.")
    if kind == "string" and "enum" not in node:
        return [prefix.rstrip(".")]
    return []


class EveryFieldHasAValidatorTests(TestCase):
    fixtures = ["examples"]

    def schemas(self):
        for sim in Simulation.objects.order_by("pk"):
            yield sim.title, schema.reply_schema(Card(sim))

    def test_every_field_of_the_schema_is_in_the_table_for_every_sim(self):
        for title, built in self.schemas():
            with self.subTest(title):
                self.assertEqual(covered(built), set(), "fields of the schema with no validator and no reason")

    def test_the_table_has_no_field_the_schema_doesnt(self):
        paths = set(schema.leaf_paths(schema.reply_schema(Card(Simulation.objects.get(pk=2)))))
        self.assertEqual(set(validate.FIELDS) - paths, set(), "table entries for fields that don't exist")

    def test_adding_a_field_to_the_schema_without_a_validator_fails_the_test(self):
        built = schema.reply_schema(Card(Simulation.objects.get(pk=2)))
        extended = copy.deepcopy(built)
        candidate = extended["properties"]["slots"]["items"]["properties"]["candidates"]["items"]
        candidate["properties"]["difficulty"] = schema.string()
        candidate["required"].append("difficulty")
        self.assertEqual(covered(extended), {"slots.*.candidates.*.difficulty"})

    def test_each_entry_names_gate_checks_that_exist_or_gives_a_reason(self):
        for path, entry in validate.FIELDS.items():
            with self.subTest(path):
                if isinstance(entry, validate.NoCheck):
                    self.assertTrue(entry.reason.strip(), "a field with no check needs a reason")
                else:
                    self.assertTrue(entry.gates and entry.why)
                    self.assertTrue(set(entry.gates) <= set(gate.CHECKS))
                    self.assertTrue(entry.functions and all(callable(f) for f in entry.functions))

    def test_every_gate_check_validates_some_field(self):
        used = {number for entry in validate.FIELDS.values() if isinstance(entry, validate.Validator) for number in entry.gates}
        self.assertEqual(used, set(gate.CHECKS))


class EveryTextFieldHasAPolicyTests(TestCase):
    fixtures = ["examples"]

    def policy_paths(self):
        """The paths of the texts the policies list, from the bank's three answer types."""
        found = set()
        for example in load_bank():
            card = Card(Simulation.objects.get(title=example["simulation"]["title"]))
            reply = example_as_reply(example, card)
            student, author = policies.items_for_plan(reply)
            found |= {re.sub(r"\.\d+(?=\.|$)", ".*", item.key) for item in student + author}
            for index, question in enumerate(example["challenge"]["questions"]):
                candidate = example_candidate(example, index, card)
                student, author = policies.items_for_candidate(candidate, question["answer_type"])
                found |= {"slots.*.candidates.*." + re.sub(r"\.\d+(?=\.|$)", ".*", i.key) for i in student + author}
        return found

    def test_every_free_text_field_has_a_policy_or_a_reason(self):
        built = schema.reply_schema(Card(Simulation.objects.get(pk=2)))
        missing = set(string_leaves(built)) - self.policy_paths() - set(EXEMPT)
        self.assertEqual(missing, set(), "text fields the model writes with no output-guard policy")

    def test_the_exemptions_are_real_fields_with_a_reason(self):
        built = set(string_leaves(schema.reply_schema(Card(Simulation.objects.get(pk=2)))))
        self.assertEqual(set(EXEMPT) - built, set())
        self.assertTrue(all(reason.strip() for reason in EXEMPT.values()))

    def test_the_policies_only_name_fields_that_exist(self):
        built = set(string_leaves(schema.reply_schema(Card(Simulation.objects.get(pk=2)))))
        self.assertEqual(self.policy_paths() - built, set())

    def test_the_student_texts_are_student_policies_and_the_notes_are_author_policies(self):
        reply = example_as_reply(load_bank()[0])
        student, author = policies.items_for_plan(reply)
        self.assertEqual({i.policy.audience for i in student}, {"student"})
        self.assertEqual({i.policy.audience for i in author}, {"author"})


class TheTableIsReadableTests(SimpleTestCase):
    def test_a_field_lists_its_gates_and_their_functions(self):
        entry = validate.FIELDS["slots.*.candidates.*.choice.answer"]
        self.assertEqual(entry.gates, ("G2", "G3", "G15"))
        self.assertIn(gate.g15_references, entry.functions)
