"""Guardrails around every LLM task: what goes in, what comes out, and what a teacher must see.

The model has no tools and no write access, but its output is the product: feedback, hints and
metadata that students read. So every pipeline (text grading and question metadata today; algebra
plugs in the same way) uses the same three checks, and code decides what happens:

- injection.screen(text): instruction-like phrases in untrusted text (a student's answer, a question's
  text). Never a block: a student may innocently match one. It marks the attempt for review.
- leaks.copies_from(text, sources): model text that repeats a run of words from what must stay hidden
  (a reference answer, a rubric point). Such text is dropped.
- moderation_flags(texts): OpenAI's moderation check. None means it couldn't run, and callers fail
  closed: unchecked model text never reaches a student.

The REVIEW_* reasons are what a teacher sees on the Review page (review_views.py).
"""

from ..llm import LLMError, moderate

# Why an attempt needs a teacher's review. Stored on Attempt.review_reasons; labels shown to the teacher.
INJECTION_SUSPECTED = "injection_suspected"
INPUT_FLAGGED = "input_flagged"
MODERATION_UNAVAILABLE = "moderation_unavailable"
GRADING_FAILED = "grading_failed"

REVIEW_LABELS = {
    INJECTION_SUSPECTED: "The answer contains phrases that look like instructions to the grader.",
    INPUT_FLAGGED: "The moderation check flagged the student's answer.",
    MODERATION_UNAVAILABLE: "The moderation check couldn't run, so the answer wasn't checked.",
    GRADING_FAILED: "The answer couldn't be graded, so it was saved without a score.",
}


def moderation_flags(texts, *, challenge=None, eval_run=None):
    """One moderation request for all the texts: a flag per text, or None when the check couldn't run."""
    try:
        return moderate(texts, challenge=challenge, eval_run=eval_run)
    except LLMError:
        return None
