"""Multiple choice: decided by code, 0 LLM calls. Feedback, in this order:

1. the author's feedback for the option picked
2. else the metadata's suggested feedback, made by the LLM on Save, only if it passed the code checks
   and the model's own blind pick agreed with the author's key
3. else a general message that never names the right option
"""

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
    feedback = option_feedback(question, response) or ai_feedback(question, response)
    if not feedback:
        feedback = messages.CHOICE_RIGHT_FALLBACK if is_correct else messages.CHOICE_WRONG_FALLBACK
    # No partial credit: an option is right or it isn't.
    return {"is_correct": is_correct, "score": 1.0 if is_correct else 0.0, "feedback": feedback}


def option_feedback(question, index):
    """The author's feedback for this option, or "" when it's missing or blank."""
    feedback = question.choice_feedback or []
    text = feedback[index] if index < len(feedback) else ""
    return text.strip() if isinstance(text, str) else ""


def ai_feedback(question, index):
    """The metadata's checked suggestion for this option, or "" when it mustn't be shown."""
    metadata = question.metadata if isinstance(question.metadata, dict) else {}
    data = metadata.get("data") if isinstance(metadata.get("data"), dict) else {}
    if metadata.get("status") != "ok" or data.get("agrees") is not True:
        return ""  # no metadata, a failed call, or the model disagreed with the key
    if data.get("model_pick") != question.answer:
        return ""  # defensive: "agrees" should already say this
    options = data.get("options") or []
    option = options[index] if index < len(options) and isinstance(options[index], dict) else {}
    text = option.get("suggested_feedback")
    if option.get("usable") is not True or not isinstance(text, str):
        return ""
    return text.strip()
