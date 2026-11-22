"""Algebra answers: LaTeX in, decided by SymPy in code. No LLM call.

grade_algebra(question, response), in order:
1. read the key and the student's LaTeX safely (parse.py); anything unreadable is sent back, not graded
2. the same expression? both reduce to the same simplest form, or agree at random values (compare.py)
   -> correct, with no LLM at all
3. else a known mistake, one module each (mistakes/): sign, upside down, a constant factor, a square
   root, one variable's power, trig, two variables swapped, a term off -> its targeted feedback
4. else a general nudge. This is where an LLM could explain the mistake later (FUTURE_SCOPE.md); for
   now it's a fixed message.

The key is `question.answer` (a LaTeX string) and the allowed symbols are `question.symbols` (LaTeX,
e.g. ["L", "T"]). Feedback never shows the key.
"""

from dataclasses import asdict, dataclass, field

from .. import messages
from .compare import equivalent, evaluable
from .mistakes import classify
from .parse import Unreadable, positive, read, symbol_name


@dataclass
class AlgebraGrade:
    path: str  # no_key | unreadable | correct | mistake | unexplained
    is_correct: bool = False
    score: float | None = None
    feedback: str = ""
    method: str = ""  # symbolic | numeric, when correct
    mistake: str = ""  # the mistake module's CODE
    detail: dict = field(default_factory=dict)

    def as_attempt(self):
        return {"is_correct": self.is_correct, "score": self.score, "feedback": self.feedback}

    def to_dict(self):
        return asdict(self)


def allowed_names(question):
    """The declared symbols' SymPy names, or None if any declared symbol isn't one symbol."""
    names = [symbol_name(latex) for latex in question.symbols or []]
    return None if any(n is None for n in names) else names


def grade_algebra(question, response):
    return grade_algebra_detailed(question, response).as_attempt()


def grade_algebra_detailed(question, response):
    names = allowed_names(question)
    if names is None or not isinstance(question.answer, str):
        return AlgebraGrade(path="no_key", feedback=messages.NO_KEY)
    try:
        key = read(question.answer, set(names))
    except Unreadable:
        return AlgebraGrade(path="no_key", feedback=messages.NO_KEY)  # the author's key must read; Save checks it

    try:
        student = read("" if response is None else str(response), set(names))
    except Unreadable as error:
        return AlgebraGrade(path="unreadable", feedback=unreadable_message(error, question), detail={"code": error.code})

    symbols = {positive(name) for name in names}
    if not evaluable(student, symbols):
        # Before any comparison: an answer with no value (e.g. it divides by zero) isn't wrong, it's unreadable (G2).
        return AlgebraGrade(path="unreadable", feedback=messages.ALGEBRA_UNREADABLE["not_finite"], detail={"code": "not_finite"})
    method = equivalent(student, key, symbols)
    if method:
        return AlgebraGrade(path="correct", is_correct=True, score=1.0, feedback=messages.ALGEBRA_CORRECT, method=method)

    code, detail = classify(student, key, symbols)
    if code:
        return AlgebraGrade(
            path="mistake", score=0.0, feedback=mistake_message(code, detail, question), mistake=code, detail=detail
        )
    return AlgebraGrade(path="unexplained", score=0.0, feedback=messages.ALGEBRA_WRONG)


def unreadable_message(error, question):
    if error.code == "unknown_symbols":
        return messages.ALGEBRA_UNKNOWN_SYMBOLS.format(
            unknown=", ".join(error.detail["unknown"]), allowed=", ".join(question.symbols) or "none"
        )
    if error.code == "typed_math":
        # "\pi, \sqrt{…}": how each word is written in LaTeX.
        words = ", ".join("\\sqrt{…}" if w == "sqrt" else "\\" + w for w in error.detail["words"])
        return messages.ALGEBRA_UNREADABLE["typed_math"].format(words=words)
    if error.code == "equation_lhs":
        return messages.ALGEBRA_UNREADABLE["equation_lhs"].format(allowed=", ".join(question.symbols) or "none")
    return messages.ALGEBRA_UNREADABLE[error.code]


def mistake_message(code, detail, question):
    message = messages.ALGEBRA_MISTAKES[code]
    if isinstance(message, dict):  # one module, several kinds (e.g. a root missing or extra)
        message = message[detail["which"]]
    # A symbol is named the way the author declared it (e.g. "\theta"), not by its SymPy name.
    latex_by_name = {symbol_name(latex): latex for latex in question.symbols or []}
    names = detail.get("symbols") or ([detail["symbol"]] if "symbol" in detail else [])
    shown = [latex_by_name.get(name, name) for name in names]
    return message.format(*shown)
