"""One variable's power is off: the answer is the key times s^k (and maybe a constant), e.g. L^2 for L."""

from ..compare import constant_ratio

CODE = "power"
POWERS = [1, -1, 2, -2, 3, -3, 0.5, -0.5]


def detect(student, key, symbols):
    for symbol in sorted(symbols, key=lambda s: s.name):
        for k in POWERS:
            if constant_ratio(student, key * symbol**k, symbols) is not None:
                return {"symbol": symbol.name, "off_by": k}
    return None
