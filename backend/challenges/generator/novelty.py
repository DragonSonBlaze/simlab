"""G12's measure: how alike two questions are, on their words.

Word by word (lower case, punctuation dropped), the share of words two prompts have in common, in order
(difflib's ratio): 1.0 is the same prompt, 0.0 nothing shared. It measures the text, not the idea: a question
that copies an example's idea in new words passes, and the blind review and the author catch that.
"""

import re
from difflib import SequenceMatcher

# Decision D7: set from the examples, so that no two of the 15 examples trip it. The closest pair of example
# prompts is about 0.41 (tests_gate.py recomputes this); a prompt with one word changed scores above 0.9.
THRESHOLD = 0.7


def words(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def similarity(a, b):
    first, second = words(a), words(b)
    if not first or not second:
        return 0.0
    return SequenceMatcher(None, first, second, autojunk=False).ratio()
