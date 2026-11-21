"""Numeric answers, all decided by code, checked in this order:
correct -> the author's common wrong answers -> close -> a generic known mistake -> wrong.
A specific diagnosis from the author beats "close" and the generic table, so it comes first.

The feedback never contains the key or the tolerance, and never says "too high" or "too low":
students can resubmit freely, so a direction would let them binary-search the answer without the sim.
"""

import math

from . import messages

# A known mistake: would the answer be right if the student had made it? (factors, message name)
# Checked in this order; the first match wins.
MISTAKES = [
    ([-1], "MISTAKE_SIGN"),  # the right size, the wrong sign
    ([10, 1 / 10], "MISTAKE_TEN"),  # timed 10 swings and didn't divide (or divided twice)
    ([100, 1 / 100, 1000, 1 / 1000], "MISTAKE_UNIT"),  # cm vs m, mV vs V
    ([2, 1 / 2], "MISTAKE_HALF"),  # half a cycle vs a full one
    ([2 * math.pi, 1 / (2 * math.pi)], "MISTAKE_TWO_PI"),  # cycles vs radians
    ([180 / math.pi, math.pi / 180], "MISTAKE_DEGREES"),  # degrees vs radians
]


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
    mistake = find_mistake(x, key, tol, eps, question.unit)
    return {"is_correct": False, "score": 0.0, "feedback": mistake or messages.NUMERIC_WRONG}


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


def find_mistake(x, key, tol, eps, unit):
    """The hint for the first known mistake that explains x, or None."""
    if key == 0:
        return None  # every factor times 0 is 0: the checks would mean nothing
    for factors, name in MISTAKES:
        for s in factors:
            if abs(x - s * key) <= abs(s) * tol + eps:
                return mistake_message(name, s, unit)
    return None


def mistake_message(name, factor, unit):
    if name == "MISTAKE_UNIT":
        shown = round(max(abs(factor), 1 / abs(factor)))  # 100 or 1000, never 0.01
        return messages.with_unit(messages.MISTAKE_UNIT, unit, factor=shown)
    return getattr(messages, name)
