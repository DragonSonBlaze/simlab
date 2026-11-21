"""Two variables in each other's places: swapping them in the answer gives the key."""

from itertools import combinations

from ..compare import same_values

CODE = "swapped"
MAX_SYMBOLS = 6  # 15 pairs at most


def detect(student, key, symbols):
    if len(symbols) > MAX_SYMBOLS:
        return None
    for a, b in combinations(sorted(symbols, key=lambda s: s.name), 2):
        if same_values(student.xreplace({a: b, b: a}), key, symbols):
            return {"symbols": [a.name, b.name]}
    return None
