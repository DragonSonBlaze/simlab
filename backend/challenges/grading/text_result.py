"""One text grade with everything the eval needs. Students only ever see as_attempt()."""

from dataclasses import asdict, dataclass, field


@dataclass
class TextGrade:
    path: str                       # empty | too_long | no_key | exact_match | cache | llm | failed
    is_correct: bool = False
    score: float | None = None      # 0..1; None = not graded
    feedback: str = ""
    credits: list = field(default_factory=list)          # one per point, in order: met | partly | missing | wrong
    evidence: list = field(default_factory=list)         # one quote per point, "" when none
    diagnosis: dict = field(default_factory=dict)        # {type, point, misconception_id, step_from, step_to}
    diagnosis_source: str = ""      # "llm" (the model's, checked) | "code" (rebuilt from the credits) | ""
    feedback_source: str = ""       # fixed | misconception | llm | hint | fallback
    quote_failures: list = field(default_factory=list)   # ids of points downgraded because their quote wasn't found
    error: str = ""                 # the LLMError code when path == "failed"
    # Guardrails (challenges/guardrails/): what the injection screen and the moderation check found.
    review_reasons: list = field(default_factory=list)   # why a teacher should look (guardrails.REVIEW_LABELS)
    injection_signals: list = field(default_factory=list)  # injection.screen() names found in the answer
    moderation: dict = field(default_factory=dict)       # {"input": bool, "output": bool}; None = couldn't run
    output_problems: dict = field(default_factory=dict)  # {"right": [...], "next": [...]}: the output guard's codes

    @property
    def graded(self):
        return self.score is not None

    def as_attempt(self):
        """Exactly the keys the attempts view saves (see grading/__init__.py)."""
        return {"is_correct": self.is_correct, "score": self.score, "feedback": self.feedback, "review_reasons": self.review_reasons}

    def to_dict(self):
        return asdict(self)
