"""llm.complete_json with the OpenAI client mocked: no real calls, no key needed."""

import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import httpx2 as httpx  # the HTTP library openai 3.x uses; only to build fake errors
import openai
from django.conf import settings
from django.test import TestCase, override_settings

from .llm import LLMError, complete_json, load_prompt, moderate
from .models import Challenge, EvalRun, LLMCall

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}
REQUEST = httpx.Request("POST", "https://api.openai.com/v1/responses")


def reply(text='{"ok": true}', status="completed", reason=None, refusal=False):
    """A fake Responses API result with just the fields llm.py reads."""
    content = [SimpleNamespace(type="refusal" if refusal else "output_text")]
    return SimpleNamespace(
        status=status,
        incomplete_details=SimpleNamespace(reason=reason) if reason else None,
        output_text=text,
        output=[SimpleNamespace(type="message", content=content)],
        usage=SimpleNamespace(input_tokens=120, output_tokens=30),
    )


def http_error(cls, code):
    return cls("error", response=httpx.Response(code, request=REQUEST), body=None)


@override_settings(LLM_CALLS_IN_TESTS=True)
class CompleteJsonTests(TestCase):
    def call(self, *results, **kwargs):
        """Run complete_json with the client returning (or raising) `results` in order."""
        with mock.patch("openai.OpenAI") as client_class:
            create = client_class.return_value.with_options.return_value.responses.create
            create.side_effect = list(results)
            self.create = create
            self.client_class = client_class
            return complete_json("grade_text", "Reply with ok.", {"answer": "hi"}, SCHEMA, **kwargs)

    def rows(self):
        return list(LLMCall.objects.order_by("id").values_list("ok", "error"))

    def test_success_logs_one_ok_row(self):
        self.assertEqual(self.call(reply()), {"ok": True})
        self.client_class.assert_called_once_with(max_retries=0)  # the SDK must not retry on its own
        row = LLMCall.objects.get()
        self.assertEqual((row.stage, row.model, row.ok, row.error), ("grade_text", "gpt-5.4-mini", True, ""))
        self.assertEqual((row.input_tokens, row.output_tokens), (120, 30))
        self.assertGreaterEqual(row.latency_ms, 0)

    def test_incomplete_retries_once(self):
        result = self.call(reply("", status="incomplete", reason="max_output_tokens"), reply())
        self.assertEqual(result, {"ok": True})
        self.assertEqual(self.rows(), [(False, "incomplete:max_output_tokens"), (True, "")])

    def test_bad_json_twice_raises(self):
        with self.assertRaisesMessage(LLMError, "bad_json"):
            self.call(reply("not json"), reply('["a list"]'))
        self.assertEqual(self.rows(), [(False, "bad_json"), (False, "bad_json")])

    def test_validate_raising_retries(self):
        def validate(result):
            if result["ok"] is not True:
                raise ValueError("ok must be true")

        self.assertEqual(self.call(reply('{"ok": false}'), reply(), validate=validate), {"ok": True})
        self.assertEqual(self.rows(), [(False, "invalid: ok must be true"), (True, "")])

    @override_settings(LLM_DEADLINE_S=1)
    def test_no_retry_when_under_two_seconds_remain(self):
        with self.assertRaisesMessage(LLMError, "bad_json"):
            self.call(reply("not json"), reply())
        self.assertEqual(self.create.call_count, 1)

    def test_errors_that_are_not_retried(self):
        cases = [
            (openai.APITimeoutError(request=REQUEST), "timeout"),
            (http_error(openai.RateLimitError, 429), "rate_limit"),
            (http_error(openai.InternalServerError, 500), "http_500"),
            (openai.APIConnectionError(request=REQUEST), "connection"),
            (reply(refusal=True), "refusal"),
        ]
        for result, code in cases:
            with self.subTest(code=code):
                LLMCall.objects.all().delete()
                with self.assertRaisesMessage(LLMError, code):
                    self.call(result, reply())
                self.assertEqual(self.create.call_count, 1)
                self.assertEqual(self.rows(), [(False, code)])

    def test_model_settings(self):
        self.call(reply(), model="gpt-4.1-mini")
        sent = self.create.call_args.kwargs
        self.assertEqual(sent["temperature"], 0)
        self.assertNotIn("reasoning", sent)

        self.call(reply())  # the stage's default model, gpt-5.4-mini
        sent = self.create.call_args.kwargs
        self.assertNotIn("temperature", sent)
        self.assertEqual(sent["reasoning"], {"effort": "low"})
        self.assertEqual(sent["text"]["format"]["schema"], SCHEMA)
        self.assertTrue(sent["text"]["format"]["strict"])
        self.assertEqual(sent["max_output_tokens"], 2000)

    def test_a_stage_can_override_its_models_settings(self):
        from .llm import model_settings_for

        stages = {**settings.LLM_STAGES, "grade_text": {**settings.LLM_STAGES["grade_text"], "model_settings": {"reasoning": {"effort": "medium"}}}}
        with override_settings(LLM_STAGES=stages):
            # Only this stage changes; another stage on the same model keeps the model's own settings.
            self.assertEqual(model_settings_for("grade_text", "gpt-5.4-mini"), {"reasoning": {"effort": "medium"}})
            self.assertEqual(model_settings_for("metadata_choice", "gpt-5.4-mini"), {"reasoning": {"effort": "low"}})
            # Another model (an eval's --model) gets only its own settings, never the stage's.
            self.assertEqual(model_settings_for("grade_text", "gpt-5.5"), {"reasoning": {"effort": "low"}})
            self.call(reply())
        self.assertEqual(self.create.call_args.kwargs["reasoning"], {"effort": "medium"})

    def test_every_stage_but_the_judge_uses_mini(self):
        for stage, config in settings.LLM_STAGES.items():
            with self.subTest(stage=stage):
                self.assertEqual(config["model"], "gpt-5.5" if stage == "judge_feedback" else "gpt-5.4-mini")
                if stage != "generate_challenge":  # level (b) call 1: effort none so that temperature is accepted
                    self.assertNotIn("model_settings", config)

    def test_timeout_is_the_time_left(self):
        self.call(reply())
        timeout = self.client_class.return_value.with_options.call_args.kwargs["timeout"]
        self.assertTrue(9 < timeout <= 10)

    def test_a_stage_can_set_its_own_deadline(self):
        stages = {**settings.LLM_STAGES, "grade_text": {**settings.LLM_STAGES["grade_text"], "deadline_s": 25}}
        with override_settings(LLM_STAGES=stages):
            self.call(reply())
        timeout = self.client_class.return_value.with_options.call_args.kwargs["timeout"]
        self.assertTrue(24 < timeout <= 25)

    def test_metadata_stage_has_a_longer_deadline(self):
        self.assertEqual(settings.LLM_STAGES["metadata_choice"]["deadline_s"], 25)

    def test_challenge_and_eval_run_are_set(self):
        challenge = Challenge.objects.create(title="C")
        run = EvalRun.objects.create(task="grade_text")
        self.call(reply(), challenge=challenge, eval_run=run)
        row = LLMCall.objects.get()
        self.assertEqual((row.challenge, row.eval_run), (challenge, run))

    def test_a_logging_error_does_not_break_the_call(self):
        with mock.patch.object(LLMCall.objects, "create", side_effect=RuntimeError("db down")):
            with self.assertLogs("challenges.llm", "ERROR"):
                self.assertEqual(self.call(reply()), {"ok": True})


class LoadPromptTests(TestCase):
    def test_reads_a_file_under_challenges(self):
        self.assertTrue(load_prompt("fixtures/examples.json").lstrip().startswith("["))

    def test_a_folder_joins_its_numbered_parts_in_order(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
            for name, text in [("02_b.md", "Second.\n"), ("01_a.md", "First."), ("README.md", "Not sent."), ("notes.md", "No.")]:
                (Path(folder) / name).write_text(text, encoding="utf-8")
            self.assertEqual(load_prompt(Path(folder).name), "First.\n\nSecond.")


class MetadataFlagTests(TestCase):
    def test_metadata_on_save_is_off_under_manage_py_test(self):
        self.assertFalse(settings.LLM_METADATA_ON_SAVE)


def moderation_reply(*flagged):
    return SimpleNamespace(results=[SimpleNamespace(flagged=f) for f in flagged])


@override_settings(LLM_CALLS_IN_TESTS=True)
class ModerateTests(TestCase):
    def call(self, texts, result, **kwargs):
        with mock.patch("openai.OpenAI") as client_class:
            create = client_class.return_value.with_options.return_value.moderations.create
            create.side_effect = [result]
            self.create = create
            self.client_class = client_class
            return moderate(texts, **kwargs)

    def test_one_request_and_blank_texts_are_not_sent(self):
        self.assertEqual(self.call(["fine", "", "bad", None], moderation_reply(False, True)), [False, False, True, False])
        self.assertEqual(self.create.call_args.kwargs, {"model": "omni-moderation-latest", "input": ["fine", "bad"]})
        self.client_class.assert_called_once_with(max_retries=0)
        timeout = self.client_class.return_value.with_options.call_args.kwargs["timeout"]
        self.assertEqual(timeout, 5)
        row = LLMCall.objects.get()
        self.assertEqual((row.stage, row.model, row.ok), ("moderation", "omni-moderation-latest", True))

    def test_nothing_to_check_makes_no_request(self):
        self.assertEqual(self.call(["", "  "], moderation_reply()), [False, False])
        self.create.assert_not_called()
        self.assertFalse(LLMCall.objects.exists())

    def test_failures_raise_and_are_logged(self):
        cases = [
            (openai.APITimeoutError(request=REQUEST), "timeout"),
            (http_error(openai.RateLimitError, 429), "rate_limit"),
            (moderation_reply(True), "bad_moderation"),  # one result for two texts
            (ValueError("odd"), "unexpected"),
        ]
        for result, code in cases:
            with self.subTest(code=code):
                LLMCall.objects.all().delete()
                with self.assertRaisesMessage(LLMError, code):
                    self.call(["a", "b"], result)
                self.assertFalse(LLMCall.objects.get().ok)

    def test_challenge_and_eval_run_are_set(self):
        challenge = Challenge.objects.create(title="C")
        run = EvalRun.objects.create(task="grade_text")
        self.call(["a"], moderation_reply(False), challenge=challenge, eval_run=run)
        row = LLMCall.objects.get()
        self.assertEqual((row.challenge, row.eval_run), (challenge, run))


class SafetyNetTests(TestCase):
    """No LLM_CALLS_IN_TESTS here: the real complete_json must refuse before it builds a client."""

    def test_complete_json_refuses_under_the_test_runner(self):
        with mock.patch("openai.OpenAI") as client_class:
            with self.assertRaisesMessage(LLMError, "disabled_in_tests"):
                complete_json("grade_text", "Reply with ok.", {"answer": "hi"}, SCHEMA)
        client_class.assert_not_called()

    def test_moderate_refuses_under_the_test_runner(self):
        with mock.patch("openai.OpenAI") as client_class:
            with self.assertRaisesMessage(LLMError, "disabled_in_tests"):
                moderate(["some text"])
        client_class.assert_not_called()
