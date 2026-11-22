# Every sentence a student sees, in one place so the wording can be reviewed and changed together.
# Drafted with Claude to my feedback rules: never the key, never a direction ("too high"), always a next step.
# Every template passes the same output guard as LLM text (tests_output_guard.py). Placeholders: {unit}, {limit}.

NO_KEY = "Your answer is saved. This question can't be checked automatically yet."
NOT_GRADED = "Your answer is saved, but it couldn't be checked right now. Please submit it again in a moment."

CHOICE_INVALID = "Pick one of the options, then submit."
CHOICE_RIGHT_FALLBACK = "Correct. That's what the simulation shows."
CHOICE_WRONG_FALLBACK = "Not quite. Try it in the simulation and watch what changes, then choose again."

NUMERIC_INVALID = "Enter your answer as a plain number, in {unit}."
NUMERIC_CORRECT = "Correct: your value is within the accepted range for this measurement. A careful set-up and reading pay off."
NUMERIC_CLOSE = "Close, but just outside the accepted range. Re-check the set-up and measure again more carefully."
# A wrong numeric answer that no common wrong answer explains gets one of these (picked in numeric.py).
# Polite and generic on purpose: specific hints come only from the author's common wrong answers.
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
# Starts every graded text answer's feedback. {score} is like "8.3" or "10".
TEXT_SCORE_PREFIX = "{score}/10. "
# The nudge when nothing more specific is usable (no stored feedback, no usable model sentence, no hint).
TEXT_FALLBACK = "Check your explanation against what you saw in the simulation: which key idea is still missing or unclear?"

# --- Algebra (LaTeX answers, checked by SymPy).
# None of them shows the key: they name the kind of mistake, never the fix.
ALGEBRA_CORRECT = "Correct: your expression is equivalent to the expected one."
ALGEBRA_WRONG = "Not quite. Check your working step by step."
ALGEBRA_UNKNOWN_SYMBOLS = "Your answer uses {unknown}, which this question doesn't. Use only: {allowed}."
ALGEBRA_UNREADABLE = {
    "empty": "Write your answer in LaTeX, then submit.",
    "unreadable": "This couldn't be read as a math expression. Check it in the preview, then submit again.",
    "too_big": "This is longer than the checker accepts. Submit only your final expression.",
    "equation": "Write your answer as one expression, or with a single symbol on the left of the equals sign.",
    "typed_math": "Write these with a backslash: {words}.",
    "not_finite": "This expression can't be evaluated (for example, it divides by zero).",
    "equation_lhs": "Put the quantity you're finding on the left of the equals sign, and use only these on the right: {allowed}.",
    "derivation": (
        "Submit only your final expression, on one line. Your working isn't checked here; "
        "if you boxed your answer, paste only what's inside the box."
    ),
    "words_or_units": "Leave out words and units: submit only the expression.",
}
ALGEBRA_MISTAKES = {
    "missing_symbol": {
        "number": "Your answer has no {0} in it. Keep the symbols as symbols: don't put in numbers.",
        "absent": "Your answer has no {0} in it. Check the step where {0} comes in.",
    },
    "sign": "Close: your expression has the right form but the opposite sign. Check the signs.",
    "inverted": "Your expression is upside down: check what belongs in the numerator and what in the denominator.",
    "constant_factor": "The way your answer depends on the variables is right. Check a constant factor.",
    "root": {
        "missing": "Check your square roots: one seems to be missing.",
        "extra": "Check your square roots: there seems to be one too many.",
    },
    "power": "Check the power of {0}.",
    "trig": {
        "sin_cos_swapped": "Check which trig function you used: sine and cosine may be the wrong way round.",
        "small_angle": "Check whether this question wants the exact trig function or the small-angle form.",
    },
    "swapped": "Two of your variables seem to be in each other's places: check {0} and {1}.",
    "terms": {
        "constant_term": "Your expression is off by a constant term. Check each term.",
        "one_term": "One term is missing, extra or wrong. Check each term.",
    },
}

# The version used when the question has no unit (e.g. a count), so no "in ." is left behind.
NUMERIC_INVALID_NO_UNIT = "Enter your answer as a plain number."

NO_UNIT_VERSION = {NUMERIC_INVALID: NUMERIC_INVALID_NO_UNIT}


def with_unit(message, unit, **values):
    """Fill a message that names {unit}; when the unit is blank, use its unit-less version."""
    unit = (unit or "").strip()
    if not unit:
        message = NO_UNIT_VERSION[message]
    return message.format(unit=unit, **values)
