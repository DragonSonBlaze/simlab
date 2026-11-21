"""Upside down: the answer is (a constant times) one over the key, e.g. sqrt(g/L) for sqrt(L/g)."""

from ..compare import constant_ratio

CODE = "inverted"


def detect(student, key, symbols):
    if not symbols:
        return None  # with no variables, "inverted" and "a constant factor" can't be told apart
    return {} if constant_ratio(student, 1 / key, symbols) is not None else None
