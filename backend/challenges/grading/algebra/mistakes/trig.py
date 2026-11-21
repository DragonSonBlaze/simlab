"""Trig mistakes: sine and cosine swapped, or the small-angle form used the wrong way round."""

import sympy

from ..compare import same_values

CODE = "trig"


def swap_sin_cos(expr):
    swap = sympy.Function("swap_placeholder")
    return expr.replace(sympy.sin, swap).replace(sympy.cos, sympy.sin).replace(swap, sympy.cos)


def small_angle(expr):
    """sin(x) and tan(x) replaced by x: the small-angle approximation."""
    return expr.replace(sympy.sin, lambda arg: arg).replace(sympy.tan, lambda arg: arg)


def detect(student, key, symbols):
    trig = (sympy.sin, sympy.cos, sympy.tan)
    if not (student.has(*trig) or key.has(*trig)):
        return None
    if same_values(swap_sin_cos(student), key, symbols):
        return {"which": "sin_cos_swapped"}
    if same_values(student, small_angle(key), symbols) or same_values(small_angle(student), key, symbols):
        return {"which": "small_angle"}
    return None
