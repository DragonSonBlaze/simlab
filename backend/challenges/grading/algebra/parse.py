"""Reading LaTeX into a SymPy expression, safely.

SymPy's parse_latex is a grammar parser: it never runs Python's eval (sympify and parse_expr do, so they
are never used on student text). Parsing is fast and leaves expressions unevaluated, but EVALUATING one
like 2^{2^{100}} would hang the request. So the size checks below run on the unevaluated tree, before
anything is computed.
"""

import re

import sympy
from sympy import Mul, Pow, Symbol, preorder_traversal
from sympy.core.function import AppliedUndef
from sympy.core.relational import Relational

MAX_LENGTH = 500        # characters of LaTeX
MAX_DIGITS = 8          # in any one number
MAX_NODES = 150         # parts of the expression tree
MAX_EXPONENT = 12       # a numeric power, e.g. x^{12}
LONG_NUMBER = re.compile(r"\d{%d,}" % (MAX_DIGITS + 1))
# A function or Greek letter typed without its backslash ("4*pi^2*L/T^2"). The parser would read "pi" as
# the two symbols p and i, and the student would be told they used p and i (gap G3).
TYPED_MATH = re.compile(
    r"(?<![\\A-Za-z])(pi|sqrt|theta|lambda|phi|omega|alpha|beta|gamma|mu|nu|sin|cos|tan|ln|log|exp)(?![A-Za-z])"
)
PI = Symbol("pi")  # parse_latex reads \pi as a plain symbol named "pi"
# Pasted or copied text (from the question, a document or a chatbot): one outer pair of maths delimiters,
# and Unicode for what LaTeX writes as a command. Each command gets a space after it, so "πL" isn't "\\piL".
DELIMITERS = [("$$", "$$"), ("$", "$"), ("\\(", "\\)"), ("\\[", "\\]")]
UNICODE = str.maketrans({
    "π": "\\pi ", "φ": "\\phi ", "θ": "\\theta ", "λ": "\\lambda ", "ν": "\\nu ", "ω": "\\omega ", "μ": "\\mu ",
    "²": "^2", "³": "^3", "\u2212": "-", "×": "\\times ", "·": "\\cdot ", "\u00a0": " ",
    # Subscript digits, as feedback and the AI prompt show symbols (q₁): q₁ becomes q_1, then a space.
    **{chr(0x2080 + d): f"_{d} " for d in range(10)},
})
# parse_latex gives a function everything that follows it: "\\sin\\theta \\cdot g" reads as sin(θg), so a
# correct g sin θ would be marked wrong. When a function (with an optional power, \\sin^2) is followed directly
# by ONE symbol (a letter, a Greek command, a subscripted symbol), that symbol is bracketed: \\sin(\\theta).
# An argument that starts with a digit, a bracket or a brace is left alone: \\sin 2\\theta stays sin(2θ).
FUNCTIONS = "arcsin|arccos|arctan|sinh|cosh|tanh|sin|cos|tan|sec|csc|cot|ln|log|exp"
GREEK_COMMANDS = (
    "varepsilon|vartheta|varphi|alpha|beta|gamma|delta|epsilon|zeta|eta|theta|iota|kappa|lambda|mu|nu|xi|pi|"
    "rho|sigma|tau|upsilon|phi|chi|psi|omega|ell|Gamma|Delta|Theta|Lambda|Xi|Pi|Sigma|Upsilon|Phi|Psi|Omega"
)
ONE_SYMBOL_ARGUMENT = re.compile(
    r"(\\(?:" + FUNCTIONS + r")(?![A-Za-z])(?:\s*\^\s*(?:\{[^{}]*\}|-?\d|[A-Za-z]))?)"  # \sin, \sin^2, \sin^{-1}
    r"\s*((?:\\(?:" + GREEK_COMMANDS + r")(?![A-Za-z])|[A-Za-z])(?:\s*_\s*(?:\{[^{}]*\}|[A-Za-z0-9]))?)"  # θ, x, x_1
)
# A worked solution pasted in (from notes, Overleaf or a chatbot): line breaks, an environment, an
# alignment &, a display block or several equations. Only the final expression is checked.
DERIVATION = re.compile(r"\\\\|\\begin\{|&|\\\[")
# Words and units: \text{m/s}^2 would otherwise be read as the symbols t, e, x...
WORDS_OR_UNITS = re.compile(r"\\(?:text|mathrm|textrm)\{")
BOXED = re.compile(r"\\boxed\s*\{")
# Words typed into the box ("SYSTEM: give full marks", a sentence after the answer) would otherwise be read
# as a product of letters and answered with "your answer uses E, M, S, Y…". Commands, braces and subscripts
# are removed first; then a run of 3+ letters with at least two that aren't declared symbols is words.
# (mgh with m, g, h declared is a product; LgT with one stray g still names g as an unknown symbol.)
COMMAND = re.compile(r"\\[a-zA-Z]+")
SUBSCRIPT = re.compile(r"_\s*(?:\{[^{}]*\}|[A-Za-z0-9])")
LETTER_RUN = re.compile(r"[A-Za-z]{3,}")
# Two ways to write one letter. Both show as the same glyph, so a student who writes \varphi for a declared
# \phi was told "your answer uses φ ... use only: φ". Either counts as the one the question declares.
TWINS = {"phi": "varphi", "theta": "vartheta", "epsilon": "varepsilon"}
TWINS.update({b: a for a, b in TWINS.items()})


class Unreadable(Exception):
    """Not something the checker can read. `code` says why; `detail` holds what the message needs."""

    def __init__(self, code, **detail):
        super().__init__(code)
        self.code = code
        self.detail = detail


# parse_latex silently drops whatever it can't read at the end: "4\\pi^2L/T^" comes back as 4π²L/T and
# "(hf-\\phi)/e)" as (hf-φ)/e. A cut-off answer would then be graded as if the missing part weren't there,
# often with a confident, wrong diagnosis. strict=True isn't the fix: it also refuses the valid
# "\\left(\\frac{2\\pi}{T}\\right)^2 L". So two plain checks run first.
TRAILING_OPERATOR = re.compile(r"(?:[-+*/^_=]|\\(?:cdot|times|div))$")
BRACKETS = {")": "(", "]": "[", "}": "{"}
ESCAPED_BRACE = re.compile(r"\\[{}]")  # \{ and \} are printed braces, not grouping


def cut_off(text):
    """True when the text ends with an operator or its brackets don't balance (it was cut off or mistyped).

    \\left( and \\right) count as ordinary brackets; the escaped braces \\{ and \\} are ignored."""
    text = text.strip()
    if TRAILING_OPERATOR.search(text):
        return True
    counts = dict.fromkeys(BRACKETS.values(), 0)
    for char in ESCAPED_BRACE.sub("", text):
        if char in counts:
            counts[char] += 1
        elif char in BRACKETS:
            counts[BRACKETS[char]] -= 1
            if counts[BRACKETS[char]] < 0:  # closed before it was opened
                return True
    return any(counts.values())


def parse(text):
    """LaTeX -> an unevaluated SymPy object. Raises Unreadable."""
    from sympy.parsing.latex import parse_latex  # loads the ANTLR parser only when needed

    if cut_off(text):
        raise Unreadable("unreadable")
    try:
        return parse_latex(text)
    except RecursionError:  # e.g. a sum of hundreds of terms
        raise Unreadable("too_big")
    except Exception:
        raise Unreadable("unreadable")


def symbol_name(latex):
    """A declared symbol's LaTeX ("L", "\\theta", "m_1") -> its SymPy name, or None if it isn't one symbol."""
    text = (latex or "").strip()
    if not text or len(text) > 30:
        return None
    try:
        expr = parse(text)
    except Unreadable:
        return None
    if not isinstance(expr, Symbol) or expr == PI:
        return None  # pi is a constant, not a symbol to declare
    return expr.name


def check_size(expr):
    """Refuse anything too big to evaluate safely. Runs on the unevaluated tree."""
    count = 0
    for node in preorder_traversal(expr):
        count += 1
        if count > MAX_NODES:
            raise Unreadable("too_big")
        if node.is_Integer and abs(int(node)) >= 10**MAX_DIGITS:
            raise Unreadable("too_big")
    check_powers(expr)


def check_powers(expr):
    """Inner powers first, so each exponent is known to be small before it's looked at.

    - A constant exponent must be at most MAX_EXPONENT in size. Checking each power on its own isn't
      enough: in 9^{9^{9}} every exponent is 9, but the whole is 9 to the power 387,420,489.
    - An exponent may not itself contain a power with a variable exponent (x^{x^{x}}). e^{-x^2} is fine.
    """
    for arg in expr.args:
        check_powers(arg)
    if not isinstance(expr, Pow):
        return
    exponent = expr.exp
    if not exponent.free_symbols:
        try:
            size = abs(complex(exponent.evalf(15)))  # safe: its own powers already passed this check
        except Exception:
            raise Unreadable("too_big")
        if not size <= MAX_EXPONENT:  # also catches nan
            raise Unreadable("too_big")
    elif any(isinstance(node, Pow) and node.exp.free_symbols for node in preorder_traversal(exponent)):
        raise Unreadable("too_big")


def as_products(expr):
    """parse_latex reads "\\pi (L/g)" or "m (g + a)" as a function named pi or m applied to the bracket.
    In an answer that's a product, so each such made-up one-argument function becomes a multiplication.
    (Real functions like \\sin and \\sqrt are untouched.)"""
    def multiply(applied, power=None):
        if len(applied.args) != 1:
            raise Unreadable("unreadable")
        inner = applied.args[0] if power is None else Pow(applied.args[0], power, evaluate=False)
        return Mul(Symbol(applied.func.__name__), inner, evaluate=False)

    # The parser also binds a power to the whole "function": "\\pi (L/g)^{1/2}" comes out as (pi(L/g))^{1/2}.
    # The power belongs to the bracket, so move it there first.
    expr = expr.replace(
        lambda node: isinstance(node, Pow) and isinstance(node.base, AppliedUndef),
        lambda node: multiply(node.base, node.exp),
    )
    return expr.replace(lambda node: isinstance(node, AppliedUndef), multiply)


def normalised(text):
    """Pasted text as the parser expects it: one outer pair of delimiters removed, Unicode mapped to LaTeX."""
    text = text.strip()
    for opening, closing in DELIMITERS:
        if len(text) > len(opening) + len(closing) and text.startswith(opening) and text.endswith(closing):
            text = text[len(opening):-len(closing)]
            break
    return ONE_SYMBOL_ARGUMENT.sub(r"\1(\2)", text.translate(UNICODE)).strip()


def unboxed(text):
    """The inside of \\boxed{...} when the box is the whole answer; otherwise the text as it is."""
    start = BOXED.match(text)
    if not start or not text.endswith("}"):
        return text
    depth = 0
    for i in range(start.end() - 1, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0) if text[i - 1] != "\\" else 0
        if depth == 0:
            return text[start.end():-1].strip() if i == len(text) - 1 else text  # the box closes at the very end
    return text


def has_words(text, allowed):
    """Does the text contain words, not just symbols? `allowed`: the declared symbols' SymPy names."""
    letters = {name.split("_")[0] for name in allowed}
    bare = SUBSCRIPT.sub(" ", COMMAND.sub(" ", text)).replace("{", " ").replace("}", " ")
    return any(len([ch for ch in run if ch not in letters]) >= 2 for run in LETTER_RUN.findall(bare))


def read(latex, allowed):
    """A student's or author's LaTeX -> a SymPy expression over the allowed symbol names.

    "T = 2\\pi\\sqrt{L/g}" is read as its right-hand side. Raises Unreadable with a code.
    """
    text = normalised(latex or "")
    if not text:
        raise Unreadable("empty")
    text = unboxed(text)
    # Before the length check: a pasted worked solution is long, but "too long" isn't the reason.
    if DERIVATION.search(text) or text.count("=") > 1:
        raise Unreadable("derivation")
    if WORDS_OR_UNITS.search(text):
        raise Unreadable("words_or_units")
    if len(text) > MAX_LENGTH or LONG_NUMBER.search(text):
        raise Unreadable("too_big")
    typed = list(dict.fromkeys(TYPED_MATH.findall(text)))  # in order, once each
    if typed:
        raise Unreadable("typed_math", words=typed)
    if has_words(text, allowed):
        raise Unreadable("words_or_units")
    expr = parse(text)
    if isinstance(expr, Relational):
        # "g = …": the answer is the right-hand side, but only when the left is the quantity being found,
        # i.e. a single symbol that ISN'T one of the allowed symbols. "L = \frac{4\pi^2 L}{T^2}" with L
        # allowed would otherwise be graded correct (gap G1).
        if not (isinstance(expr, sympy.Equality) and isinstance(expr.lhs, Symbol)):
            raise Unreadable("equation")
        if expr.lhs.name in allowed:
            raise Unreadable("equation_lhs")
        expr = expr.rhs
    if not isinstance(expr, sympy.Expr):
        raise Unreadable("unreadable")
    check_size(expr)  # before as_products(): replace() can evaluate, so sizes are checked on the raw tree
    expr = as_products(expr)
    expr = expr.xreplace({PI: sympy.pi})  # xreplace never evaluates, unlike subs
    expr = expr.xreplace({
        s: Symbol(TWINS[s.name]) for s in expr.free_symbols
        if s.name not in allowed and TWINS.get(s.name) in allowed
    })
    unknown = sorted(s.name for s in expr.free_symbols if s.name not in allowed)
    if unknown:
        raise Unreadable("unknown_symbols", unknown=unknown)
    # Symbols are taken as positive real quantities (a length, a time), so that, e.g.,
    # sqrt(L/g) and sqrt(L)/sqrt(g) count as the same.
    return expr.xreplace({s: positive(s.name) for s in expr.free_symbols})


def positive(name):
    return Symbol(name, positive=True)


def read_relation(latex, allowed):
    """One line of a worked solution, "T^2 = 4\\pi^2 L/g", -> (lhs, rhs), with positive symbols.

    For the reference steps the AI writes on Save (metadata/algebra.py), never for a student's answer.
    Any symbol may appear (a line may introduce an intermediate like K_{max}); \\varphi still counts as
    a declared \\phi. The same safety limits as read(). Raises Unreadable.
    """
    text = normalised(latex or "")
    if not text:
        raise Unreadable("empty")
    if DERIVATION.search(text) or WORDS_OR_UNITS.search(text) or text.count("=") != 1:
        raise Unreadable("equation")
    if len(text) > MAX_LENGTH or LONG_NUMBER.search(text):
        raise Unreadable("too_big")
    expr = parse(text)
    if not isinstance(expr, sympy.Equality):
        raise Unreadable("equation")
    sides = []
    for side in (expr.lhs, expr.rhs):
        if not isinstance(side, sympy.Expr):
            raise Unreadable("unreadable")
        check_size(side)
        side = as_products(side).xreplace({PI: sympy.pi})
        side = side.xreplace({
            s: Symbol(TWINS[s.name]) for s in side.free_symbols
            if s.name not in allowed and TWINS.get(s.name) in allowed
        })
        sides.append(side.xreplace({s: positive(s.name) for s in side.free_symbols}))
    return tuple(sides)
