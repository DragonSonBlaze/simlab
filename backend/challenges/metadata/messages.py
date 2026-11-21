"""Author-facing warnings from the metadata check. DRAFT wording: Max rewrites these.

They join the Save response's warnings, so they follow the same rules: say what to check, never block.
"""

CALL_FAILED = (
    "The AI check couldn't run for this question ({code}). "
    "The question is saved; the check runs again on the next Save."
)
KEY_DISAGREES = "The AI picked option {number} (“{text}”), not the one you marked. Check your answer key."
ISSUE = "AI check: {issue}"
