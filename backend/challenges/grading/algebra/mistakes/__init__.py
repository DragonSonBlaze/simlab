"""Known mistakes, one module each, tried in order on a wrong answer before any LLM is involved.

Each module has CODE and detect(student, key, symbols) -> None, or a dict of details for the message
(e.g. which symbol's power is off). The first match names the mistake; the feedback is the module's
message in grading/messages.py, which never shows the key. The order matters. A missing symbol comes
first: whatever else is off, a number put in for a symbol is the thing to fix. A sign error is also a
constant factor (-1), so sign comes first. Swapped comes before inverted: when both fit (L/T for T/L),
"these two are in each other's places" is the more precise hint (gap G4); a pure inversion like
T^2/(4π^2 L) still reports "inverted", because swapping L and T doesn't produce it.
"""

from . import constant_factor, inverted, missing_symbol, power, root, sign, swapped, terms, trig

DETECTORS = [missing_symbol, sign, swapped, inverted, constant_factor, root, power, trig, terms]

# What kind of mistake each one is, for the teacher and the eval (gap G8). Assigned by code, never by an LLM:
# a slip: the physics is right, the algebra slipped; procedural: a rearranging step went wrong;
# conceptual: the answer depends on a variable the wrong way.
CLASSES = {
    "sign": "slip",
    "constant_factor": "slip",
    "terms": "slip",
    "missing_symbol": "procedural",
    "inverted": "procedural",
    "root": "procedural",
    "swapped": "procedural",
    "trig": "procedural",
    "power": "conceptual",
}


def classify(student, key, symbols):
    """(code, details) of the first mistake that explains the answer, or (None, {})."""
    for module in DETECTORS:
        try:
            found = module.detect(student, key, symbols)
        except Exception:
            found = None  # a detector that can't decide doesn't decide
        if found is not None:
            return module.CODE, {**found, "class": CLASSES[module.CODE]}
    return None, {}
