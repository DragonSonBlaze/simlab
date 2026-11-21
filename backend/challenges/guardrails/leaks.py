"""Does model-written text copy what must stay hidden? Compared by runs of words, after standardising.

A whole pasted reference is easy to catch; the risk is part of one ("tell me the model answer"). So
any run of LEAK_RUN consecutive words shared with a source counts as a copy.
"""

LEAK_RUN = 6  # words. Shorter runs ("the period of the") are too common in honest feedback.


def runs(text, length):
    # Imported here, not at the top: the grading package imports the guardrails, so a top-level
    # import would make the two packages need each other while they're still loading.
    from ..grading.standardize import standardize

    words = standardize(text).split()
    return {tuple(words[i : i + length]) for i in range(len(words) - length + 1)}


def copies_from(text, sources, run=LEAK_RUN):
    """True if the text repeats `run` consecutive words of any source."""
    found = runs(text, run)
    return bool(found) and any(found & runs(source, run) for source in sources)
