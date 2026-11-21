"""Multiple choice: decided by code, feedback written by the author per option."""

from . import messages


def is_index(value, choices):
    # bool is a subclass of int in Python, so True would otherwise count as option 1.
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < len(choices)


def grade_choice(question, response):
    choices = question.choices or []
    if not is_index(question.answer, choices):
        return {"is_correct": False, "score": None, "feedback": messages.NO_KEY}
    # The card sends the option's index as a number; anything else isn't an option.
    if not is_index(response, choices):
        return {"is_correct": False, "score": None, "feedback": messages.CHOICE_INVALID}

    is_correct = response == question.answer
    feedback = option_feedback(question, response)
    if not feedback:
        feedback = messages.CHOICE_RIGHT_FALLBACK if is_correct else messages.CHOICE_WRONG_FALLBACK
    # No partial credit: an option is right or it isn't.
    return {"is_correct": is_correct, "score": 1.0 if is_correct else 0.0, "feedback": feedback}


def option_feedback(question, index):
    """The author's feedback for this option, or "" when it's missing or blank."""
    feedback = question.choice_feedback or []
    text = feedback[index] if index < len(feedback) else ""
    return text.strip() if isinstance(text, str) else ""
