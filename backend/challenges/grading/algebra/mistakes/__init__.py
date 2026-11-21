"""Known mistakes, one module each, tried in order on a wrong answer before any LLM is involved.

Each module has CODE and detect(student, key, symbols) -> None, or a dict of details for the message
(e.g. which symbol's power is off). The first match names the mistake; the feedback is the module's
message in grading/messages.py, which never shows the key. The order matters: a sign error is also a
constant factor (-1), so sign comes first.
"""

from . import constant_factor, inverted, power, root, sign, swapped, terms, trig

DETECTORS = [sign, inverted, constant_factor, root, power, trig, swapped, terms]


def classify(student, key, symbols):
    """(code, details) of the first mistake that explains the answer, or (None, {})."""
    for module in DETECTORS:
        try:
            found = module.detect(student, key, symbols)
        except Exception:
            found = None  # a detector that can't decide doesn't decide
        if found is not None:
            return module.CODE, found
    return None, {}
