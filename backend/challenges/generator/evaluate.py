"""The evaluator, end to end: pass A, the pick, pass B, the twins, the challenge (EVALUATE_CALL §3-§6).

```
candidates that passed the gate
   -> pass A    solve blind, one call for all of them
   -> the pick  per slot, rank the candidates (agreed first, then pass A's reports, then gate warnings)
   -> pass B    audit every slot's leader and grade the challenge, one call
   -> twins     a dropped leader's twin is audited in one more call (all twins together, the challenge re-graded)
   -> the challenge kept or dropped; an empty slot stays empty, with its reasons
```

At most one pass A call and two pass B calls. Nothing broken reaches the author's form: this replaces D5, which
kept the better of two rejected candidates "needing attention". A question that was never audited shows as Review,
"not evaluated", never Strong (§6.5). No grade, drop or pick is taken from the model's words.
"""

from dataclasses import dataclass, field

from ..guardrails.injection import screen
from . import audit, gate, report, safety, solve, verdict
from .brief import Card
from .convert import challenge_payload

# The run's status
EVALUATED = "evaluated"
PASS_A_FAILED = "pass_a_failed"
PASS_B_FAILED = "pass_b_failed"
PLAN_UNUSABLE = "plan_unusable"
UNUSABLE_PLAN_CHECKS = {"G1", "G10", "G11", "G13", safety.INTERNAL}  # a plan reject that leaves nothing to evaluate: no call is made, the author regenerates


@dataclass
class Evaluation:
    """Everything one evaluator run produced; report.py turns it into the plain dict a run stores."""

    status: str = EVALUATED
    error: str = ""
    cfg: dict = field(default_factory=dict)
    seed: object = None
    simulation: object = None
    slots: list = field(default_factory=list)  # the request's slots
    plan: dict = field(default_factory=dict)
    cands: list = field(default_factory=list)  # every candidate that passed the gate (solve.Cand)
    gated: dict = field(default_factory=dict)
    challenge_signals: list = field(default_factory=list)
    solve: object = None  # solve.SolveResult
    audits: list = field(default_factory=list)  # [{"audited": [ids], "chosen": [ids], "result": AuditResult}]
    verdicts: dict = field(default_factory=dict)  # candidate id -> verdict.judge_question / not_evaluated
    leaders: dict = field(default_factory=dict)  # slot number -> candidate id (the first audited)
    slot_results: list = field(default_factory=list)
    challenge: dict = field(default_factory=dict)


def evaluate_report(simulation, reply, slots, gated, *, seed, challenge=None, eval_run=None):
    """evaluate(), then its report: the plain dict a run stores (report.py, EVALUATE_CALL §7)."""
    return report.make_report(evaluate(simulation, reply, slots, gated, seed=seed, challenge=challenge, eval_run=eval_run))


def rank_key(cand, entries):
    """How a candidate ranks within its slot (§6.3): pass A agreed with the key first, then more of pass A's
    three reports "yes", then fewer gate warnings, then candidate order. Without pass A: warnings, then order."""
    entry = entries.get(cand.id) if entries else None
    if entry is None:
        return (len(cand.warnings), cand.index)
    return (0 if entry["comparison"] == solve.AGREED else 1, -entry["yes_count"], len(cand.warnings), cand.index)


def ranked_by_slot(cands, entries):
    """{slot number: [Cand, best first]}, in slot order."""
    slots = {}
    for cand in cands:
        slots.setdefault(cand.slot, []).append(cand)
    return {number: sorted(found, key=lambda c: rank_key(c, entries)) for number, found in sorted(slots.items())}


def challenge_signals(plan):
    """Level (a)'s screen over the challenge's own text: an injection can come through the author's topic into the
    statement too. Recorded and passed to pass B as a warning on every question; never a block."""
    texts = [("title", plan.get("title")), ("statement", plan.get("statement"))]
    texts += [(f"learning goal {i + 1}", goal) for i, goal in enumerate(plan.get("learning_goals") or [])]
    return [f"possible instruction in the {where} ({name})" for where, text in texts if isinstance(text, str) for name in screen(text)]


def chosen_cands(run):
    """The Cands in the final set, one per kept slot, in slot order (the report's `chosen` ids, as objects)."""
    by_id = {cand.id: cand for cand in run.cands}
    return [by_id[r["chosen"]] for r in run.slot_results if r["chosen"] in by_id]


def author_payload(run):
    """The author API's challenge payload for a run (convert.challenge_payload): the plan's title, statement and
    goals and the chosen questions in slot order. None when the challenge was dropped: nothing reaches the author's
    form. A challenge pass B never graded is not dropped, so it is returned (its report says it was not evaluated)."""
    if run.status == PLAN_UNUSABLE or run.challenge.get("dropped", True):
        return None
    chosen = [(cand.candidate, cand.answer_type) for cand in chosen_cands(run)]
    return challenge_payload(getattr(run.simulation, "id", None), run.plan, chosen)


def plan_of(reply):
    return reply if isinstance(reply, dict) else {}


def evaluate(simulation, reply, slots, gated, *, seed, challenge=None, eval_run=None):
    """Run the evaluator on a generated reply that has been through the gate.

    `gated` is gate.check_reply's answer. Returns an Evaluation. Never raises: a failed call fails closed (§6.5), and
    an unexpected exception is logged and returned as status INTERNAL (the net is off while tests run)."""
    run = Evaluation(seed=seed, slots=slots if isinstance(slots, list) else [], gated=gated if isinstance(gated, dict) else {}, simulation=simulation)
    try:
        run.cfg = verdict.thresholds()
        run.plan = plan_of(reply)
        return evaluate_run(run, simulation, reply, challenge, eval_run)
    except Exception as exc:
        if not safety.net_on():
            raise
        safety.log_crash("the evaluator", exc)
        run.status, run.error = safety.INTERNAL, safety.describe(exc)
        return run


def evaluate_run(run, simulation, reply, challenge, eval_run):
    card = Card(simulation)
    plan = run.plan
    plan_rejects = [r for r in gate.rejected(run.gated.get("plan", [])) if r.check in UNUSABLE_PLAN_CHECKS]
    if plan_rejects:
        run.status, run.error = PLAN_UNUSABLE, "; ".join(str(r) for r in plan_rejects)
        finish(run, {}, {"why_not": "the plan can't be used"})
        return run

    run.cands = solve.make_cands(reply, run.slots, run.gated, run.seed)
    run.challenge_signals = challenge_signals(plan)
    by_id = {cand.id: cand for cand in run.cands}

    # Pass A: one call for every candidate that passed the gate
    run.solve = solve.run(card, plan, run.cands, challenge=challenge, eval_run=eval_run)
    entries = run.solve.entries if run.solve.ok else {}
    ranking = ranked_by_slot(run.cands, entries)
    run.leaders = {number: found[0].id for number, found in ranking.items()}
    leaders = [by_id[run.leaders[number]] for number in ranking]
    chosen = {number: by_id[run.leaders[number]] for number in ranking}  # slot number -> the Cand in the set now

    # The challenge's parts, as the latest pass B call graded them, and the set it graded them for
    state = {"reply": None, "graded": [], "why_not": ""}
    if not run.solve.ok:
        run.status = PASS_A_FAILED
        state["why_not"] = f"pass A failed ({run.solve.error})"
        for cand in leaders:
            run.verdicts[cand.id] = verdict.not_evaluated(cand, state["why_not"])
    elif leaders:
        # Pass B, call 1: every slot's leader, and the challenge
        first = call_audit(run, card, plan, leaders, leaders, entries, challenge, eval_run)
        if not first.ok:
            run.status = PASS_B_FAILED
            state["why_not"] = f"pass B failed ({first.error})"
            for cand in leaders:
                run.verdicts[cand.id] = verdict.not_evaluated(cand, state["why_not"])
        else:
            record(run, first, leaders, entries, card, plan)
            state.update(reply=first.reply["challenge"], graded=[c.id for c in leaders])
            dropped = [number for number, cand in chosen.items() if verdict.is_dropped(run.verdicts[cand.id])]
            if dropped:
                twin_step(run, card, plan, entries, ranking, chosen, dropped, state, challenge, eval_run)
    finish(run, chosen, state)
    return run


def call_audit(run, card, plan, audited, chosen, entries, challenge, eval_run):
    result = audit.run(card, plan, run.cands, audited, chosen, entries, run.challenge_signals, challenge=challenge, eval_run=eval_run)
    run.audits.append({"audited": [c.id for c in audited], "chosen": [c.id for c in chosen], "result": result})
    return result


def record(run, result, audited, entries, card, plan):
    """The verdict on every question one successful pass B call audited."""
    items = {item["id"]: item for item in result.reply["questions"]}
    for cand in audited:
        verify = verdict.verifier_for(cand, plan, card)
        run.verdicts[cand.id] = verdict.judge_question(cand, items[cand.id], entries[cand.id]["comparison"], verify, run.cfg)


def twin_step(run, card, plan, entries, ranking, chosen, dropped, state, challenge, eval_run):
    """A dropped leader's twin is audited in one more call, all such twins together, with the challenge re-graded
    for the new set. Updates `chosen` (a slot with nothing left is removed) and `state` in place.

    The challenge's parts are re-graded in this call, for the set sent. If a twin is then dropped too, the set
    the parts were graded for is no longer the set, and there is no third call: the challenge is "not evaluated"."""
    twins = []
    for number in dropped:
        rest = [c for c in ranking[number] if c.id != chosen[number].id]
        if rest:
            twins.append(rest[0])
            chosen[number] = rest[0]
        else:
            del chosen[number]  # nothing left in this slot: it stays empty
    new_set = [chosen[number] for number in sorted(chosen)]
    state.update(reply=None, graded=[])
    if not new_set:
        state["why_not"] = "no question is left to grade the challenge on"
        return
    second = call_audit(run, card, plan, twins, new_set, entries, challenge, eval_run)
    if not second.ok:
        run.status = PASS_B_FAILED
        state["why_not"] = f"pass B failed on the twins ({second.error})"
        for cand in twins:
            run.verdicts[cand.id] = verdict.not_evaluated(cand, state["why_not"])
        return
    record(run, second, twins, entries, card, plan)
    state.update(reply=second.reply["challenge"], graded=[c.id for c in new_set])
    for number in [n for n, cand in chosen.items() if cand in twins and verdict.is_dropped(run.verdicts[cand.id])]:
        del chosen[number]  # a twin dropped too: the slot is empty


# --- The slots and the challenge, from the verdicts -------------------------------------------------------------


def finish(run, chosen, state):
    """Fill the slot results and the challenge from what happened. `chosen` is {slot number: Cand} in the set now;
    `state` holds the challenge's parts as the last pass B call graded them and the ids of the set they were
    graded for."""
    gate_rejected = {}
    for number, outcomes in enumerate(run.gated.get("slots", []) if isinstance(run.gated.get("slots"), list) else [], start=1):
        for index, outcome in enumerate(outcomes if isinstance(outcomes, list) else []):
            bad = gate.rejected(outcome)
            if bad:
                gate_rejected.setdefault(number, []).append({"index": index, "reasons": [str(r) for r in bad]})
    ids_by_slot = {}
    for cand in run.cands:
        ids_by_slot.setdefault(cand.slot, []).append(cand.id)
    audited_ids = {i for call in run.audits for i in call["audited"]}

    results = []
    for number, slot in enumerate(run.slots, start=1):
        cand = chosen.get(number)
        result = {
            "slot": number,
            "answer_type": slot.get("answer_type") if isinstance(slot, dict) else None,
            "candidates": ids_by_slot.get(number, []),
            "audited": [i for i in ids_by_slot.get(number, []) if i in audited_ids],
            "gate_rejected": gate_rejected.get(number, []),
            "leader": run.leaders.get(number),
            "chosen": cand.id if cand else None,
        }
        if cand:
            found = run.verdicts[cand.id]
            result.update(status="kept", evaluated=found["evaluated"], overall=found["overall"], display=found["display"], set_by=found["set_by"], reasons=[])
        else:
            result.update(status="empty", evaluated=None, overall=None, display=None, set_by=[], reasons=empty_reasons(run, number, gate_rejected))
        results.append(result)
    run.slot_results = results

    final = [chosen[number] for number in sorted(chosen)]
    judged, why_not = None, state.get("why_not", "")
    if state.get("reply") is not None and final and sorted(state["graded"]) == sorted(c.id for c in final):
        judged = verdict.judge_challenge(state["reply"], final, run.plan, Card(run.simulation), run.cfg)
    elif state.get("reply") is not None and final:
        why_not = "the set of questions changed after the challenge was graded"
    empty = sum(1 for r in results if r["status"] == "empty")
    grade = judged["grade"] if judged else None
    dropped, reasons = verdict.challenge_decision(grade, empty, len(results), len(results) - empty, run.cfg)
    run.challenge = {
        "evaluated": judged is not None,
        "why_not_evaluated": "" if judged else (why_not or run.error),
        **(judged or {"parts": {}, "pairs": [], "grade": None, "set_by": [], "held_back": []}),
        "dropped": dropped,
        "reasons": reasons,
        "empty_slots": empty,
        "slots": len(results),
        "between": [str(r) for r in gate.check_between(run.plan, [c.candidate for c in final])] if final else [],  # G17, G18: reported, never acted on
        "display": "Dropped" if dropped else ("Kept" if judged else "Not evaluated"),
    }


def empty_reasons(run, number, gate_rejected):
    """Why a slot is empty: every candidate was rejected by the gate, or every candidate audited was dropped."""
    reasons = []
    for found in gate_rejected.get(number, []):
        reasons.append(f"candidate {found['index'] + 1} was rejected by the gate: " + "; ".join(found["reasons"]))
    for cand in run.cands:
        if cand.slot == number and cand.id in run.verdicts and verdict.is_dropped(run.verdicts[cand.id]):
            found = run.verdicts[cand.id]
            reasons.append(f"{cand.id} was dropped: overall {found['overall']}, set by {', '.join(found['set_by'])}")
    if not reasons and run.status == PLAN_UNUSABLE:
        reasons.append(f"the plan can't be used, so no candidate was evaluated: {run.error}")
    if not reasons:
        reasons.append("the slot has no candidate")
    return reasons
