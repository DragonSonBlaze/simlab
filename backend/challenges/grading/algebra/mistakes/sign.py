"""A sign error: the answer is the key with the opposite sign."""

from ..compare import same_values

CODE = "sign"


def detect(student, key, symbols):
    return {} if same_values(student, -key, symbols) else None
