"""Are two expressions the same? Symbolically when they're small, and always by evaluating them.

Two ways, either is enough:
1. symbolic: simplify(student - key) is 0, i.e. both reduce to the same simplest form. Only for small
   expressions, because simplify() can take a long time on big ones.
2. numeric: both give the same value at several random positive values of the symbols (the way
   WeBWorK compares formulas). Fast, and needs no simplify().
The same numeric helpers let the mistake modules ask "is the answer the key times a constant?" etc.
"""

import random

import sympy

POINTS = 8
MIN_VALID = 4           # points where both sides evaluate to a real number
RELATIVE_TOLERANCE = 1e-8
MAX_OPS_FOR_SIMPLIFY = 40
SEED = 20261122         # fixed, so the same answer always gets the same result


def sample_points(symbols, count=POINTS):
    """`count` assignments of random positive values to the symbols, the same every time."""
    rng = random.Random(SEED)
    symbols = sorted(symbols, key=lambda s: s.name)
    return [{s: sympy.Float(rng.uniform(0.5, 2.5)) for s in symbols} for _ in range(count)]


def values(expr, points):
    """The expression's real value at each point; None where it's undefined, infinite or complex."""
    found = []
    for point in points:
        try:
            value = complex(expr.evalf(subs=point, n=15))
        except Exception:
            found.append(None)
            continue
        finite = value.real == value.real and abs(value.real) != float("inf")
        real = abs(value.imag) <= 1e-9 * max(1.0, abs(value.real))
        found.append(value.real if finite and real else None)
    return found


def close(a, b):
    return abs(a - b) <= RELATIVE_TOLERANCE * max(1.0, abs(a), abs(b))


def pairs(a, b, symbols):
    points = sample_points(symbols)
    return [(x, y) for x, y in zip(values(a, points), values(b, points)) if x is not None and y is not None]


def evaluable(expr, symbols):
    """Is the expression a finite real number at most of the sample points? \frac{1}{0} isn't."""
    return sum(v is not None for v in values(expr, sample_points(symbols))) >= MIN_VALID


def same_values(a, b, symbols):
    found = pairs(a, b, symbols)
    return len(found) >= MIN_VALID and all(close(x, y) for x, y in found)


def constant_ratio(a, b, symbols):
    """The constant c with a = c·b at every point, or None if a/b isn't constant."""
    found = [(x, y) for x, y in pairs(a, b, symbols) if abs(y) > 1e-12]
    if len(found) < MIN_VALID:
        return None
    ratios = [x / y for x, y in found]
    return ratios[0] if all(close(r, ratios[0]) for r in ratios) else None


def constant_difference(a, b, symbols):
    """The constant d with a = b + d at every point, or None."""
    found = pairs(a, b, symbols)
    if len(found) < MIN_VALID:
        return None
    differences = [x - y for x, y in found]
    return differences[0] if all(close(d, differences[0]) for d in differences) else None


def small(*exprs):
    return all(sympy.count_ops(e) <= MAX_OPS_FOR_SIMPLIFY for e in exprs)


def equivalent(a, b, symbols):
    """'symbolic' or 'numeric' when a and b are the same expression, else None."""
    if small(a, b):
        try:
            if sympy.simplify(a - b) == 0:
                return "symbolic"
        except Exception:
            pass  # fall back to the numeric check
    return "numeric" if same_values(a, b, symbols) else None
