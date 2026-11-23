"""The coverage rule (EVALUATE_CALL §8): every leaf of each pass's reply schema has a code check or a named reason,
and every free-text field the evaluator writes has an output-guard policy that the code really applies."""

import copy
from unittest import mock

from django.test import SimpleTestCase

from ..guardrails.output import Policy
from . import audit, coverage, policies, schema, solve, verdict
from .coverage import Checked, Guarded, NoCheck, Quoted
from .tests_audit import AuditBase
from .tests_verdict import VerdictBase

BAD = "see https://example.com/x for it"  # markup: every policy refuses it, including the LaTeX ones


def free_text(node, prefix=""):
    """Leaf paths of the schema that are a string with no enum: the model's own words."""
    if "anyOf" in node:
        return [p for branch in node["anyOf"] for p in free_text(branch, prefix) if branch.get("type") != "null"]
    if node.get("type") == "object":
        return [p for key, sub in node["properties"].items() for p in free_text(sub, f"{prefix}{key}.")]
    if node.get("type") == "array":
        return free_text(node["items"], f"{prefix}*.")
    return [prefix.rstrip(".")] if node.get("type") == "string" and "enum" not in node else []


class TheTablesCoverTheSchemasTests(SimpleTestCase):
    schemas = {
        "pass A": (lambda: solve.reply_schema(["c1", "c2"]), coverage.SOLVE),
        "pass B": (lambda: audit.reply_schema(["c1"], ["c1", "c2"]), coverage.AUDIT),
    }

    def test_every_leaf_has_a_check_or_a_named_reason(self):
        for name, (build, table) in self.schemas.items():
            with self.subTest(name):
                leaves = set(schema.leaf_paths(build()))
                self.assertEqual(sorted(leaves - set(table)), [], "a field with no check and no reason")
                self.assertEqual(sorted(set(table) - leaves), [], "an entry for a field the schema doesn't have")

    def test_every_check_is_a_function_that_exists_and_every_entry_says_why(self):
        for name, (_, table) in self.schemas.items():
            for path, entry in table.items():
                with self.subTest(f"{name} {path}"):
                    if isinstance(entry, (Checked, Quoted)):
                        self.assertTrue(entry.checks and all(callable(c) for c in entry.checks))
                    if isinstance(entry, Guarded):
                        self.assertIsInstance(entry.policy, Policy)
                    if isinstance(entry, NoCheck):
                        self.assertTrue(entry.reason)
                    else:
                        self.assertTrue(entry.why, "say what is checked")

    def test_every_free_text_field_is_guarded_or_a_quote_code_looks_for(self):
        for name, (build, table) in self.schemas.items():
            for path in free_text(build()):
                with self.subTest(f"{name} {path}"):
                    self.assertIsInstance(table[path], (Guarded, Quoted), "free text with no output-guard policy")
                    self.assertNotIsInstance(table[path], NoCheck)

    def test_the_guarded_fields_are_the_ones_the_evaluator_writes_for_the_author(self):
        guarded = {path for table in (coverage.SOLVE, coverage.AUDIT) for path, entry in table.items() if isinstance(entry, Guarded)}
        self.assertIn("questions.*.answer.reason", guarded)
        self.assertIn("questions.*.options.*.feedback.fix", guarded)
        self.assertIn("challenge.pairs.*.why", guarded)
        self.assertIn("candidates.*.written", guarded)
        self.assertEqual(len([p for p in guarded if p.startswith("questions.")]), 8 * 2 + 1, "a reason and a fix for each of the eight parts, and the overall feedback")

    def test_the_new_policies_are_author_policies(self):
        for entry in [e for table in (coverage.SOLVE, coverage.AUDIT) for e in table.values() if isinstance(e, Guarded)]:
            self.assertEqual(entry.policy.audience, "author")


class ThePoliciesAreAppliedTests(VerdictBase):
    """A text that fails its policy is held back, wherever the model wrote it."""

    def test_every_guarded_text_of_pass_b_is_held_back_when_it_fails(self):
        item = self.question(self.choice)
        item["overall_feedback"] = BAD
        for part in item["parts"]:
            part.update(reason=BAD, fix=BAD)
        for option in item["options"]:
            for part in option["parts"]:
                part.update(reason=BAD, fix=BAD)
        result = self.judge(self.choice, item)
        expected = 1 + 2 * (6 + 4 * 2)
        self.assertEqual(len(result["held_back"]), expected)
        self.assertEqual(result["overall_feedback"], policies.HELD_BACK)
        for part in result["parts"].values():
            self.assertEqual((part["reason"], part["fix"]), (policies.HELD_BACK, policies.HELD_BACK))
        for option in result["options"]:
            for part in option["parts"].values():
                self.assertEqual((part["reason"], part["fix"]), (policies.HELD_BACK, policies.HELD_BACK))
        self.assertEqual(result["overall"], 9, "the grades stand")

    def test_the_challenges_texts_are_held_back_when_they_fail(self):
        reply = copy.deepcopy(self.honest["challenge"])
        for part in reply["parts"]:
            part.update(reason=BAD, fix=BAD)
        reply["pairs"].append({"ids": ["c1", "c3"], "problem": "same_idea_twice", "quote": self.quote_of(self.choice), "why": BAD})
        result = verdict.judge_challenge(reply, self.leaders, self.reply_, self.card)
        self.assertEqual(len(result["held_back"]), 3 * 2 + 1)
        self.assertEqual(result["pairs"][0]["why"], policies.HELD_BACK)

    def test_the_policy_each_text_is_checked_with_is_the_tables(self):
        table = {path.rsplit(".", 1)[-1] if path.endswith((".reason", ".fix")) else path: entry.policy for path, entry in coverage.AUDIT.items() if isinstance(entry, Guarded)}
        seen = {}
        original = policies.guard_texts

        def spy(items):
            for item in items:
                seen[item.key.rsplit(".", 1)[-1] if item.key != "overall_feedback" else item.key] = item.policy
            return original(items)

        with mock.patch("challenges.generator.verdict.policies.guard_texts", side_effect=spy):
            self.judge(self.choice)
        self.assertIs(seen["reason"], table["reason"])
        self.assertIs(seen["fix"], table["fix"])
        self.assertIs(seen["overall_feedback"], coverage.AUDIT["questions.*.overall_feedback"].policy)

    def test_every_guarded_text_of_pass_a_is_held_back_when_it_fails(self):
        def edit(payload, honest):
            for item in honest["candidates"]:
                item["facts_needed"][0]["fact"] = BAD
                item["work"] = [BAD, BAD]
                item["one_answer"].update(reason=BAD, other_answers=[BAD])
                item["doable"]["reason"] = BAD
                item["clear"]["reason"] = BAD
                if item["written"]:
                    item["written"] = BAD
                if item["expression"]:
                    item["expression"] = BAD
            return honest

        self.fake.edits["evaluate_solve"] = edit
        seen = {}
        original = policies.guard_texts

        def spy(items):
            seen.update({item.key: item.policy for item in items})
            return original(items)

        with mock.patch("challenges.generator.solve.policies.guard_texts", side_effect=spy):
            result = solve.run(self.card, self.reply_, self.cands)
        self.assertTrue(result.ok)
        for cand_id in ("c1", "c3", "c5"):
            entry = result.entries[cand_id]
            self.assertEqual(entry["facts"][0]["fact"], policies.HELD_BACK)
            self.assertEqual(entry["work"], [policies.HELD_BACK] * 2)
            self.assertEqual([entry["reports"][n]["reason"] for n in ("one_answer", "doable", "clear")], [policies.HELD_BACK] * 3)
            self.assertEqual(entry["reports"]["one_answer"]["other_answers"], [policies.HELD_BACK])
        self.assertEqual(result.entries["c3"]["answer"]["written"], policies.HELD_BACK)
        self.assertEqual(result.entries["c5"]["answer"]["expression"], policies.HELD_BACK)
        self.assertEqual(result.entries["c5"]["comparison"], "couldnt_compare", "the comparison reads the expression itself")
        table = coverage.SOLVE
        self.assertIs(seen["facts.0.fact"], table["candidates.*.facts_needed.*.fact"].policy)
        self.assertIs(seen["work.0"], table["candidates.*.work.*"].policy)
        self.assertIs(seen["answer.expression"], table["candidates.*.expression"].policy)
        self.assertIs(seen["answer.written"], table["candidates.*.written"].policy)
        self.assertIs(seen["one_answer.reason"], table["candidates.*.one_answer.reason"].policy)
        self.assertIs(seen["one_answer.other_answers.0"], table["candidates.*.one_answer.other_answers.*"].policy)
        self.assertIs(seen["doable.reason"], table["candidates.*.doable.reason"].policy)
        self.assertIs(seen["clear.reason"], table["candidates.*.clear.reason"].policy)
