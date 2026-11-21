"""A square root missing or extra: the answer is the key squared, or the key's square root."""

import sympy

from ..compare import constant_ratio

CODE = "root"


def detect(student, key, symbols):
    if constant_ratio(student, key**2, symbols) is not None:
        return {"which": "missing"}  # e.g. L/g where sqrt(L/g) belongs
    if constant_ratio(student, sympy.sqrt(key), symbols) is not None:
        return {"which": "extra"}
    return None
