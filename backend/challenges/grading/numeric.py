"""Numeric answers, all decided by code, checked in this order:
correct (within the tolerance) -> the author's common wrong answers (their hints) ->
close (within 2x the tolerance, half marks) -> otherwise one of five polite generic messages.
A specific diagnosis from the author beats "close", so it comes before it.

The feedback never contains the key or the tolerance, and never says "too high" or "too low":
students can resubmit freely, so a direction would let them binary-search the answer without the sim.
"""

import math
import zlib

from . import messages


def is_number(value):
    # bool is a subclass of int in Python, so True would otherwise count as 1.
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def parse(response):
    """The student's number, or None. Strict: the card is a number box, so no units or commas."""
    try:
        x = float(str(response).strip())  # str(None) and str(True) fail here too
    except ValueError:
        return None
    return x if math.isfinite(x) else None  # rejects "inf" and "nan"


def grade_numeric(question, response):
    key, tol = question.answer, question.tolerance
    if not is_number(key) or not is_number(tol) or tol <= 0:
        return {"is_correct": False, "score": None, "feedback": messages.NO_KEY}
    x = parse(response)
    if x is None:
        return {"is_correct": False, "score": None, "feedback": messages.with_unit(messages.NUMERIC_INVALID, question.unit)}

    err = abs(x - key)
    # Floating point: abs(1.229 - 1.179) is 0.05000000000000004, so an answer exactly on the edge
    # would fail without this tiny allowance.
    eps = 1e-9 * max(1, abs(key))
    if err <= tol + eps:
        return {"is_correct": True, "score": 1.0, "feedback": messages.NUMERIC_CORRECT}
    hint = author_hint(x, question.wrong_answers, tol)
    if hint:
        return {"is_correct": False, "score": 0.0, "feedback": hint}
    if err <= 2 * tol + eps:
        return {"is_correct": False, "score": 0.5, "feedback": messages.NUMERIC_CLOSE}
    return {"is_correct": False, "score": 0.0, "feedback": generic_wrong_message(question, x)}


def generic_wrong_message(question, x):
    """One of the polite generic messages, picked by the answer itself.

    Deterministic on purpose: the same answer always gets the same message (resubmitting it
    doesn't shuffle the text), while different answers vary. crc32, not hash(): Python's
    string hash changes with every process, so the pick would change after a restart.
    """
    options = messages.NUMERIC_WRONG_MESSAGES
    return options[zlib.crc32(f"{question.pk}:{x!r}".encode()) % len(options)]


def author_hint(x, wrong_answers, tol):
    """The hint of the first common wrong answer (in author order) that x matches, or None.

    A row matches within the question's own tolerance: the same margin a right answer gets.
    Malformed rows are skipped, never raised on: a bad row must not stop the grading.
    """
    for row in wrong_answers if isinstance(wrong_answers, list) else []:
        if not isinstance(row, dict):
            continue
        value, feedback = row.get("value"), row.get("feedback")
        if not is_number(value) or not isinstance(feedback, str) or not feedback.strip():
            continue
        eps = 1e-9 * max(1, abs(value))
        if abs(x - value) <= tol + eps:
            return feedback.strip()
    return None

