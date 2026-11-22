"""Every piece of LLM-written text passes the code guard, including stored metadata (part 5b).

- every string field in every LLM schema has an output-guard policy, or a named reason it doesn't need one
- stored metadata is re-checked on reuse and by `manage.py recheck_metadata`, with no LLM call
"""

import io
import re

from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from .grading.algebra import explain
from .grading.text_llm import GRADE_SCHEMA, feedback_items
from .metadata import algebra, choice, text
from .metadata.choice import HIDDEN
from .models import Question
from .tests_metadata import MetadataSaveBase, answer, model_result

# String fields an LLM writes that need no text policy, and why. Everything else must be in output_items.
EXEMPT = {
    "choice": {
        "sim_links.controls.*": "kept only if it's an exact name on the sim card",
        "sim_links.readouts.*": "kept only if it's an exact name on the sim card",
        "sim_links.tools.*": "kept only if it's an exact name on the sim card",
    },
    "text": {"misconceptions.*.id": "replaced by code (m1, m2, …)"},
    "algebra": {"unknown": "kept only if it reads as one LaTeX symbol (symbol_name)"},
    "grade_text": {
        "points.*.evidence": "must be found word for word in the student's answer, or the point is missing",
        "diagnosis.misconception_id": "kept only if it names a known misconception",
        "diagnosis.step_from": "must be found word for word in the student's answer",
        "diagnosis.step_to": "must be found word for word in the student's answer",
    },
    "grade_algebra": {},
}


def string_paths(schema, prefix=""):
    """Dotted paths of the free-text string fields in a JSON schema ("options.*.idea"); enums are skipped."""
    kind = schema.get("type")
    if kind == "object":
        return [p for key, sub in schema["properties"].items() for p in string_paths(sub, f"{prefix}{key}.")]
    if kind == "array":
        return string_paths(schema["items"], f"{prefix}*.")
    if kind == "string" and "enum" not in schema:
        return [prefix.rstrip(".")]
    return []


def sample(schema):
    """A value of the schema's shape: every string "x y z", every array one item, every integer 1."""
    kind = schema.get("type")
    if kind == "object":
        return {key: sample(sub) for key, sub in schema["properties"].items()}
    if kind == "array":
        return [sample(schema["items"])]
    if kind == "string":
        return schema["enum"][0] if "enum" in schema else "x y z"
    return 1


def covered(items):
    return {re.sub(r"\.\d+(?=\.|$)", ".*", item.key) for item in items}


class EveryOutputHasAPolicyTests(SimpleTestCase):
    def check(self, name, schema, items):
        missing = set(string_paths(schema)) - covered(items) - set(EXEMPT[name])
        self.assertEqual(missing, set(), f"{name}: LLM fields with no output-guard policy")
        self.assertTrue(all(item.policy for item in items))

    def test_metadata_generators(self):
        question = {"choices": ["a"], "answer": 0, "symbols": ["L"], "prompt": "p", "setup_instructions": ""}
        for name, generator in (("choice", choice), ("text", text), ("algebra", algebra)):
            with self.subTest(name):
                result = sample(generator.SCHEMA)
                self.check(name, generator.SCHEMA, generator.output_items(result, question))

    def test_both_graders_feedback(self):
        raw = sample(GRADE_SCHEMA)
        self.check("grade_text", GRADE_SCHEMA, feedback_items(raw["feedback"], raw["diagnosis"]))
        self.check("grade_algebra", explain.SCHEMA, explain.output_items(sample(explain.SCHEMA)))


@override_settings(LLM_METADATA_ON_SAVE=True, LLM_CALLS_IN_TESTS=True)
class StoredMetadataIsRecheckedTests(MetadataSaveBase):
    BAD = "Time 10 swings at each mass and compare."  # a digit: today's guard holds it back

    def stored_with(self, challenge_id, **option):
        question = Question.objects.get(challenge_id=challenge_id, order=0)
        meta = question.metadata
        meta["data"]["options"][0].update(option)
        question.metadata = meta
        question.save(update_fields=["metadata"])
        return question

    def test_a_stored_suggestion_todays_guard_rejects_is_held_back_on_the_next_save_with_no_call(self):
        challenge_id = self.save(answer(model_result())).data["id"]
        # As if made before the guard: usable, with a digit in it.
        self.stored_with(challenge_id, suggested_feedback=self.BAD, usable=True, problems=[])
        self.save(payload=self.edit_payload(challenge_id), challenge_id=challenge_id)
        self.assertEqual(self.create_call.call_count, 0)  # reused: no LLM call
        option = self.stored(challenge_id)["data"]["options"][0]
        self.assertEqual((option["suggested_feedback"], option["usable"], option["problems"]), (self.BAD, False, ["digits"]))

    def test_recheck_metadata_finds_it_and_fixes_it(self):
        challenge_id = self.save(answer(model_result())).data["id"]
        self.stored_with(challenge_id, suggested_feedback=self.BAD, usable=True, problems=[])
        out = io.StringIO()
        call_command("recheck_metadata", "--dry-run", stdout=out)
        self.assertIn("options.0.usable: True -> False", out.getvalue())
        self.assertTrue(self.stored(challenge_id)["data"]["options"][0]["usable"])  # dry run: nothing saved
        call_command("recheck_metadata", stdout=io.StringIO())
        self.assertFalse(self.stored(challenge_id)["data"]["options"][0]["usable"])
        out = io.StringIO()
        call_command("recheck_metadata", stdout=out)
        self.assertIn("unchanged", out.getvalue())

    def test_moderation_hidden_text_stays_hidden(self):
        challenge_id = self.save(answer(model_result())).data["id"]
        self.stored_with(challenge_id, suggested_feedback=HIDDEN, usable=False, problems=["moderation_flagged"])
        call_command("recheck_metadata", stdout=io.StringIO())
        option = self.stored(challenge_id)["data"]["options"][0]
        self.assertEqual((option["suggested_feedback"], option["usable"], option["problems"]), (HIDDEN, False, ["moderation_flagged"]))

    def test_algebra_latex_that_isnt_latex_is_held_back(self):
        from .tests_algebra_llm import algebra_payload, algebra_result

        result = algebra_result(forms=[{"latex": "<b>2\\pi</b>", "idea": "a", "hint": "Check the square root step."}])
        data = self.stored(self.save(answer(result), payload=algebra_payload()).data["id"])["data"]
        self.assertEqual(data["dropped_wrong_forms"], [{"latex": "<b>2\\pi</b>", "reason": "held_back"}])
        bad_answer = self.save(answer(algebra_result(model_answer="see https://example.com")), payload=algebra_payload())
        meta = self.stored(bad_answer.data["id"])
        self.assertEqual((meta["status"], meta["error"]), ("failed", "model_answer_held_back"))

    generators = {"choice": choice, "algebra": algebra}

