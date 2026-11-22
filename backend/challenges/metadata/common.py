"""Pieces every metadata generator shares: the change hash, the sim card's names, the stored dicts."""

import hashlib
import json

from django.utils import timezone


class MetadataFailed(Exception):
    """The model answered, but code can't use the answer (e.g. its algebra doesn't read). Stored as failed."""

    def __init__(self, code, detail=""):
        super().__init__(code)
        self.code = code
        self.detail = detail  # e.g. the LaTeX that didn't read, for the eval; not stored on Save

# The question fields that decide the metadata. Option feedback, the title or the statement aren't
# here, so editing them reuses the stored metadata instead of paying for a new call.
HASHED_FIELDS = ["kind", "prompt", "setup_instructions", "sim_setup", "choices", "answer"]


def source_hash(schema, prompt, model, simulation, question, fields=HASHED_FIELDS, topics=None):
    """sha256 over everything the call depends on. A new prompt, model or key means a new call.

    fields: the question fields this generator's call reads. topics: the challenge's learning goals,
    only for a generator that sends them (so other generators' hashes don't change when goals do).
    """
    source = {
        "schema": schema,
        "prompt": prompt,
        "model": model,
        "simulation": simulation.id,
        **{field: question.get(field) for field in fields},
    }
    if topics is not None:
        source["topics"] = list(topics)
    return hashlib.sha256(json.dumps(source, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def card_names(simulation):
    """The exact `name`s on the sim card, by group. The model may only link to these."""

    def names(items):
        return {item.get("name") for item in items or [] if isinstance(item, dict) and item.get("name")}

    return {
        "controls": names(simulation.parameters),
        "readouts": names(simulation.readouts),
        "tools": names(simulation.tools),
    }


def stored(status, schema, digest, prompt, model, error="", data=None):
    """The dict saved in Question.metadata for a call that ran (ok) or failed."""
    return {
        "status": status,
        "schema": schema,
        "source_hash": digest,
        "prompt": prompt,
        "model": model,
        "generated_at": timezone.now().isoformat(),
        "error": error,
        "data": data,
    }
