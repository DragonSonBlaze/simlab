"""A symbol the key uses is missing from the answer. Two kinds, told apart by code:

- number: a constant c put in for the symbol makes the key equal the answer (g = 19.739/T^2 with
  L = 0.50 put in). "Check the power of L" would be true but confusing; the message says to keep the
  symbol as a symbol.
- absent: no constant explains it; the symbol was dropped along the way (hf - φ, the division by e
  forgotten). The message points at the step where it comes in.

c is found at one sample point and checked at the rest. A c of 0 or ±1 counts as absent: putting in 1
for e, or 0 for φ, is just what leaving it out looks like. Runs first: whatever else is off, a missing
symbol is the thing to fix.
"""

import sympy

from ..compare import close, sample_points, same_values, small

CODE = "missing_symbol"


def replaced_by_number(student, key, symbol, symbols):
    """Is there a constant c (not 0 or ±1) with key(symbol = c) equal to the answer at every sample point?"""
    rest = symbols - {symbol}
    if not small(key):
        return False
    first = sample_points(rest)[0]
    try:
        target = complex(student.evalf(subs=first, n=15))
        candidates = sympy.solve(key.xreplace(first) - sympy.Float(target.real), symbol)
    except Exception:
        return False
    for c in candidates:
        try:
            value = complex(c.evalf())
        except Exception:
            continue
        if abs(value.imag) > 1e-9 or any(close(value.real, x) for x in (0.0, 1.0, -1.0)):
            continue
        if same_values(key.xreplace({symbol: sympy.Float(value.real)}), student, rest):
            return True
    return False


def detect(student, key, symbols):
    missing = sorted(key.free_symbols - student.free_symbols, key=lambda s: s.name)
    if not missing:
        return None
    symbol = missing[0]
    which = "number" if replaced_by_number(student, key, symbol, symbols) else "absent"
    return {"symbol": symbol.name, "which": which}
