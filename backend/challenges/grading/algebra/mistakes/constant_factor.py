"""Right dependence on the variables, wrong constant: e.g. a missing 2π, or a factor of 2."""

from ..compare import close, constant_ratio

CODE = "constant_factor"


def detect(student, key, symbols):
    ratio = constant_ratio(student, key, symbols)
    if ratio is None or close(ratio, 1) or close(ratio, -1):
        return None  # 1 is correct; -1 is the sign module's
    return {"ratio": ratio}  # for the teacher and the eval; the student isn't told the factor
