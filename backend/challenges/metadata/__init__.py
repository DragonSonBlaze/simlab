"""Question metadata, made by the LLM when the author saves. Students never see it directly.

One call per question whose content changed, and only for answer types with a generator. The calls
run BEFORE the database transaction (a call takes seconds). Save never fails because of them: a failed
call stores status "failed" plus a warning, grading uses the plain path, and the next Save tries again.

Guardrails (challenges/guardrails/), the same ones the text grader uses:
- the question's own text is screened for injection (an author is trusted, but text pasted from
  elsewhere, or generated in level (b), isn't): on a hit, no AI suggestion reaches students
- everything the model wrote goes through the output guard (guardrails/output.py): code checks per
  kind of field, then one moderation request; flagged text is hidden from the author and never shown
  to students, and a student-facing text that fails any check is kept from students, with the reason
- if moderation can't run, the metadata is stored as failed (fail closed), and the next Save retries
"""

import logging

from django.conf import settings

from ..guardrails.injection import screen
from ..guardrails.output import check_outputs, context_for, unavailable
from ..llm import LLMError, complete_json, load_prompt
from . import choice, messages, text
from .common import source_hash, stored

logger = logging.getLogger(__name__)

# answer_type -> generator module. Algebra plugs in here later; numeric is frozen.
GENERATORS = {"choice": choice, "text": text}


def build_metadata(questions, simulation, existing_by_id, challenge=None, topics=()):
    """Metadata for each validated question, in payload order, plus the author warnings.

    existing_by_id: {question id: stored metadata} when editing, so unchanged questions skip the call.
    challenge: set on an edit, so the LLMCall rows point at it (on a create it doesn't exist yet).
    topics: the challenge's learning goals, for generators whose prompt uses them.
    """
    metadata, warnings = [], []
    for index, question in enumerate(questions):
        generator = GENERATORS.get(question["answer_type"])
        if generator is None:
            metadata.append({})
            continue
        stage = settings.LLM_STAGES[generator.STAGE]
        digest = source_hash(
            generator.SCHEMA_NAME, stage["prompt"], stage["model"], simulation, question,
            generator.HASHED_FIELDS, topics if generator.USES_TOPICS else None,
        )
        previous = existing_by_id.get(question.get("id")) or {}
        if not settings.LLM_METADATA_ON_SAVE:
            # Off: no call. Stored metadata is kept while it still describes the question (same hash);
            # turning the switch off must not wipe it. A changed question can't keep metadata about the old one.
            result = previous if previous.get("status") and previous.get("source_hash") == digest else {"status": "off"}
            metadata.append(result)
            warnings += warnings_for(index, question, result)
            continue
        if previous.get("status") == "ok" and previous.get("source_hash") == digest:
            result = previous  # nothing that matters changed: no call
        else:
            result = generate(generator, stage, digest, question, simulation, challenge, topics)
        metadata.append(result)
        warnings += warnings_for(index, question, result)
    return metadata, warnings


def generate(generator, stage, digest, question, simulation, challenge, topics=()):
    """One call, validated and cleaned. Any failure becomes status "failed", never an exception."""
    args = (generator.SCHEMA_NAME, digest, stage["prompt"], stage["model"])
    try:
        result = complete_json(
            generator.STAGE,
            load_prompt(stage["prompt"]),
            generator.payload(question, simulation, list(topics)),
            generator.SCHEMA,
            validate=generator.validator(question),
            challenge=challenge,
        )
        # Every text the model wrote goes through the output guard: code checks, then one moderation request.
        context = context_for(question, simulation)
        verdicts = check_outputs(generator.output_items(result, question), context, challenge=challenge)
        if unavailable(verdicts):
            return stored("failed", *args, error="moderation_unavailable")  # fail closed; retried on the next Save
        signals = screen("\n".join(generator.question_texts(question)))
        data = generator.clean(result, question, simulation, verdicts=verdicts, signals=signals)
        return stored("ok", *args, data=data)
    except LLMError as error:
        return stored("failed", *args, error=str(error))
    except Exception:
        # A missing key, a bug in clean(): logged, and Save still goes through.
        logger.exception("Metadata for a %s question failed", generator.SCHEMA_NAME)
        return stored("failed", *args, error="unexpected")


def warnings_for(index, question, result):
    """Author warnings from stored metadata. Reused metadata repeats them: they still apply."""
    if result.get("status") == "failed":
        return [warning(index, "prompt", messages.CALL_FAILED.format(code=result.get("error") or "unknown"))]
    data = result.get("data") or {}
    found = []
    if data.get("agrees") is False:
        pick = data["model_pick"]
        text = question["choices"][pick] if 0 <= pick < len(question["choices"]) else "?"
        found.append(warning(index, "answer", messages.KEY_DISAGREES.format(number=pick + 1, text=text)))
    for issue in data.get("issues") or []:
        found.append(warning(index, "prompt", messages.ISSUE.format(issue=issue)))
    if data.get("injection_signals"):
        found.append(warning(index, "prompt", messages.INJECTION_IN_QUESTION.format(signals=", ".join(data["injection_signals"]))))
    if data.get("moderation_hidden"):
        found.append(warning(index, "prompt", messages.MODERATION_HIDDEN))
    return found


def warning(question, field, message):
    # Same shape as checks.check_challenge's warnings.
    return {"question": question, "field": field, "message": message}
