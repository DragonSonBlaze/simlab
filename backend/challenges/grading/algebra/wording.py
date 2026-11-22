"""Checks on the words an LLM writes about an algebra answer, beyond the output guard's rules.

The guard already refuses maths symbols and digits in student text. What it can't see is a formula
spelled out in words ("h times f minus phi, all over e"), which would hand the student the answer.
"""

import re

from . import GREEK, shown

OPERATION_WORDS = [
    "divided by", "over", "times", "multiplied", "minus", "plus", "squared", "square root of",
]
OPERATION = re.compile(r"\b(?:" + "|".join(re.escape(w) for w in OPERATION_WORDS) + r")\b", re.IGNORECASE)
GREEK_NAMES = {glyph: name for name, glyph in GREEK.items() if not name.startswith("var")}


def symbol_words(symbols):
    """How each declared symbol may appear in prose: its shown form, and a Greek letter's name."""
    found = {}
    for latex in symbols or []:
        form = shown(latex)
        names = {form}
        if form in GREEK_NAMES:
            names.add(GREEK_NAMES[form])
        found[form] = names
    return found


def names_symbol(text, names):
    """Does the text name the symbol? Case-sensitive for one Latin letter (L, T, h), else not."""
    for name in names:
        flags = 0 if len(name) == 1 and name.isascii() else re.IGNORECASE
        if re.search(r"(?<![\w])" + re.escape(name) + r"(?![\w])", text, flags):
            return True
    return False


def formula_in_words(text, symbols):
    """True when the text names at least two of the question's symbols and uses two operation words."""
    named = sum(names_symbol(text, names) for names in symbol_words(symbols).values())
    return named >= 2 and len(OPERATION.findall(text)) >= 2
