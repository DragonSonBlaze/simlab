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
from . import algebra, choice, messages, text
from .common import MetadataFailed, source_hash, stored

logger = logging.getLogger(__name__)

# answer_type -> generator module. Numeric is frozen.
GENERATORS = {"choice": choice, "text": text, "algebra": algebra}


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

        def rehash(generator=generator, stage=stage, question=question):
            return source_hash(
                generator.SCHEMA_NAME, stage["prompt"], stage["model"], simulation, question,
                generator.HASHED_FIELDS, topics if generator.USES_TOPICS else None,
            )

        digest = rehash()
        previous = existing_by_id.get(question.get("id")) or {}
        if not settings.LLM_METADATA_ON_SAVE:
            # Off: no call. Stored metadata is kept while it still describes the question (same hash);
            # turning the switch off must not wipe it. A changed question can't keep metadata about the old one.
            if previous.get("status") and previous.get("source_hash") == digest:
                result = reused(generator, previous, question, simulation)
            else:
                result = {"status": "off"}
        elif previous.get("status") == "ok" and previous.get("source_hash") == digest:
            result = reused(generator, previous, question, simulation)  # nothing that matters changed: no call
        else:
            result = generate(generator, stage, digest, question, simulation, challenge, topics)
        if generator is algebra:
            # May fill an empty key with the AI's (two agreeing calls), and tracks the author's confirmation.
            result = algebra.settle_key(question, previous, result, rehash)
        metadata.append(result)
        warnings += warnings_for(index, question, result)
    return metadata, warnings


def generate(generator, stage, digest, question, simulation, challenge, topics=()):
    """One call, validated and cleaned. Any failure becomes status "failed", never an exception."""
    args = (generator.SCHEMA_NAME, digest, stage["prompt"], stage["model"])
    try:
        make = lambda: one_call(generator, stage, question, simulation, challenge, topics)  # noqa: E731
        # A generator may make more than one call (algebra with no key makes two, which must agree).
        data = generator.generate(make, question) if hasattr(generator, "generate") else make()
        return stored("ok", *args, data=data)
    except MetadataFailed as error:  # e.g. moderation couldn't run (fail closed), or the AI's maths doesn't read
        return stored("failed", *args, error=error.code)
    except LLMError as error:
        return stored("failed", *args, error=str(error))
    except Exception:
        # A missing key, a bug in clean(): logged, and Save still goes through.
        logger.exception("Metadata for a %s question failed", generator.SCHEMA_NAME)
        return stored("failed", *args, error="unexpected")


def reused(generator, previous, question, simulation):
    """Stored metadata, re-checked by today's code guard before it's used again (no LLM call).

    The hash says the question hasn't changed, but the guard may have: metadata made before a guard
    change would otherwise never be checked again. Every usable flag and problems list is recomputed;
    what moderation hid stays hidden."""
    if previous.get("status") != "ok" or not previous.get("data"):
        return previous
    return {**previous, "data": generator.recheck(previous["data"], question, simulation)}


def one_call(generator, stage, question, simulation, challenge, topics=(), eval_run=None):
    """One call, its output guard and the generator's clean(). Raises LLMError or MetadataFailed.

    stage: the settings entry, or the eval's copy with its own prompt and model. eval_run: for the LLMCall rows.
    """
    result = complete_json(
        generator.STAGE,
        load_prompt(stage["prompt"]),
        generator.payload(question, simulation, list(topics), prompt=stage["prompt"]),
        generator.SCHEMA,
        validate=generator.validator(question),
        model=stage["model"],
        challenge=challenge,
        eval_run=eval_run,
    )
    # Every text the model wrote goes through the output guard: code checks, then one moderation request.
    context = context_for(question, simulation)
    verdicts = check_outputs(generator.output_items(result, question), context, challenge=challenge, eval_run=eval_run)
    if unavailable(verdicts):
        raise MetadataFailed("moderation_unavailable")  # fail closed; retried on the next Save
    signals = screen("\n".join(generator.question_texts(question)))
    return generator.clean(result, question, simulation, verdicts=verdicts, signals=signals)


def warnings_for(index, question, result):
    """Author warnings from stored metadata. Reused metadata repeats them: they still apply."""
    found = algebra.warnings_for(index, question, result, warning) if question.get("answer_type") == "algebra" else []
    if result.get("status") == "failed":
        if result.get("error") != "model_answer_unreadable":  # that one has its own algebra warning
            found.insert(0, warning(index, "prompt", messages.CALL_FAILED.format(code=result.get("error") or "unknown")))
        return found
    data = result.get("data") or {}
    if question.get("answer_type") == "choice" and data.get("agrees") is False:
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
