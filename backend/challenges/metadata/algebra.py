"""Metadata for an algebra question: a blind reference solution, likely wrong answers, and, when the
author left the key empty, a key the AI derived. Made once, on Save.

The call is blind: the model gets the question, the set-up and the symbols, never the key. It solves
the question itself, and code checks everything it returns with SymPy:
- model_answer must read in the declared symbols, or the metadata is failed (with a warning)
- agrees: is model_answer the same expression as the author's key? If not, the author is warned; the
  key never changes
- steps_valid: does every line of the worked solution hold when its last line holds? (derivation.py)
- each wrong form must read, use only the declared symbols, differ from the key and from the other
  forms; its class comes from code (the mistake modules), never from the model
- every text goes through the output guard plus a formula-in-words check

Hints, why_correct and the reference steps reach students (or the feedback call) only when the AI's
answer agrees with the key, they passed every check, and the question's text had no injection signals.

With no key, two independent blind calls must agree (SymPy) and both chains must hold; then the first
answer becomes the key, recorded as ai_key at the top level of Question.metadata until the author
confirms it (build_metadata in __init__.py does the bookkeeping).
"""

import re

from ..grading.algebra import shown
from ..grading.algebra.compare import equivalent
from ..grading.algebra.derivation import steps_hold
from ..grading.algebra.mistakes import CLASSES, classify
from ..grading.algebra.parse import Unreadable, positive, read, symbol_name
from ..grading.algebra.wording import formula_in_words
from ..guardrails.output import (
    ALGEBRA_HINT,
    ALGEBRA_IDEA,
    ALGEBRA_LATEX,
    ALGEBRA_WHY_CORRECT,
    CHOICE_CONCEPT,
    OutputItem,
    by_key,
    check_outputs,
    context_for,
)
from . import messages
from .common import MetadataFailed

SCHEMA_NAME = "algebra_v1"
STAGE = "metadata_algebra"
HASHED_FIELDS = ["kind", "prompt", "setup_instructions", "sim_setup", "symbols", "answer"]
USES_TOPICS = False

HIDDEN = "[hidden by the moderation check]"
MAX_WRONG_FORMS = 4
MAX_CONCEPTS = 3


def names_of(question):
    """The declared symbols' SymPy names ("\\phi" -> "phi"). The serializer has checked each reads."""
    return [symbol_name(s) for s in question.get("symbols") or []]


def key_of(question):
    answer = question.get("answer")
    return answer.strip() if isinstance(answer, str) else ""


def prompt_version(prompt):
    """prompts/metadata_algebra_v2 -> 2 (1 when the path has no version)."""
    found = re.search(r"_v(\d+)/?$", prompt or "")
    return int(found.group(1)) if found else 1


def payload(question, simulation=None, topics=(), prompt=None):
    """Blind: the question, its set-up and its symbols. Never the key.

    The symbols' format is part of the prompt version: v1 was evaluated with them as a student sees
    them (q₁); from v2 each comes in both forms, {"latex": "q_1", "shown": "q₁"}, because a model shown
    only q₁ wrote q₁ in its LaTeX (eval run 9)."""
    symbols = question.get("symbols") or []
    if prompt_version(prompt) >= 2:
        listed = [{"latex": s, "shown": shown(s)} for s in symbols]
    else:
        listed = [shown(s) for s in symbols]
    return {"question": question["prompt"], "setup": question.get("setup_instructions") or "", "symbols": listed}


def strings():
    return {"type": "string"}


SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["steps", "model_answer", "unknown", "why_correct", "wrong_forms", "concepts"],
    "properties": {
        "steps": {"type": "array", "items": strings()},
        "model_answer": strings(),
        "unknown": strings(),
        "why_correct": strings(),
        "wrong_forms": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["latex", "idea", "hint"],
                "properties": {"latex": strings(), "idea": strings(), "hint": strings()},
            },
        },
        "concepts": {"type": "array", "items": strings()},
    },
}


def validator(question):
    """Malformed (one retry): no answer, or no steps."""

    def validate(result):
        if not str(result.get("model_answer") or "").strip():
            raise ValueError("model_answer is empty")
        if not result.get("steps"):
            raise ValueError("steps is empty")

    return validate


def output_items(result, question):
    """Every text the model wrote, with its policy. The LaTeX fields also go through the guard
    (ALGEBRA_LATEX: is it LaTeX at all, and clean?); SymPy then checks their maths in clean()."""
    items = [
        OutputItem("model_answer", result.get("model_answer", ""), ALGEBRA_LATEX),
        OutputItem("why_correct", result.get("why_correct", ""), ALGEBRA_WHY_CORRECT),
    ]
    items += [OutputItem(f"steps.{i}", str(line), ALGEBRA_LATEX) for i, line in enumerate(result.get("steps") or [])]
    for i, form in enumerate((result.get("wrong_forms") or [])[:MAX_WRONG_FORMS]):
        items += [
            OutputItem(f"wrong_forms.{i}.latex", form.get("latex", ""), ALGEBRA_LATEX),
            OutputItem(f"wrong_forms.{i}.idea", form.get("idea", ""), ALGEBRA_IDEA),
            OutputItem(f"wrong_forms.{i}.hint", form.get("hint", ""), ALGEBRA_HINT),
        ]
    for j, concept in enumerate((result.get("concepts") or [])[:MAX_CONCEPTS]):
        items.append(OutputItem(f"concepts.{j}", concept, CHOICE_CONCEPT))
    return items


def clean(result, question, simulation=None, verdicts=None, signals=()):
    """Everything the model returned, checked by SymPy and the guard. Raises MetadataFailed if the
    model's answer doesn't read: nothing else can be checked without it."""
    if verdicts is None:
        verdicts = check_outputs(output_items(result, question), context_for(question, simulation), moderate=False)
    found = by_key(verdicts)
    names = names_of(question)
    symbols = {positive(name) for name in names}
    if not found["model_answer"].ok:  # e.g. markup, or flagged by moderation: nothing else can be checked
        raise MetadataFailed("model_answer_held_back", detail=found["model_answer"].problems)
    try:
        answer = read(result["model_answer"], set(names))
    except Unreadable:
        raise MetadataFailed("model_answer_unreadable", detail=str(result.get("model_answer")))
    try:
        key = read(key_of(question), set(names)) if key_of(question) else None
    except Unreadable:
        key = None
    agrees = None if key is None else bool(equivalent(answer, key, symbols))
    unknown = symbol_name(result.get("unknown") or "") or ""
    reference = key if key is not None else answer
    hidden = 0

    def student_text(item_key):
        """(text, problems) for a student-facing text; flagged text is hidden even from the author."""
        nonlocal hidden
        verdict = found[item_key]
        hidden += 1 if verdict.moderation else 0
        problems = list(verdict.problems)
        if formula_in_words(verdict.text, question.get("symbols")):
            problems.append("formula_in_words")
        if signals:
            problems.append("injection_in_question")
        return (HIDDEN if verdict.moderation else verdict.text), problems

    forms, dropped, kept_exprs = [], [], []
    for i, form in enumerate((result.get("wrong_forms") or [])[:MAX_WRONG_FORMS]):
        latex = str(form.get("latex") or "").strip()
        reason = ""
        try:
            expr = read(latex, set(names))
        except Unreadable as error:
            expr, reason = None, "unknown_symbols" if error.code == "unknown_symbols" else "unreadable"
        if not found[f"wrong_forms.{i}.latex"].ok:
            expr, reason = None, "held_back"
            latex = HIDDEN if found[f"wrong_forms.{i}.latex"].moderation else latex
        if expr is not None and equivalent(expr, reference, symbols):
            reason = "equivalent_to_key"
        elif expr is not None and any(equivalent(expr, other, symbols) for other in kept_exprs):
            reason = "duplicate"
        if reason:
            dropped.append({"latex": latex, "reason": reason})
            hidden += 1 if found[f"wrong_forms.{i}.hint"].moderation or found[f"wrong_forms.{i}.idea"].moderation else 0
            continue
        kept_exprs.append(expr)
        mistake, detail = classify(expr, reference, symbols)
        idea = found[f"wrong_forms.{i}.idea"]
        hidden += 1 if idea.moderation else 0
        hint, problems = student_text(f"wrong_forms.{i}.hint")
        forms.append({
            "latex": latex,
            "idea": HIDDEN if idea.moderation else idea.text,
            "hint": hint,
            "hint_problems": problems,
            "mistake": mistake or "",  # a mistake module names it too: that module's message wins at Submit
            "class": detail["class"] if mistake else "conceptual",
        })

    why, why_problems = student_text("why_correct")
    step_verdicts = [found[f"steps.{i}"] for i in range(len(result.get("steps") or []))]
    steps_problems = sorted({p for v in step_verdicts for p in v.problems})
    concepts = [found[f"concepts.{j}"].text for j in range(len((result.get("concepts") or [])[:MAX_CONCEPTS]))
                if found[f"concepts.{j}"].ok]
    data = {
        "model_answer": str(result["model_answer"]).strip(),
        "unknown": unknown,
        "agrees": agrees,
        "steps": [HIDDEN if v.moderation else v.text for v in step_verdicts],
        "steps_valid": steps_hold(result.get("steps"), unknown, answer, names),
        "steps_problems": steps_problems,  # the guard's: a chain with any is never used
        "why_correct": why,
        "why_correct_problems": why_problems,
        "wrong_forms": forms,
        "dropped_wrong_forms": dropped,
        "concepts": concepts,
        "injection_signals": list(signals),
        "moderation_hidden": hidden,
    }
    return with_usability(data)


def with_usability(data):
    """What may reach students (or the feedback call): only with an agreeing answer and no problems."""
    agrees = data.get("agrees") is True
    data["why_correct_usable"] = agrees and not data["why_correct_problems"]
    for form in data["wrong_forms"]:
        form["hint_usable"] = agrees and not form["hint_problems"]
    data["steps_usable"] = (
        agrees and data["steps_valid"] and not data.get("steps_problems") and not data["injection_signals"]
    )
    return data


def recheck(data, question, simulation=None):
    """Today's code guard (no LLM, no moderation) over stored metadata; every usable flag recomputed.

    Text the moderation check hid stays hidden (it's stored as HIDDEN and skipped). A form whose LaTeX
    now fails is dropped; a step that now fails makes the chain unusable."""
    from .common import check_stored

    data = json_copy(data)
    signals = ["injection_in_question"] if data.get("injection_signals") else []
    entries = [("why_correct", data.get("why_correct", ""), ALGEBRA_WHY_CORRECT)]
    entries += [(f"steps.{i}", line, ALGEBRA_LATEX) for i, line in enumerate(data.get("steps") or [])]
    for i, form in enumerate(data.get("wrong_forms") or []):
        entries += [(f"wrong_forms.{i}.latex", form.get("latex", ""), ALGEBRA_LATEX),
                    (f"wrong_forms.{i}.hint", form.get("hint", ""), ALGEBRA_HINT)]
    found = check_stored(entries, question, simulation, HIDDEN)

    def problems_of(key, text):
        verdict = found.get(key)
        if verdict is None:  # hidden by moderation, or empty: what was stored stands
            return None
        problems = list(verdict.problems)
        if formula_in_words(text, question.get("symbols")):
            problems.append("formula_in_words")
        return problems + signals

    why = problems_of("why_correct", data.get("why_correct", ""))
    if why is not None:
        data["why_correct_problems"] = why
    data["steps_problems"] = sorted({p for i in range(len(data.get("steps") or [])) for p in (found[f"steps.{i}"].problems if f"steps.{i}" in found else [])})
    kept = []
    for i, form in enumerate(data.get("wrong_forms") or []):
        if f"wrong_forms.{i}.latex" in found and not found[f"wrong_forms.{i}.latex"].ok:
            data.setdefault("dropped_wrong_forms", []).append({"latex": form.get("latex", ""), "reason": "held_back"})
            continue
        hint = problems_of(f"wrong_forms.{i}.hint", form.get("hint", ""))
        if hint is not None:
            form["hint_problems"] = hint
        kept.append(form)
    data["wrong_forms"] = kept
    return with_usability(data)


def json_copy(data):
    import json

    return json.loads(json.dumps(data))


def generate(make, question):
    """With a key: one blind call. Without: two, which must agree. Returns the data; data["derived_key"]
    is the LaTeX to use as the key ("" if none)."""
    if key_of(question):
        return {**make(), "derived_key": ""}
    first, second = make(), make()
    names = names_of(question)
    symbols = {positive(name) for name in names}
    a, b = read(first["model_answer"], set(names)), read(second["model_answer"], set(names))  # both read: clean() checked
    agreed = bool(equivalent(a, b, symbols)) and first["steps_valid"] and second["steps_valid"]
    first["second_call"] = {"model_answer": second["model_answer"], "steps_valid": second["steps_valid"], "agrees_with_first": agreed}
    if not agreed:
        return {**first, "derived_key": ""}
    first["agrees"] = True  # the key IS this answer
    return with_usability({**first, "derived_key": first["model_answer"]})


def settle_key(question, previous, result, rehash):
    """The AI-written-key bookkeeping, after the call (or the reuse) for one algebra question.

    - a new derived key fills the empty answer, is recorded as ai_key (unconfirmed), and the hash is
      recomputed with it, so the next Save with the same key makes no call
    - an ai_key is carried over while the answer still equals it; the author's ai_key_confirmed sticks
    - an edited key is the author's: ai_key is dropped
    """
    result = dict(result)
    data = result.get("data") or {}
    derived = data.get("derived_key") or ""
    if result.get("status") == "ok" and derived and not key_of(question):
        question["answer"] = derived
        result.update(ai_key=derived, ai_key_confirmed=False, source_hash=rehash())
        return result
    ai_key = previous.get("ai_key") or result.get("ai_key")
    if ai_key and key_of(question) == ai_key:
        confirmed = bool(previous.get("ai_key_confirmed") or result.get("ai_key_confirmed") or question.get("ai_key_confirmed") is True)
        result.update(ai_key=ai_key, ai_key_confirmed=confirmed)
    else:
        result.pop("ai_key", None)
        result.pop("ai_key_confirmed", None)
    return result


def warnings_for(index, question, result, warning):
    """The algebra warnings, on top of the shared ones (failed call, injection, moderation)."""
    found = []
    data = result.get("data") or {}
    if result.get("status") == "failed" and result.get("error") == "model_answer_unreadable":
        found.append(warning(index, "answer", messages.ALGEBRA_AI_ANSWER_UNREADABLE))
    if not key_of(question):
        found.append(warning(index, "answer", messages.ALGEBRA_KEY_NOT_DERIVED))
    elif data.get("agrees") is False:
        found.append(warning(index, "answer", messages.ALGEBRA_KEY_DISAGREES))
    if result.get("ai_key") and key_of(question) == result["ai_key"] and not result.get("ai_key_confirmed"):
        found.append(warning(index, "answer", messages.ALGEBRA_AI_KEY))
    return found


def question_texts(question):
    """The author's text the model read: screened for injection."""
    return [question["prompt"], question.get("setup_instructions") or ""]
