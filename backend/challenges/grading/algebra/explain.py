"""Feedback on a wrong algebra answer that no mistake module (and no stored wrong form) names: one LLM call.

SymPy has already decided the answer is wrong, and the score is 0; nothing here changes that. Code
computes the facts first (which terms match, which symbols the answer depends on the right way); the
model only puts them into words: what's right, then the first thing that went wrong. The student's raw
text is never sent, only SymPy's reading of it, so there's nothing in it to inject.

Code checks every word before a student sees it:
- right: dropped when code verified nothing, or when it praises something code didn't verify;
  then the output guard (ALGEBRA_RIGHT)
- next: the output guard (ALGEBRA_NEXT: no maths, no digits), no verdict words, and no formula spelled
  out in words; the key, its SymPy form and the reference steps are leak sources
- moderation on both in one request; if it can't run, the fixed message is shown (fail closed)
- wrong_line, if the model gives one, is solved by SymPy: does it lead to the student's answer?
  (diagnosis_verified; for the teacher and the eval, never shown)
Anything held back falls to the fixed message (only "right" failing just drops "right").
"""

import hashlib
import json
import re

import sympy
from django.conf import settings
from django.core.cache import cache

from ...guardrails.output import (
    ALGEBRA_FIRST_WRONG,
    ALGEBRA_LATEX,
    ALGEBRA_NEXT,
    ALGEBRA_RIGHT,
    CLAIMS_CORRECT,
    CLAIMS_WRONG,
    OutputContext,
    OutputItem,
    by_key,
    check_outputs,
    context_for,
    unavailable,
)
from ...llm import LLMError, complete_json, load_prompt
from .. import messages
from .compare import POINTS, sample_points, same_values, small, values
from .derivation import solves_to
from .mistakes import DETECTORS
from .wording import formula_in_words, names_symbol, symbol_words

STAGE = "grade_algebra"
CACHE_SECONDS = 24 * 60 * 60
DEPENDENCE_TOLERANCE = 1e-6
STEPS = [
    "dividing every term", "a wrong relation", "which quantity goes on top", "squaring or roots",
    "a power", "a sign", "a constant factor", "a term missing or extra", "other",
]
# The mistake kinds code tested before this call, as the model reads them.
RULED_OUT = {
    "missing_symbol": "a symbol replaced by a number",
    "sign": "the opposite sign",
    "swapped": "two symbols swapped",
    "inverted": "the expression upside down",
    "constant_factor": "only a constant factor off",
    "root": "a square root missing or extra",
    "power": "one symbol's power off",
    "trig": "sine and cosine swapped, or the small-angle form",
    "terms": "one term or a constant off",
}

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["first_wrong", "step", "wrong_line", "right", "next"],
    "properties": {
        "first_wrong": {"type": "string"},
        "step": {"type": "string", "enum": STEPS},
        "wrong_line": {"type": "string"},
        "right": {"type": "string"},
        "next": {"type": "string"},
    },
}


# --- The facts, all from SymPy ---------------------------------------------------------------------


def term_check(student, key, symbols):
    """Both expanded into terms; equal terms paired. LaTeX lists: matching, extra (student's), missing (key's).
    Also returns the matching terms themselves, for right_facts."""
    student_terms = list(sympy.Add.make_args(sympy.expand(student)))
    key_terms = list(sympy.Add.make_args(sympy.expand(key)))
    unmatched, matching, extra = list(key_terms), [], []
    for term in student_terms:
        pair = next((k for k in unmatched if same_values(term, k, symbols)), None)
        if pair is None:
            extra.append(term)
        else:
            matching.append(term)
            unmatched.remove(pair)
    found = {
        "matching": [sympy.latex(t) for t in matching],
        "extra": [sympy.latex(t) for t in extra],
        "missing": [sympy.latex(t) for t in unmatched],
    }
    return found, matching, len(key_terms)


def elasticity(expr, symbol):
    """x · ∂ln|f|/∂x: how the expression depends on x (L^2 gives 2, 1/T^2 gives -2, at every point)."""
    return symbol * sympy.diff(expr, symbol) / expr


def dependence(student, key, symbols, shown_by_name):
    """For each declared symbol, does the answer depend on it the same way as the key, at every sample point?"""
    points = sample_points(symbols, POINTS)
    same, different = [], []
    for symbol in sorted(symbols, key=lambda s: s.name):
        try:
            a, b = values(elasticity(student, symbol), points), values(elasticity(key, symbol), points)
        except Exception:
            a, b = [None], [None]
        agree = all(x is not None and y is not None for x, y in zip(a, b)) and all(
            abs(x - y) <= DEPENDENCE_TOLERANCE * max(1.0, abs(x), abs(y)) for x, y in zip(a, b)
        )
        (same if agree else different).append(shown_by_name[symbol.name])
    return {"same": same, "different": different}


def facts(student, key, symbols, question_symbols):
    """Everything code knows about how the answer differs from the key, in the order the payload sends it."""
    from . import shown
    from .parse import symbol_name

    shown_by_name = {symbol_name(s): shown(s) for s in question_symbols}
    order = [shown(s) for s in question_symbols]
    terms, matching, key_term_count = term_check(student, key, symbols)
    depends = dependence(student, key, symbols, shown_by_name)
    right_facts = []
    if key_term_count > 1:  # with one term, a matching term would be the whole answer
        for term in matching:
            names = [shown_by_name[s.name] for s in term.free_symbols if s.name in shown_by_name]
            if names:
                names.sort(key=order.index)
                listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
                right_facts.append(f"the term with {listed} is right")
    if depends["different"]:  # if every symbol matched, the mistake is a constant, which a module names
        right_facts += [f"the answer depends on {name} the right way" for name in depends["same"]]
    return {"term_check": terms, "dependence": depends, "right_facts": right_facts}


# --- The call ----------------------------------------------------------------------------------------


def stored_steps(question):
    """The metadata's reference solution and unknown, only when it was checked and agrees with the key."""
    meta = getattr(question, "metadata", None) or {}
    data = meta.get("data") or {}
    if meta.get("status") != "ok":
        return [], ""
    steps = data.get("steps") if data.get("steps_usable") else []
    return list(steps or []), data.get("unknown") or ""


def build_payload(question, student, key, found, steps, unknown):
    from . import shown

    return {
        "question": question.prompt,
        "symbols": [shown(s) for s in question.symbols or []],
        "key": sympy.latex(key),
        "reference_steps": steps,
        "student": sympy.latex(student),  # SymPy's reading, never the raw text
        "term_check": found["term_check"],
        "dependence": found["dependence"],
        "right_facts": found["right_facts"],
        "ruled_out": [RULED_OUT.get(m.CODE, m.CODE) for m in DETECTORS],
        "unknown": unknown,
    }


def explain(question, student, key, symbols, names, *, use_cache=True, model=None, prompt=None, eval_run=None):
    """(feedback, details). feedback is "" when the fixed message should be shown. Never raises for an LLM failure."""
    stage = settings.LLM_STAGES[STAGE]
    model = model or stage["model"]
    prompt = prompt or stage["prompt"]
    instructions = load_prompt(prompt)
    steps, unknown = stored_steps(question)
    found = facts(student, key, symbols, question.symbols or [])
    details = {**found, "reference_steps_used": bool(steps)}

    cache_key = key_for(question, student, instructions, model)
    if use_cache:
        hit = cache.get(cache_key)
        if hit is not None:
            return hit["feedback"], {**hit["details"], "cache": True}

    challenge = question.challenge if question.challenge_id else None
    try:
        raw = complete_json(
            STAGE, instructions, build_payload(question, student, key, found, steps, unknown), SCHEMA,
            model=model, challenge=challenge, eval_run=eval_run,
        )
    except LLMError as error:
        return "", {**details, "error": str(error), "fallback_reason": "call_failed"}

    sources = [question.answer or "", str(key), *steps]
    context = (
        context_for(question, challenge.simulation, extra_sources=sources) if challenge else OutputContext(leak_sources=sources)
    )
    verdicts = by_key(check_outputs(output_items(raw), context, challenge=challenge, eval_run=eval_run))
    right, nxt = verdicts["right"], verdicts["next"]
    first_wrong, wrong_line = verdicts["first_wrong"], verdicts["wrong_line"]
    # A wrong line that isn't clean LaTeX isn't solved; it's kept (hidden if flagged) for the teacher.
    line = wrong_line.text if wrong_line.ok else ""
    right_problems = list(right.problems) if right.text else []
    if right.text:
        right_problems += praise_problems(right.text, found["right_facts"], question.symbols or [])
    next_problems = list(nxt.problems)
    if formula_in_words(nxt.text, question.symbols or []):
        next_problems.append("formula_in_words")
    if CLAIMS_CORRECT.search(nxt.text) or CLAIMS_WRONG.search(nxt.text):
        next_problems.append("verdict_word")

    details.update(
        first_wrong=teacher_text(first_wrong),
        step=raw["step"],
        wrong_line=teacher_text(wrong_line),
        right=right.text,
        next=nxt.text,
        output_problems={"right": right_problems, "next": next_problems},
        diagnosis_verified=solves_to(line, unknown, student, names) if line else None,
    )
    down = unavailable(verdicts.values())
    if down or next_problems:
        details["fallback_reason"] = "moderation_unavailable" if down else "next_held_back"
        return "", details
    shown_right = right.text if right.text and not right_problems else ""
    details["shown_right"] = shown_right
    feedback = " ".join(part for part in (shown_right, nxt.text) if part)
    if use_cache:
        cache.set(cache_key, {"feedback": feedback, "details": details}, CACHE_SECONDS)
    return feedback, details


def output_items(raw):
    """Every text the model returns, each with its output-guard policy (one moderation request for all)."""
    return [
        OutputItem("right", raw["right"], ALGEBRA_RIGHT),
        OutputItem("next", raw["next"], ALGEBRA_NEXT),
        OutputItem("first_wrong", raw["first_wrong"], ALGEBRA_FIRST_WRONG),
        OutputItem("wrong_line", raw["wrong_line"], ALGEBRA_LATEX),
    ]


def teacher_text(verdict):
    """A teacher-facing field: the text if it passed, else a marker saying why it's not shown."""
    if not verdict.text or verdict.ok:
        return verdict.text
    return "[hidden by the moderation check]" if verdict.moderation else "[held back by the output checks]"


def praise_problems(text, right_facts, question_symbols):
    """'right' may only praise what code verified: it must name something in right_facts (a symbol, or
    the kind of fact: a term, a dependence), and no symbol that right_facts doesn't mention."""
    if not right_facts:
        return ["no_right_facts"]
    joined = " ".join(right_facts)
    words = symbol_words(question_symbols)
    in_facts = {form for form, names in words.items() if names_symbol(joined, {form})}
    named = {form for form, names in words.items() if names_symbol(text, names)}
    anchors = []
    if "term" in joined:
        anchors.append(r"\bterms?\b")
    if "depends" in joined:
        anchors.append(r"\bdepend(?:s|ence|ing)?\b")
    anchored = bool(named & in_facts) or any(re.search(a, text, re.IGNORECASE) for a in anchors)
    if not anchored or named - in_facts:
        return ["not_in_right_facts"]
    return []


def key_for(question, student, instructions, model):
    """Question id, the answer's simplified form, the key, the prompt and the model."""
    try:
        form = sympy.srepr(sympy.simplify(student) if small(student) else student)
    except Exception:
        form = sympy.srepr(student)
    source = [question.pk, form, question.answer, hashlib.sha256(instructions.encode()).hexdigest(), model]
    return "grade_algebra:" + hashlib.sha256(json.dumps(source, default=str).encode()).hexdigest()


def fixed():
    return messages.ALGEBRA_WRONG
