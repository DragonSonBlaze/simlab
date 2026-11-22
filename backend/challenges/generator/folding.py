"""How a quote is compared with the card (G14) and how two option texts are compared (G3): the text is folded,
so the typography a model may write differently (curly quotes, dashes, non-breaking spaces, ligatures,
superscripts, zero-width characters, case, spacing) doesn't matter, and the words do."""

import unicodedata

_QUOTES = {ord(c): "'" for c in "‘’‚‛ʼ′´"}
_DOUBLE = {ord(c): '"' for c in "“”„‟«»″"}
_DASHES = {ord(c): "-" for c in "‐‑‒–—―−﹘﹣－"}
TABLE = {**_QUOTES, **_DOUBLE, **_DASHES}
EDGES = " .,;:!?\"'()[]{}"  # stripped from both ends of a quote; "-", "=", "+" and "%" are kept


def fold(text):
    """NFKC, lower case, curly quotes and dashes made plain, invisible characters dropped (format characters
    deleted, control characters turned into spaces), whitespace collapsed to single spaces."""
    text = unicodedata.normalize("NFKC", str(text if text is not None else "")).casefold().translate(TABLE)
    kept = []
    for char in text:
        category = unicodedata.category(char)
        if category == "Cf":
            continue
        kept.append(" " if category == "Cc" else char)
    return " ".join("".join(kept).split())


def fold_quote(text):
    """A quote folded, with the punctuation around it (and a leading or trailing ellipsis) taken off."""
    return fold(text).strip(EDGES)
