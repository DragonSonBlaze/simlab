"""Text answers: the cases code can decide, then one LLM call for everything else."""

from . import messages
from .standardize import standardize
from .text_llm import code_diagnosis, grade_text_with_llm, score_prefix
from .text_points import points_for, references  # references moved; still importable from here
from .text_result import TextGrade

MAX_LENGTH = 1500  # characters, after trimming


def grade_text(question, response):
    return grade_text_detailed(question, response).as_attempt()


def grade_text_detailed(question, response, *, skip_exact_match=False, use_cache=True,
                        model=None, prompt=None, eval_run=None, hidden=None):
    """The full grade. The eval calls this directly: skip_exact_match for reference cases,
    use_cache=False, its own prompt/model, eval_run for the LLMCall rows, hidden for hidden values."""
    text = "" if response is None else str(response)
    standard = standardize(text)
    if not standard:
        return TextGrade(path="empty", feedback=messages.TEXT_EMPTY, feedback_source="fixed")
    if len(text.strip()) > MAX_LENGTH:
        return TextGrade(
            path="too_long", feedback=messages.TEXT_TOO_LONG.format(limit=f"{MAX_LENGTH:,}"), feedback_source="fixed"
        )
    points = points_for(question)
    if not points:
        return TextGrade(path="no_key", feedback=messages.NO_KEY, feedback_source="fixed")
    # Exact match only (after standardising case, apostrophes and punctuation). Never fuzzy.
    # A reference that standardises to "" must not match: the empty check above already handled "".
    if not skip_exact_match and any(standardize(r) == standard for r in references(question) if standardize(r)):
        return TextGrade(
            path="exact_match",
            is_correct=True,
            score=1.0,
            feedback=score_prefix(1.0) + messages.TEXT_EXACT_MATCH,
            credits=["met"] * len(points),
            evidence=[""] * len(points),
            diagnosis=code_diagnosis(["met"] * len(points)),
            diagnosis_source="code",
            feedback_source="fixed",
        )
    return grade_text_with_llm(
        question, text, points, use_cache=use_cache, model=model, prompt=prompt, eval_run=eval_run, hidden=hidden
    )
