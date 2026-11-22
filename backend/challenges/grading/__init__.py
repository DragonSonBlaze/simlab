"""grade(question, response): score a student's answer. One file per answer type.

Every branch returns exactly {"is_correct": bool, "score": float or None, "feedback": str,
"review_reasons": list, "injection_signals": list}, because the attempts view saves it with
Attempt.objects.create(**graded). review_reasons (guardrails.REVIEW_LABELS) marks the attempt for a
teacher, and injection_signals keeps the screen's phrases; students never see either.
score None means "not graded": no usable key, or the response isn't an answer (blank, not a number,
not an option). The student card shows those apart from a wrong answer (score 0).
"""

import json
import logging

from ..guardrails import GRADING_FAILED, INJECTION_SUSPECTED
from ..guardrails.injection import screen
from . import messages
from .algebra import grade_algebra
from .choice import grade_choice
from .numeric import grade_numeric
from .text import grade_text

logger = logging.getLogger(__name__)

GRADERS = {"choice": grade_choice, "numeric": grade_numeric, "text": grade_text, "algebra": grade_algebra}


def grade(question, response):
    """The one entry point for every answer type. Every response is screened for prompt injection first.

    The screen never blocks and never changes the grade: a hit only adds injection_suspected to the
    review reasons (once, even if the text grader adds it too) and keeps the phrases, so the teacher
    sees it on the Review page. Anything can call the API, so a choice or numeric response may be any
    string; a non-string response is screened as its JSON.
    """
    signals = screen(response if isinstance(response, str) else json.dumps(response, ensure_ascii=False))
    return with_screen(grade_unscreened(question, response), signals)


def with_screen(result, signals):
    reasons = list(result.get("review_reasons") or [])
    if signals and INJECTION_SUSPECTED not in reasons:
        reasons.insert(0, INJECTION_SUSPECTED)
    return {**result, "review_reasons": reasons, "injection_signals": signals}


def grade_unscreened(question, response):
    grader = GRADERS.get(question.answer_type)
    if grader is None:  # e.g. the starter's placeholder question, whose answer_type is ""
        return {"is_correct": False, "score": None, "feedback": messages.NO_KEY, "review_reasons": []}
    try:
        result = grader(question, response)
    except NotImplementedError:
        raise  # the LLM text branch isn't built yet; the view saves the answer as "not implemented"
    except Exception:
        # A grading bug must never become a 500 for the student: log it and save the answer ungraded.
        logger.exception("Grading failed for question %s", question.pk)
        return {"is_correct": False, "score": None, "feedback": messages.NOT_GRADED, "review_reasons": [GRADING_FAILED]}
    # Choice, numeric and algebra are decided by code: nothing for a teacher to review but the screen's hit.
    return {"review_reasons": [], **result}
