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

    @property
    def graded(self):
        return self.score is not None

    def as_attempt(self):
        """Exactly the three keys the attempts view saves."""
        return {"is_correct": self.is_correct, "score": self.score, "feedback": self.feedback}

    def to_dict(self):
        return asdict(self)
