"""A term off: the answer differs from the key by a constant, or by one single term."""

import sympy

from ..compare import constant_difference, small

CODE = "terms"


def detect(student, key, symbols):
    if constant_difference(student, key, symbols) is not None:
        return {"which": "constant_term"}
    if small(student, key):
        difference = sympy.expand(sympy.simplify(student - key))
        if difference != 0 and not isinstance(difference, sympy.Add):
            return {"which": "one_term"}
    return None
