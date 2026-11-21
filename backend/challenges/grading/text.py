"""Text answers: the cases code can decide. Everything else goes to the LLM branch."""

from . import messages
from .standardize import standardize
from .text_llm import grade_text_with_llm

MAX_LENGTH = 1500  # characters, after trimming


def references(question):
    """The reference answers: a list of strings, or a single string from older data."""
    answer = question.answer
    if isinstance(answer, str):
        return [answer]
    if isinstance(answer, list):
        return [r for r in answer if isinstance(r, str)]
    return []


def grade_text(question, response):
    text = "" if response is None else str(response)
    standard = standardize(text)
    if not standard:
        return {"is_correct": False, "score": None, "feedback": messages.TEXT_EMPTY}
    if len(text.strip()) > MAX_LENGTH:
        return {"is_correct": False, "score": None, "feedback": messages.TEXT_TOO_LONG.format(limit=f"{MAX_LENGTH:,}")}
    # Exact match only (after standardising case, apostrophes and punctuation). Never fuzzy.
    # A reference that standardises to "" must not match: the empty check above already handled "".
    if any(standardize(r) == standard for r in references(question) if standardize(r)):
        return {"is_correct": True, "score": 1.0, "feedback": messages.TEXT_EXACT_MATCH}
    return grade_text_with_llm(question, text)
