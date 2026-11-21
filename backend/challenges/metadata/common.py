"""Pieces every metadata generator shares: the change hash, the sim card's names, the stored dicts."""

import hashlib
import json

from django.utils import timezone

# The question fields that decide the metadata. Option feedback, the title or the statement aren't
# here, so editing them reuses the stored metadata instead of paying for a new call.
HASHED_FIELDS = ["kind", "prompt", "setup_instructions", "sim_setup", "choices", "answer"]


def source_hash(schema, prompt, model, simulation, question):
    """sha256 over everything the call depends on. A new prompt, model or key means a new call."""
    source = {
        "schema": schema,
        "prompt": prompt,
        "model": model,
        "simulation": simulation.id,
        **{field: question.get(field) for field in HASHED_FIELDS},
    }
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
