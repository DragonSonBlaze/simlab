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

MAX_LENGTH = 300        # characters of LaTeX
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


def read(latex, allowed):
    """A student's or author's LaTeX -> a SymPy expression over the allowed symbol names.

    "T = 2\\pi\\sqrt{L/g}" is read as its right-hand side. Raises Unreadable with a code.
    """
    text = (latex or "").strip()
    if not text:
        raise Unreadable("empty")
    if len(text) > MAX_LENGTH or LONG_NUMBER.search(text):
        raise Unreadable("too_big")
    typed = list(dict.fromkeys(TYPED_MATH.findall(text)))  # in order, once each
    if typed:
        raise Unreadable("typed_math", words=typed)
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
    unknown = sorted(s.name for s in expr.free_symbols if s.name not in allowed)
    if unknown:
        raise Unreadable("unknown_symbols", unknown=unknown)
    # Symbols are taken as positive real quantities (a length, a time), so that, e.g.,
    # sqrt(L/g) and sqrt(L)/sqrt(g) count as the same.
    return expr.xreplace({s: positive(s.name) for s in expr.free_symbols})


def positive(name):
    return Symbol(name, positive=True)
