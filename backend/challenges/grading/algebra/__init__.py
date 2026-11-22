"""Algebra answers: LaTeX in, decided by SymPy in code. No LLM call.

grade_algebra(question, response), in order:
1. read the key and the student's LaTeX safely (parse.py); anything unreadable is sent back, not graded
2. the same expression? both reduce to the same simplest form, or agree at random values (compare.py)
   -> correct, with no LLM at all
3. else a known mistake, one module each (mistakes/): sign, upside down, a constant factor, a square
   root, one variable's power, trig, two variables swapped, a term off -> its targeted feedback
4. else a likely wrong answer stored in the question's metadata (made on Save, checked by SymPy) -> its
   hint, with 0 calls
5. else ONE LLM call (explain.py) that words code's findings: what's right, then the first thing that
   went wrong. If it fails or is held back, the fixed message.
SymPy makes every verdict and every score: on every wrong path the score is 0, whatever the words say.

The key is `question.answer` (a LaTeX string) and the allowed symbols are `question.symbols` (LaTeX,
e.g. ["L", "T"]). Feedback never shows the key.
"""

from dataclasses import asdict, dataclass, field

import logging

from django.conf import settings

from .. import messages
from .compare import equivalent, evaluable
from .mistakes import classify
from .parse import Unreadable, positive, read, symbol_name


logger = logging.getLogger(__name__)

# How a symbol is shown to a student: Greek as Unicode, subscript digits as ₁, never a SymPy name
# like "ell" or LaTeX like "\\theta" (gap G5).
GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ",
    "eta": "η", "theta": "θ", "vartheta": "θ", "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν",
    "xi": "ξ", "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ", "upsilon": "υ", "phi": "φ", "varphi": "φ",
    "chi": "χ", "psi": "ψ", "omega": "ω", "ell": "ℓ", "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ",
    "Lambda": "Λ", "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
}
SUBSCRIPT_DIGITS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def shown(symbol):
    """A SymPy name ("theta", "m_{1}") or a declared LaTeX symbol ("\\theta") as a student writes it."""
    name = symbol_name(symbol) if symbol.startswith("\\") else symbol
    name = name or symbol
    base, _, sub = name.partition("_")
    base = GREEK.get(base.lstrip("\\"), base.lstrip("\\"))
    sub = sub.strip("{}")
    if not sub:
        return base
    return base + (sub.translate(SUBSCRIPT_DIGITS) if sub.isdigit() else f"_{sub}")


def shown_list(symbols):
    return ", ".join(shown(s) for s in symbols) or "none"


@dataclass
class AlgebraGrade:
    path: str  # no_key | unreadable | correct | mistake | known_mistake | unexplained
    is_correct: bool = False
    score: float | None = None
    feedback: str = ""
    method: str = ""  # symbolic | numeric, when correct
    mistake: str = ""  # the mistake module's CODE
    detail: dict = field(default_factory=dict)
    feedback_source: str = ""  # unexplained: "llm" or "fixed"
    explanation: dict = field(default_factory=dict)  # unexplained: code's facts and the model's fields, for the eval and logs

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


def grade_algebra_detailed(question, response, *, use_cache=True, model=None, prompt=None, eval_run=None):
    """The full grade. The eval passes use_cache=False, its own prompt and model, and eval_run for the LLMCall rows."""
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
            path="mistake", score=0.0, feedback=mistake_message(code, detail), mistake=code, detail=detail
        )
    form = stored_wrong_form(question, student, names, symbols)
    if form is not None:
        return AlgebraGrade(
            path="known_mistake", score=0.0, feedback=form["hint"], mistake="wrong_form",
            detail={"latex": form["latex"], "class": form.get("class", "conceptual")},
        )
    if not settings.LLM_ALGEBRA_FEEDBACK:
        return AlgebraGrade(path="unexplained", score=0.0, feedback=messages.ALGEBRA_WRONG, feedback_source="fixed")
    from .explain import explain  # here: explain imports this package's helpers

    try:
        words, explanation = explain(
            question, student, key, symbols, names, use_cache=use_cache, model=model, prompt=prompt, eval_run=eval_run
        )
    except Exception:
        # The verdict is already decided: a bug in the wording step must not turn it into "not graded".
        logger.exception("Algebra feedback failed for question %s", question.pk)
        words, explanation = "", {"fallback_reason": "unexpected"}
    return AlgebraGrade(
        path="unexplained", score=0.0, feedback=words or messages.ALGEBRA_WRONG,
        feedback_source="llm" if words else "fixed", explanation=explanation,
    )


def stored_wrong_form(question, student, names, symbols):
    """A likely wrong answer from the question's metadata that this answer equals, if its hint may reach students."""
    meta = getattr(question, "metadata", None) or {}
    if meta.get("status") != "ok":
        return None
    for form in (meta.get("data") or {}).get("wrong_forms") or []:
        if not form.get("hint_usable") or not form.get("hint"):
            continue
        try:
            expr = read(form.get("latex") or "", set(names))
        except Unreadable:
            continue
        if equivalent(student, expr, symbols):
            return form
    return None


def unreadable_message(error, question):
    if error.code == "unknown_symbols":
        return messages.ALGEBRA_UNKNOWN_SYMBOLS.format(
            unknown=shown_list(error.detail["unknown"]), allowed=shown_list(question.symbols or [])
        )
    if error.code == "typed_math":
        # "\pi, \sqrt{…}": how each word is written in LaTeX.
        words = ", ".join("\\sqrt{…}" if w == "sqrt" else "\\" + w for w in error.detail["words"])
        return messages.ALGEBRA_UNREADABLE["typed_math"].format(words=words)
    if error.code == "equation_lhs":
        return messages.ALGEBRA_UNREADABLE["equation_lhs"].format(allowed=shown_list(question.symbols or []))
    return messages.ALGEBRA_UNREADABLE[error.code]


def mistake_message(code, detail):
    message = messages.ALGEBRA_MISTAKES[code]
    if isinstance(message, dict):  # one module, several kinds (e.g. a root missing or extra)
        message = message[detail["which"]]
    names = detail.get("symbols") or ([detail["symbol"]] if "symbol" in detail else [])
    return message.format(*[shown(name) for name in names])
