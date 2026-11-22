"""The one door to the LLM: complete_json() makes a structured-output call and logs it.

Every call is logged to LLMCall (tokens, latency, ok, a short error code), never with the
prompt or the student's text. Settings live in simlab/settings.py (LLM_*).
"""

import json
import logging
import time
from contextlib import contextmanager
from pathlib import Path

from django.conf import settings

from .models import LLMCall

logger = logging.getLogger(__name__)

CHALLENGES_DIR = Path(__file__).resolve().parent
MIN_RETRY_S = 2  # a retry with less time than this left would only time out


class LLMError(Exception):
    """The call failed; str(error) is the short code, e.g. "timeout" or "bad_json"."""


class Malformed(Exception):
    """The model answered, but not usably. Worth exactly one retry."""


def load_prompt(relative_path):
    """A prompt's text, from challenges/<relative_path>.

    A folder is a prompt split into parts: its files named NN_*.md are joined in filename order,
    with a blank line between them. Anything else in the folder (its README.md) is never sent.
    """
    path = CHALLENGES_DIR / relative_path
    if path.is_dir():
        parts = sorted(p for p in path.glob("[0-9][0-9]_*.md") if p.is_file())
        return "\n\n".join(p.read_text(encoding="utf-8").strip() for p in parts)
    return path.read_text(encoding="utf-8")


def model_settings_for(stage, model):
    """The request options for `model` in `stage`: the model's own (LLM_MODEL_SETTINGS), with the stage's
    model_settings merged over them only when the model is the stage's own. So one stage can change its
    reasoning effort without changing every stage on that model, and an eval run with --model gets that
    model at its normal settings."""
    found = dict(settings.LLM_MODEL_SETTINGS.get(model, {}))
    config = settings.LLM_STAGES.get(stage, {})
    if model == config.get("model"):
        found.update(config.get("model_settings", {}))
    return found


def complete_json(stage, instructions, payload, schema, *, validate=None, model=None, challenge=None, eval_run=None):
    """One structured-output call for `stage`. Returns the parsed dict or raises LLMError.

    Retries once, only on malformed output, and only if MIN_RETRY_S remain of the deadline.
    """
    if settings.RUNNING_TESTS and not getattr(settings, "LLM_CALLS_IN_TESTS", False):
        raise LLMError("disabled_in_tests")  # a test must fake the LLM; it must never reach OpenAI
    from openai import OpenAI  # imported here so tests and `manage.py check` work without the package or a key

    model = model or settings.LLM_STAGES[stage]["model"]
    client = OpenAI(max_retries=0)  # the SDK retries twice by default, which would break "at most 1 retry"
    # A stage may set its own deadline (metadata on Save is slower); otherwise the shared one.
    deadline = time.monotonic() + settings.LLM_STAGES[stage].get("deadline_s", settings.LLM_DEADLINE_S)
    request = {
        "model": model,
        "instructions": instructions,
        "input": json.dumps(payload, ensure_ascii=False),
        "text": {"format": {"type": "json_schema", "name": stage, "schema": schema, "strict": True}},
        "max_output_tokens": settings.LLM_STAGES[stage]["max_output_tokens"],
        **model_settings_for(stage, model),
    }

    for _ in range(2):  # the first request and at most one retry
        started = time.monotonic()
        response, error = None, ""
        try:
            response = send(client, request, timeout=deadline - started)
            return read(response, validate)
        except Malformed as e:
            error = str(e)
        except LLMError as e:
            error = str(e)
            raise  # timeouts, 429s, HTTP and connection errors, refusals: a retry wouldn't help
        except Exception as e:
            error = f"unexpected: {type(e).__name__}"
            raise
        finally:
            # Runs on every path, including the return above: one row per request.
            log_call(stage, model, response, started, error, challenge, eval_run)
        if deadline - time.monotonic() < MIN_RETRY_S:
            break
    raise LLMError(error)


def send(client, request, timeout):
    """One request to the Responses API. API failures become LLMError with a short code."""
    with api_errors():
        return client.with_options(timeout=timeout).responses.create(**request)


@contextmanager
def api_errors():
    """Turn the SDK's exceptions into LLMError with a short code, for every kind of request."""
    import openai

    try:
        yield
    except openai.APITimeoutError:  # checked first: it's a subclass of APIConnectionError
        raise LLMError("timeout")
    except openai.RateLimitError:  # 429: also what a used-up spending cap looks like
        raise LLMError("rate_limit")
    except openai.APIStatusError as e:
        raise LLMError(f"http_{e.status_code}")
    except openai.APIConnectionError:
        raise LLMError("connection")


def moderate(texts, *, challenge=None, eval_run=None):
    """Is each text flagged by OpenAI's moderation check? A list of booleans, one per text.

    One request for all the texts (the check is free). Blank texts aren't sent and count as not
    flagged. Raises LLMError when the check can't run: callers decide what that means (guardrails/).
    """
    if settings.RUNNING_TESTS and not getattr(settings, "LLM_CALLS_IN_TESTS", False):
        raise LLMError("disabled_in_tests")  # a test must fake the LLM; it must never reach OpenAI
    flags = [False] * len(texts)
    sent = [(i, text) for i, text in enumerate(texts) if isinstance(text, str) and text.strip()]
    if not sent:
        return flags
    from openai import OpenAI

    model = settings.LLM_MODERATION_MODEL
    client = OpenAI(max_retries=0)
    started, response, error = time.monotonic(), None, ""
    try:
        with api_errors():
            response = client.with_options(timeout=settings.LLM_MODERATION_DEADLINE_S).moderations.create(
                model=model, input=[text for _, text in sent]
            )
        results = response.results or []
        if len(results) != len(sent):
            raise LLMError("bad_moderation")
        for (i, _), result in zip(sent, results):
            flags[i] = bool(result.flagged)
        return flags
    except LLMError as e:
        error = str(e)
        raise
    except Exception as e:  # anything odd counts as "the check couldn't run", never as "all clear"
        error = f"unexpected: {type(e).__name__}"
        raise LLMError("unexpected")
    finally:
        log_call("moderation", model, response, started, error, challenge, eval_run)


def read(response, validate):
    """The parsed JSON. Raises Malformed (retry once) or LLMError (a refusal: no retry)."""
    if refused(response):
        raise LLMError("refusal")
    if response.status == "incomplete":
        # e.g. hidden reasoning tokens used up max_output_tokens before the JSON was finished
        reason = getattr(response.incomplete_details, "reason", None) or "unknown"
        raise Malformed(f"incomplete:{reason}")
    try:
        result = json.loads(response.output_text)
    except ValueError:
        raise Malformed("bad_json")
    if not isinstance(result, dict):
        raise Malformed("bad_json")
    if validate is not None:
        # Structured Outputs fixes the shape; validate() checks what a schema can't (e.g. ids 1..n).
        try:
            validate(result)
        except ValueError as e:
            raise Malformed(f"invalid: {e}")
    return result


def refused(response):
    return any(
        getattr(content, "type", None) == "refusal"
        for item in response.output or []
        if getattr(item, "type", None) == "message"
        for content in item.content
    )


def log_call(stage, model, response, started, error, challenge, eval_run):
    """One LLMCall row. A logging failure must never break grading, so it's caught here."""
    try:
        usage = getattr(response, "usage", None)
        LLMCall.objects.create(
            stage=stage,
            model=model,
            input_tokens=getattr(usage, "input_tokens", 0) or 0,
            output_tokens=getattr(usage, "output_tokens", 0) or 0,  # includes hidden reasoning tokens
            latency_ms=round((time.monotonic() - started) * 1000),
            ok=not error,
            error=error[:500],
            challenge=challenge,
            eval_run=eval_run,
        )
    except Exception:
        logger.exception("Could not log an LLM call for stage %s", stage)
