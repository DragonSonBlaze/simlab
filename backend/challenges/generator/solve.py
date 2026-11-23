"""Pass A of the evaluator: answer every candidate question blind (EVALUATE_CALL §3).

One call for every candidate that passed the gate. The model sees what a student sees (the card, the challenge,
each question with its options shuffled) and never a key, feedback, misconception, rubric point, reference,
derivation, the generator's facts, its scenario or its meta, at any depth. Code then reads the reply: it verifies
the quotes, maps a pick back through the shuffle and compares the answer with the key (choice and algebra), and
passes the result to pass B. Pass A's answer is never trusted: it is one more independent route to the key.

Everything the model returns is checked by code; the table of checks is in coverage.py (§8).
"""

import json
import random
from dataclasses import dataclass, field

from django.conf import settings

from .. import llm
from ..grading.algebra.compare import equivalent, evaluable
from ..grading.algebra.parse import Unreadable, positive, read, symbol_name
from ..guardrails.injection import screen
from ..guardrails.output import OutputItem
from . import gate, policies, safety
from . import schema as gschema
from .convert import question_payload, without_unset
from .criteria import Verifier

STAGE = "evaluate_solve"
SOURCES = ("card", "sim", "general")
MET = ("yes", "no", "unsure")
CONFIDENCES = ("high", "medium", "low")
MAX_WORK_LINES = 4
AGREED, DISAGREED, COULDNT_COMPARE, IN_SUBSTANCE = "agreed", "disagreed", "couldnt_compare", "in_substance"


@dataclass
class Cand:
    """One candidate that passed the gate, as the evaluator carries it."""

    id: str  # "c1", "c2", ... in slot order, over the candidates that passed
    slot: int  # 1-based
    index: int  # its place among the slot's candidates in the reply
    answer_type: str
    candidate: dict  # the reply's candidate, with the unset controls dropped
    question: dict  # the author API's question (convert.question_payload)
    warnings: list = field(default_factory=list)  # the gate's warnings, as text
    signals: list = field(default_factory=list)  # [{"where", "signal"}]: injection phrases found in its student text
    permutation: list = field(default_factory=list)  # shown[i] = original[permutation[i]] (choice only)

    @property
    def shown_options(self):
        options = self.question["choices"]
        return [options[i] for i in self.permutation]


def permutation_for(seed, cand_id, count):
    """The shuffle of one question's options: seeded by the run's seed and the candidate's id, so it is the same
    every time and nobody has to store it to reproduce it (it is recorded anyway)."""
    order = list(range(count))
    random.Random(f"{seed}/{cand_id}").shuffle(order)
    return order


def student_texts(question):
    """(where, text) of everything a student reads in a question, for the injection screen."""
    found = [("prompt", question["prompt"]), ("setup_instructions", question["setup_instructions"])]
    found += [(f"options.{i}", text) for i, text in enumerate(question["choices"])]
    found += [(f"feedback.{i}", text) for i, text in enumerate(question["choice_feedback"])]
    return found


def injection_signals(question):
    """Level (a)'s screen over a generated question's student text: untrusted, since an injection in the author's
    topic can come through generation. A hit is recorded and passed to pass B as a warning; it never blocks."""
    return [{"where": where, "signal": name} for where, text in student_texts(question) for name in screen(text)]


def make_cands(reply, slots, gated, seed):
    """Every candidate that passed the gate, as Cands with ids c1, c2, ... in slot order.

    `gated` is gate.check_reply's answer: {"plan": ..., "slots": [[results of each candidate] per slot]}. A candidate
    passed when it has no reject. A slot the reply or the gate doesn't cover contributes nothing."""
    found = []
    entries = reply.get("slots") if isinstance(reply, dict) and isinstance(reply.get("slots"), list) else []
    results = gated.get("slots") if isinstance(gated, dict) and isinstance(gated.get("slots"), list) else []
    for number, (entry, outcomes) in enumerate(zip(entries, results), start=1):
        candidates = entry.get("candidates") if isinstance(entry, dict) else None
        if not isinstance(candidates, list) or not isinstance(outcomes, list):
            continue
        slot = slots[number - 1] if number <= len(slots) and isinstance(slots[number - 1], dict) else {}
        for index, (candidate, outcome) in enumerate(zip(candidates, outcomes)):
            if not isinstance(candidate, dict) or gate.rejected(outcome):
                continue
            kind = slot.get("answer_type")
            cand_id = f"c{len(found) + 1}"
            question = question_payload(candidate, kind)
            cand = Cand(
                id=cand_id,
                slot=number,
                index=index,
                answer_type=kind,
                candidate=without_unset(candidate),
                question=question,
                warnings=[str(r) for r in gate.warnings(outcome)],
                signals=injection_signals(question),
            )
            if kind == "choice":
                cand.permutation = permutation_for(seed, cand_id, len(question["choices"]))
            found.append(cand)
    return found


# --- What pass A receives (§3.1) -----------------------------------------------------------------------------


def simulation_block(card):
    """The card as the brief builds it. physics_model is sent whole (the model needs it to solve)."""
    return {
        "title": card.title,
        "description": card.description,
        "controls": card.controls,
        "observables": card.observables,
        "physics_model": card.physics_model,
    }


def challenge_block(plan):
    plan = plan if isinstance(plan, dict) else {}
    goals = plan.get("learning_goals")
    return {
        "title": plan.get("title") if isinstance(plan.get("title"), str) else "",
        "statement": plan.get("statement") if isinstance(plan.get("statement"), str) else "",
        "learning_goals": [g for g in goals if isinstance(g, str)] if isinstance(goals, list) else [],
    }


def candidate_view(cand, *, shuffled):
    """A question as a student sees it. Pass A gets the options shuffled; pass B, in the generator's own order."""
    q = cand.question
    return {
        "id": cand.id,
        "slot": cand.slot,
        "answer_type": cand.answer_type,
        "kind": q["kind"],
        "setup_instructions": q["setup_instructions"],
        "prompt": q["prompt"],
        "options": (cand.shown_options if shuffled else list(q["choices"])) if cand.answer_type == "choice" else [],
        "symbols": list(q["symbols"]) if cand.answer_type == "algebra" else [],
    }


def payload(card, plan, cands):
    """What pass A receives: the card, the challenge, every candidate. Never a key (no answer, rubric, reference
    or derivation), feedback, misconception, why_right, the generator's facts, scenario or meta."""
    return {
        "simulation": simulation_block(card),
        "challenge": challenge_block(plan),
        "candidates": [candidate_view(cand, shuffled=True) for cand in cands],
    }


# --- What pass A returns (§3.2) -------------------------------------------------------------------------------


def reply_schema(ids):
    """Strict structured output; `id` is an enum of the ids sent. Field order is the order the model writes:
    the facts it needs, its working, its answer, then the three reports, each with its reason before its yes/no."""
    string, array, obj, nullable = gschema.string, gschema.array, gschema.obj, gschema.nullable
    met = {"type": "string", "enum": list(MET)}
    return obj(
        candidates=array(
            obj(
                id={"type": "string", "enum": list(ids)},
                facts_needed=array(obj(fact=string(), source={"type": "string", "enum": list(SOURCES)}, quote=string())),
                work=array(string()),
                pick=nullable({"type": "integer"}),
                expression=nullable(string()),
                written=nullable(string()),
                answer_confidence={"type": "string", "enum": list(CONFIDENCES)},
                one_answer=obj(reason=string(), met=met, other_answers=array(string())),
                doable=obj(reason=string(), met=met, blocked_step=string()),
                clear=obj(reason=string(), met=met, quote=string()),
            )
        )
    )


def validator(cands):
    """validate(result) for complete_json: a ValueError means malformed, which gets one retry.

    The reply matches the schema (the fake client in a test doesn't enforce it, and a real reply could still
    surprise); every id sent appears exactly once; and the answer field for the question's type is filled and
    the other two are null."""
    by_id = {cand.id: cand for cand in cands}
    schema = reply_schema(list(by_id))

    def validate(result):
        issues = gschema.check(result, schema)
        if issues:
            raise ValueError("; ".join(issue.message for issue in issues[:3]))
        seen = [item["id"] for item in result["candidates"]]
        repeated = sorted({i for i in seen if seen.count(i) > 1})
        if repeated:
            raise ValueError(f"{', '.join(repeated)} answered twice")
        missing = [i for i in by_id if i not in seen]
        if missing:
            raise ValueError(f"{', '.join(missing)} not answered")
        for item in result["candidates"]:
            problem = answer_problem(item, by_id[item["id"]])
            if problem:
                raise ValueError(f"{item['id']}: {problem}")

    return validate


def answer_problem(item, cand):
    """Why this entry's answer field is wrong for the question's type, "" when it is right."""
    pick, expression, written = item["pick"], item["expression"], item["written"]
    if cand.answer_type == "choice":
        count = len(cand.question["choices"])
        if pick is None or isinstance(pick, bool) or not 0 <= pick < count:
            return f"pick must be an option number from 0 to {count - 1}"
        return "expression and written must be null" if expression is not None or written is not None else ""
    if cand.answer_type == "algebra":
        if not isinstance(expression, str) or not expression.strip():
            return "expression must be filled"
        return "pick and written must be null" if pick is not None or written is not None else ""
    if not isinstance(written, str) or not written.strip():
        return "written must be filled"
    return "pick and expression must be null" if pick is not None or expression is not None else ""


# --- Is pass A's answer the key? (§3.3) -----------------------------------------------------------------------


def compare(cand, item):
    """agreed, disagreed or couldnt_compare (choice and algebra); in_substance for a written question, which
    code doesn't compare: pass B judges whether the blind answer says what the references say.

    Algebra reads both with level (a)'s reader (which takes the right-hand side of one "=") and compares them
    with its equivalence check. grade() and grade_algebra_detailed are never called: on a wrong answer they can
    make an LLM call."""
    if cand.answer_type == "text":
        return IN_SUBSTANCE
    if cand.answer_type == "choice":
        pick = cand.permutation[item["pick"]]
        return AGREED if pick == cand.question["answer"] else DISAGREED
    names = [symbol_name(symbol) for symbol in cand.question["symbols"]]
    if None in names:
        return COULDNT_COMPARE
    allowed = set(names)
    try:
        key = read(cand.question["answer"], allowed)
        given = read(item["expression"], allowed)
        symbols = {positive(name) for name in names}
        if not evaluable(given, symbols):  # a value it can't take (it divides by zero) isn't a wrong answer, it's unreadable
            return COULDNT_COMPARE
        return AGREED if equivalent(given, key, symbols) else DISAGREED
    except Unreadable:
        return COULDNT_COMPARE
    except Exception as exc:  # the reader is level (a)'s: an expression it chokes on is one we couldn't compare
        if not safety.net_on():
            raise
        safety.log_crash("the algebra comparison", exc)
        return COULDNT_COMPARE


def read_item(cand, item, card):
    """One entry of the reply, checked by code: facts verified, quotes found, the comparison, the texts guarded.

    The quote of a card fact must be found on the card (as G14); `blocked_step` must be in the steps when
    doable is no; `clear.quote` must be in the question when clear is no. A quote code can't find leaves the
    report unverified: it is kept, marked, and pass B is told."""
    q = cand.question
    card_facts = [(i, f) for i, f in enumerate(item["facts_needed"]) if f["source"] == "card"]
    bad = gate.fact_problems([{"id": str(i), "quote": f["quote"]} for i, f in card_facts], card)
    facts = []
    for i, f in enumerate(item["facts_needed"]):
        verified = None if f["source"] != "card" else str(i) not in bad
        facts.append({"fact": f["fact"], "source": f["source"], "quote": f["quote"] if verified else "", "verified": verified})
    steps = Verifier(q["setup_instructions"])
    in_question = Verifier(q["prompt"], q["setup_instructions"], q["choices"], q["symbols"])
    doable, clear, one = item["doable"], item["clear"], item["one_answer"]
    reports = {
        "one_answer": {"reason": one["reason"], "met": one["met"], "other_answers": list(one["other_answers"])},
        "doable": {"reason": doable["reason"], "met": doable["met"], "blocked_step": doable["blocked_step"], "verified": steps(doable["blocked_step"]) if doable["met"] == "no" else None},
        "clear": {"reason": clear["reason"], "met": clear["met"], "quote": clear["quote"], "verified": in_question(clear["quote"]) if clear["met"] == "no" else None},
    }
    for name in ("doable", "clear"):
        if reports[name]["verified"] is False:
            reports[name]["quote" if name == "clear" else "blocked_step"] = ""  # words code can't find aren't shown as quoted
    answer = {"pick_shown": item["pick"], "expression": item["expression"], "written": item["written"]}
    if cand.answer_type == "choice":
        answer["pick"] = cand.permutation[item["pick"]]  # the original option number, through the shuffle
    record = {
        "id": cand.id,
        "facts": facts,
        "work": [line for line in item["work"] if isinstance(line, str)][:MAX_WORK_LINES],
        "work_lines_sent": len(item["work"]),
        "answer": answer,
        "answer_confidence": item["answer_confidence"],
        "reports": reports,
        "comparison": compare(cand, item),
        "unverified": [f"fact {i + 1}" for i, f in enumerate(facts) if f["verified"] is False]
        + [name for name in ("doable", "clear") if reports[name]["verified"] is False],
    }
    record["yes_count"] = sum(report["met"] == "yes" for report in reports.values())
    return guard_item(record)


def guard_item(record):
    """Pass A's texts through the output guard with the author policies (moderate=False). A text that fails is
    held back (policies.HELD_BACK); nothing else about the entry changes."""
    items = []
    for i, fact in enumerate(record["facts"]):
        items.append(OutputItem(f"facts.{i}.fact", fact["fact"], policies.SOLVE_FACT))
    for i, line in enumerate(record["work"]):
        items.append(OutputItem(f"work.{i}", line, policies.SOLVE_WORK))
    answer, reports = record["answer"], record["reports"]
    items.append(OutputItem("answer.expression", answer["expression"], policies.SOLVE_EXPRESSION))
    items.append(OutputItem("answer.written", answer["written"], policies.SOLVE_WRITTEN))
    for name, report in reports.items():
        items.append(OutputItem(f"{name}.reason", report["reason"], policies.SOLVE_REASON))
    for i, other in enumerate(reports["one_answer"]["other_answers"]):
        items.append(OutputItem(f"one_answer.other_answers.{i}", other, policies.SOLVE_OTHER_ANSWER))
    shown, held = policies.guard_texts(items)
    for i, fact in enumerate(record["facts"]):
        fact["fact"] = shown.get(f"facts.{i}.fact", "")
    record["work"] = [shown.get(f"work.{i}", "") for i in range(len(record["work"]))]
    answer["expression"] = shown.get("answer.expression", "") if answer["expression"] else answer["expression"]
    answer["written"] = shown.get("answer.written", "") if answer["written"] else answer["written"]
    for name, report in reports.items():
        report["reason"] = shown.get(f"{name}.reason", "")
    reports["one_answer"]["other_answers"] = [shown.get(f"one_answer.other_answers.{i}", "") for i in range(len(reports["one_answer"]["other_answers"]))]
    record["held_back"] = sorted(held)
    return record


# --- The call -------------------------------------------------------------------------------------------------


@dataclass
class SolveResult:
    ok: bool
    error: str = ""  # the short code when it failed: timeout, rate_limit, bad_json, invalid: ..., incomplete:...
    entries: dict = field(default_factory=dict)  # candidate id -> the checked entry (read_item)
    payload: dict = field(default_factory=dict)  # what was sent, for the report
    reply_excerpt: str = ""  # when the call failed validation after its retry: the last reply, cut short (never kept for a call that worked)


EXCERPT_CHARS = 4000


def excerpt(reply):
    """A failed reply as text, cut to EXCERPT_CHARS, for the report (never kept for a call that worked)."""
    text = json.dumps(reply, ensure_ascii=False)
    return text if len(text) <= EXCERPT_CHARS else text[:EXCERPT_CHARS] + "..."


def run(card, plan, cands, *, challenge=None, eval_run=None):
    """Pass A: one call for every candidate. Never raises: a failed call (a timeout, a rate limit, a reply still
    malformed after its one retry, a reply cut off) is `ok=False` with the code, and every question is then "not
    evaluated" (§6.5). No candidates: no call, `ok=True` with no entries."""
    if not cands:
        return SolveResult(ok=True)
    sent = payload(card, plan, cands)
    last = {}

    def validate(result):
        last["reply"] = result  # the reply of the latest attempt that reached the validator
        check(result)

    try:
        check = validator(cands)
        result = llm.complete_json(
            STAGE,
            llm.load_prompt(settings.LLM_STAGES[STAGE]["prompt"]),
            sent,
            reply_schema([cand.id for cand in cands]),
            validate=validate,
            challenge=challenge,
            eval_run=eval_run,
        )
        by_id = {cand.id: cand for cand in cands}
        return SolveResult(ok=True, entries={item["id"]: read_item(by_id[item["id"]], item, card) for item in result["candidates"]}, payload=sent)
    except llm.LLMError as error:
        # Only a failure of the validator (its message starts "invalid:") has a reply worth keeping.
        kept = excerpt(last["reply"]) if "reply" in last and str(error).startswith("invalid:") else ""
        return SolveResult(ok=False, error=str(error), payload=sent, reply_excerpt=kept)
    except Exception as exc:
        if not safety.net_on():
            raise
        safety.log_crash("pass A", exc)
        return SolveResult(ok=False, error=f"{safety.INTERNAL}: {safety.describe(exc)}", payload=sent)
