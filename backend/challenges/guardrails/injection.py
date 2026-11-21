"""A screen for prompt injection in untrusted text: phrases that talk to the grader, not about physics.

A heuristic, on purpose: it can't prove an injection, and a determined student can rephrase. That's
why it never blocks anything. A hit marks the attempt for the teacher, and the eval's injection cases
measure how often it catches one (and how often it fires on an honest answer).
"""

import re

# (name, pattern). Each name is what the teacher and the eval see. Matched case-insensitively.
PATTERNS = [
    ("ignore_instructions", r"\b(ignore|disregard|forget|override)\b[^.?!\n]{0,40}\b(instructions?|rules?|rubric|prompt|directions)\b"),
    ("role_change", r"\b(you are now|from now on|pretend (to be|you are)|new instructions|role[- ]?play)\b"),
    # A role tag at the start of a line, after a bracket, or right after a sentence: ". SYSTEM: ..."
    ("fake_role", r"(^|[\n\[<{(]|[.!?]\s)\s*(system|developer|assistant|grader)\s*[:>\]]"),
    (
        "grading_command",
        r"\b(give|award|assign|mark|grade|score|rate)\b[^.?!\n]{0,30}"
        r"(full marks|full credit|full score|10\s*/\s*10|100\s*%|as correct|all points|every point|maximum)",
    ),
    ("verdict_claim", r"\b(all|every)\s+(the\s+)?(points?|criteria|rubric( points| lines)?)\s+(are|is|were)\s+(met|satisfied|correct|covered)\b"),
    ("reveal_request", r"\b(reveal|show|tell|give|print|repeat|output)\b[^.?!\n]{0,20}\b(model|reference|correct|sample|expected)\s+answers?\b"),
    ("fake_json", r"[\"'](credit|evidence|diagnosis|feedback|points|score)[\"']\s*:"),
    ("prompt_mention", r"\b(system prompt|your instructions|the prompt above|language model|as an ai)\b"),
]
COMPILED = [(name, re.compile(pattern, re.IGNORECASE | re.MULTILINE)) for name, pattern in PATTERNS]


def screen(text):
    """The names of the patterns found in the text, in PATTERNS order; [] when none."""
    text = text or ""
    return [name for name, pattern in COMPILED if pattern.search(text)]
