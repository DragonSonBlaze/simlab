# Every sentence a student sees. DRAFT wording (Claude, following the rules in the grading brief §5); Max rewrites these in his own words. Placeholders: {unit}, {limit}.

NO_KEY = "Your answer is saved. This question can't be checked automatically yet."
NOT_GRADED = "Your answer is saved, but it couldn't be checked right now. Please submit it again in a moment."

CHOICE_INVALID = "Pick one of the options, then submit."
CHOICE_RIGHT_FALLBACK = "Correct. That's what the simulation shows."
CHOICE_WRONG_FALLBACK = "Not quite. Try it in the simulation and watch what changes, then choose again."

NUMERIC_INVALID = "Enter your answer as a plain number, in {unit}."
NUMERIC_CORRECT = "Correct: your value is within the accepted range for this measurement. A careful set-up and reading pay off."
NUMERIC_CLOSE = "Close, but just outside the accepted range. Re-check the set-up and measure again more carefully."
# A wrong numeric answer that no common wrong answer explains gets one of these (picked in numeric.py).
# DRAFT wording, like the rest of this file: Max asked for polite, generic messages.
NUMERIC_WRONG_MESSAGES = (
    "Not quite. Please check the values you set in the simulation and try again.",
    "That's not the expected value yet. Go through the set-up steps once more, then measure again.",
    "Thanks for trying. Please double-check the numbers you used, including their units, and give it another go.",
    "Not the value we're looking for. Take another careful reading in the simulation and submit again.",
    "Good effort, but that's not it yet. Re-check each set-up step and the quantity the question asks for, then try again.",
)

TEXT_EMPTY = "Write your explanation, then submit."
TEXT_TOO_LONG = "Your explanation is too long. Keep it under {limit} characters and focus on the key idea."
TEXT_EXACT_MATCH = "Correct: your explanation covers every key point."
# DRAFT, like the rest of this file: Max rewrites these two.
# Starts every graded text answer's feedback. {score} is like "8.3" or "10".
TEXT_SCORE_PREFIX = "{score}/10. "
# The nudge when nothing more specific is usable (no stored feedback, no usable model sentence, no hint).
TEXT_FALLBACK = "Check your explanation against what you saw in the simulation: which key idea is still missing or unclear?"

# The version used when the question has no unit (e.g. a count), so no "in ." is left behind.
NUMERIC_INVALID_NO_UNIT = "Enter your answer as a plain number."

NO_UNIT_VERSION = {NUMERIC_INVALID: NUMERIC_INVALID_NO_UNIT}


def with_unit(message, unit, **values):
    """Fill a message that names {unit}; when the unit is blank, use its unit-less version."""
    unit = (unit or "").strip()
    if not unit:
        message = NO_UNIT_VERSION[message]
    return message.format(unit=unit, **values)
