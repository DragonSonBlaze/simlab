"""One way to standardise text for comparing, used for student answers AND reference answers.

Only for comparing: never shown to anyone. Never fuzzy: two texts match only if they standardise
to exactly the same string.
"""

import re

APOSTROPHES = re.compile(r"['’‘]")
NON_WORD = re.compile(r"[^\w\s]")
WHITESPACE = re.compile(r"\s+")


def standardize(text):
    text = "" if text is None else str(text)
    text = text.lower()
    # Deleted, not spaced: "doesn't", "doesn’t" and "doesnt" all become "doesnt".
    text = APOSTROPHES.sub("", text)
    # Every other symbol splits words: "mass-cancels" -> "mass cancels"; also drops quotes and √.
    text = NON_WORD.sub(" ", text)
    return WHITESPACE.sub(" ", text).strip()
