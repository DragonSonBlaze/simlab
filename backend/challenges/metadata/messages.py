"""Author-facing warnings from the metadata check, in one place so the wording can change together.

They join the Save response's warnings, so they follow the same rules: say what to check, never block.
"""

CALL_FAILED = (
    "The AI check couldn't run for this question ({code}). "
    "The question is saved; the check runs again on the next Save."
)
KEY_DISAGREES = "The AI picked option {number} (“{text}”), not the one you marked. Check your answer key."
ISSUE = "AI check: {issue}"
INJECTION_IN_QUESTION = (
    "The question's text has phrases that look like instructions to the AI ({signals}). "
    "Its suggestions won't be shown to students. Check the wording."
)
MODERATION_HIDDEN = "The moderation check flagged some of the AI's text for this question. It's hidden, and never shown to students."

# Algebra (metadata/algebra.py)
ALGEBRA_KEY_DISAGREES = "The AI's own derivation gives a different answer from your key: check your key."
ALGEBRA_AI_ANSWER_UNREADABLE = (
    "The AI's answer for this question couldn't be read as LaTeX in your symbols, so its check didn't run. "
    "The question is saved; the check runs again on the next Save."
)
ALGEBRA_KEY_NOT_DERIVED = (
    "The AI couldn't derive a reliable answer; add the key yourself. Until then, answers to this question aren't graded."
)
ALGEBRA_AI_KEY = "The answer key was written by the AI: check it."
