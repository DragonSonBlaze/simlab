"""A symbol the key uses is missing from the answer, usually because a number was put in for it
(g = 19.739/T^2 with L = 0.50 put in). "Check the power of L" would be true but confusing, so this runs
first and says to keep the symbol as a symbol."""

CODE = "missing_symbol"


def detect(student, key, symbols):
    missing = sorted(s.name for s in key.free_symbols - student.free_symbols)
    return {"symbol": missing[0]} if missing else None
