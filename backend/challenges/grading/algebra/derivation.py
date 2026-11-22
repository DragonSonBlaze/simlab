"""Checking the LLM's algebra with SymPy: a worked reference solution, and the line a student went wrong on.

Nothing here trusts the model. A reference solution is used (in feedback) only if every line holds when
its final line holds; a "wrong line" counts as a verified diagnosis only if solving it gives the
student's answer. Both checks evaluate at the same random positive values as the grader (compare.py).
"""

import sympy

from .compare import equivalent, same_values
from .parse import Unreadable, positive, read_relation

MAX_LINES = 8
MAX_OPS_FOR_SOLVE = 40  # sympy.solve on anything bigger could take too long


def resolve(expr, definitions, declared):
    """expr with the unknown and every intermediate replaced, until only declared symbols remain, or None."""
    for _ in range(len(definitions) + 1):
        if expr.free_symbols <= declared:
            return expr
        expr = expr.xreplace(definitions)
    return expr if expr.free_symbols <= declared else None


def steps_hold(steps, unknown, answer, names):
    """Does the chain of relations hold, and end in "unknown = answer"?

    steps: LaTeX lines, each one relation. unknown: the SymPy name of the quantity found (not declared).
    answer: the model's final expression, already read. names: the declared symbols' SymPy names.
    A line may introduce an intermediate (K_{max}); when it stands alone on one side of an earlier line,
    that line defines it. An intermediate nothing defines (the mass in "m a = m g \\sin\\theta") must
    cancel: it gets random values too, so a line holds only if it holds whatever its value. Every other
    line is checked at the sample points after substituting the final line and the definitions.
    """
    if not unknown or unknown in names or not isinstance(steps, list) or not 1 <= len(steps) <= MAX_LINES:
        return False
    declared = {positive(name) for name in names}
    target = positive(unknown)
    try:
        relations = [read_relation(line, set(names)) for line in steps]
    except Unreadable:
        return False
    lhs, rhs = relations[-1]
    if lhs != target or not rhs.free_symbols <= declared or not equivalent(rhs, answer, declared):
        return False

    intermediates = set().union(*(l.free_symbols | r.free_symbols for l, r in relations)) - declared - {target}
    definitions, defining = {target: rhs}, set()
    for index, (left, right) in enumerate(relations[:-1]):
        for alone, other in ((left, right), (right, left)):
            if alone in intermediates and alone not in definitions:
                definitions[alone] = other
                defining.add(index)
                break
    free = declared | (intermediates - set(definitions))  # undefined intermediates must cancel

    for index, (left, right) in enumerate(relations[:-1]):
        if index in defining:
            continue  # true by definition
        left, right = resolve(left, definitions, free), resolve(right, definitions, free)
        if left is None or right is None or not same_values(left, right, free):
            return False
    # A definition must lead somewhere real: each one must resolve.
    return all(resolve(value, definitions, free) is not None for value in definitions.values())


def solves_to(line, unknown, student, names):
    """Does solving the relation `line` for `unknown` give the student's answer? True, False or None (can't tell).

    Only small relations in the declared symbols and the unknown are solved; anything else is None.
    """
    if not line or not unknown:
        return None
    declared = {positive(name) for name in names}
    target = positive(unknown)
    try:
        left, right = read_relation(line, set(names))
    except Unreadable:
        return None
    equation = left - right
    if target not in equation.free_symbols or not equation.free_symbols <= declared | {target}:
        return None
    if sympy.count_ops(equation) > MAX_OPS_FOR_SOLVE:
        return None
    try:
        solutions = sympy.solve(equation, target)
    except Exception:
        return None
    return any(equivalent(solution, student, declared) for solution in solutions if isinstance(solution, sympy.Expr))
