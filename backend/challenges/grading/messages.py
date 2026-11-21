# Every sentence a student sees. DRAFT wording (Claude, following the rules in the grading brief §5); Max rewrites these in his own words. Placeholders: {unit}, {limit}, {factor}.

NO_KEY = "Your answer is saved. This question can't be checked automatically yet."
NOT_GRADED = "Your answer is saved, but it couldn't be checked right now. Please submit it again in a moment."

CHOICE_INVALID = "Pick one of the options, then submit."
CHOICE_RIGHT_FALLBACK = "Correct. That's what the simulation shows."
CHOICE_WRONG_FALLBACK = "Not quite. Try it in the simulation and watch what changes, then choose again."

NUMERIC_INVALID = "Enter your answer as a plain number, in {unit}."
NUMERIC_CORRECT = "Correct: your value is within the accepted range for this measurement. A careful set-up and reading pay off."
NUMERIC_CLOSE = "Close, but just outside the accepted range. Re-check the set-up and measure again more carefully."
NUMERIC_WRONG = "That isn't what this set-up gives. Check each set-up step in the simulation, then measure again."

MISTAKE_SIGN = "The size looks right, but the sign doesn't. Check the direction or sign of the quantity."
MISTAKE_TEN = "Your answer is off by a factor of 10. If you timed several swings or cycles, did you divide by how many you timed?"
MISTAKE_UNIT = "Your answer is off by a factor of {factor}. Check that it's in {unit}, the unit the question asks for."
MISTAKE_HALF = "Your answer is off by a factor of 2. Check what one full period or cycle is: there and back, not just one way."
MISTAKE_TWO_PI = "Your answer is off by a factor of 2π. Check whether cycles and radians got mixed up."
MISTAKE_DEGREES = "Your answer looks like it's in the wrong angle unit. Check degrees versus radians."

TEXT_EMPTY = "Write your explanation, then submit."
TEXT_TOO_LONG = "Your explanation is too long. Keep it under {limit} characters and focus on the key idea."
TEXT_EXACT_MATCH = "Correct: your explanation covers every key point."

# The versions used when the question has no unit (e.g. a count), so no "in ." is left behind.
NUMERIC_INVALID_NO_UNIT = "Enter your answer as a plain number."
MISTAKE_UNIT_NO_UNIT = "Your answer is off by a factor of {factor}. Check the unit the question asks for."

NO_UNIT_VERSION = {NUMERIC_INVALID: NUMERIC_INVALID_NO_UNIT, MISTAKE_UNIT: MISTAKE_UNIT_NO_UNIT}


def with_unit(message, unit, **values):
    """Fill a message that names {unit}; when the unit is blank, use its unit-less version."""
    unit = (unit or "").strip()
    if not unit:
        message = NO_UNIT_VERSION[message]
    return message.format(unit=unit, **values)
