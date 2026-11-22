"""The example bank: one basic activity per simulation, one JSON file each (examples/README in level-b/).

An example is the level (a) author API's payload plus `meta` and `why` on every question, the facts the
questions use, and the sim's hidden values. Files are read once; every caller gets its own copy, because
the seeded-defect tests break examples on purpose.
"""

import copy
import json
from functools import lru_cache
from pathlib import Path

EXAMPLES_DIR = Path(__file__).resolve().parent / "examples"


@lru_cache(maxsize=1)
def _read_all():
    return tuple(json.loads(path.read_text(encoding="utf-8")) for path in sorted(EXAMPLES_DIR.glob("*.json")))


def load_bank():
    """Every example activity, in file-name order (so a seeded pick is the same on every machine)."""
    return copy.deepcopy(list(_read_all()))


def example_for(bank, title):
    """The example activity of the simulation with this card title, or None. Matched on the title, because
    database ids differ between machines."""
    for example in bank:
        if isinstance(example, dict) and (example.get("simulation") or {}).get("title") == title:
            return example
    return None


def hidden_values(example):
    """The values the card keeps from students: [{"name", "value", "unit"}]."""
    return list((example or {}).get("hidden_values", []))


def bank_questions(bank):
    """(example, index, question) for every question of every example."""
    for example in bank:
        for index, question in enumerate(example["challenge"]["questions"]):
            yield example, index, question
