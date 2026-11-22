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
