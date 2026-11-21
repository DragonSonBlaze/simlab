"""grade(question, response): score a student's answer. One file per answer type.

Every branch returns exactly {"is_correct": bool, "score": float or None, "feedback": str,
"review_reasons": list}, because the attempts view saves it with Attempt.objects.create(**graded).
review_reasons (guardrails.REVIEW_LABELS) marks the attempt for a teacher; students never see it.
score None means "not graded": no usable key, or the response isn't an answer (blank, not a number,
not an option). The student card shows those apart from a wrong answer (score 0).
"""

import logging

from ..guardrails import GRADING_FAILED
from . import messages
from .algebra import grade_algebra
from .choice import grade_choice
from .numeric import grade_numeric
from .text import grade_text

logger = logging.getLogger(__name__)

GRADERS = {"choice": grade_choice, "numeric": grade_numeric, "text": grade_text, "algebra": grade_algebra}


def grade(question, response):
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
    # Choice, numeric and algebra are decided by code: nothing for a teacher to review.
    return {"review_reasons": [], **result}
