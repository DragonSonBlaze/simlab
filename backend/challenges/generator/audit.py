"""Pass B of the evaluator: audit the chosen questions with the answer in front of the model (EVALUATE_CALL §4).

One call for every slot's leader plus the challenge as a whole. The model sees the key, the feedback, the
generator's claims (to check against the card, never as reasons to grade higher) and the blind student's
answer beside it. It grades each part against a fixed list of criteria, each checked yes, no or unsure with a
quote, in this order: checks, reason, grade, confidence, fix (explain, then decide). Code makes every decision
from that (verdict.py): the model grades, code decides.

Everything the model returns is checked by code; the table of checks is in coverage.py (§8).
"""

from dataclasses import dataclass, field

from django.conf import settings

from .. import llm
from . import criteria, policies, safety, solve
from . import schema as gschema

STAGE = "evaluate_audit"
GRADES = range(1, 11)
MET = criteria.MET
AGREED, DISAGREED, COULDNT_COMPARE, IN_SUBSTANCE = solve.AGREED, solve.DISAGREED, solve.COULDNT_COMPARE, solve.IN_SUBSTANCE
NOT_AGREED = ("key_right", "blind_right", "both_defensible", "neither_right")


# --- What pass B receives (§4.1) ------------------------------------------------------------------------------


def key_of(cand):
    """The intended answer, as the auditor reads it: an option number (the generator's own numbering), a LaTeX
    expression, or the rubric points and references of a written question."""
    q = cand.question
    if cand.answer_type == "choice":
        return q["answer"]
    if cand.answer_type == "algebra":
        return q["answer"]
    return {"points": [line for line in q["rubric"].split("\n") if line.strip()], "references": list(q["answer"])}


def claims_of(cand, plan):
    """What the generator said about this question: its facts (with their card quotes), scenario, the idea behind
    each wrong option, why the right one is right, its derivation. Claims to check, never reasons to grade higher."""
    c = cand.candidate
    facts = {f["id"]: f for f in plan.get("facts", []) if isinstance(f, dict) and "id" in f}
    claims = {
        "facts": [{"id": i, "fact": facts[i]["fact"], "quote": facts[i]["quote"]} for i in c.get("facts_used", []) if i in facts],
        "scenario": c["scenario"],
    }
    if cand.answer_type == "choice":
        claims["misconceptions"] = [option["misconception"] for option in c["choice"]["options"]]
        claims["why_right"] = c["choice"]["why_right"]
    elif cand.answer_type == "algebra":
        claims["derivation"] = list(c["algebra"]["derivation"])
    else:
        claims["point_facts"] = [row["fact"] for row in c["text"]["points"]]
    return claims


def without_placeholders(value):
    """A copy of `value` with every text pass A's guard held back (policies.HELD_BACK) turned into "", and the dict
    that held it marked "withheld": true, so pass B never reads the placeholder as the blind student's words."""
    if isinstance(value, list):
        return [without_placeholders(item) for item in value]
    if not isinstance(value, dict):
        return value
    out, held = {}, False
    for key, item in value.items():
        if item == policies.HELD_BACK:
            out[key], held = "", True
        elif isinstance(item, list) and policies.HELD_BACK in item:
            out[key], held = ["" if text == policies.HELD_BACK else without_placeholders(text) for text in item], True
        else:
            out[key] = without_placeholders(item)
    if held:
        out["withheld"] = True
    return out


def blind_view(cand, entry):
    """Pass A's result for this question, in the generator's own numbering: what the blind student answered, the
    facts it used (the card quotes code could find), and its three reports. Text pass A's guard held back is
    not passed on: it is "" with "withheld": true on the part that held it."""
    answer = entry["answer"]
    if cand.answer_type == "choice":
        shown = {"pick": answer["pick"], "text": cand.question["choices"][answer["pick"]]}
    elif cand.answer_type == "algebra":
        shown = {"expression": answer["expression"]}
    else:
        shown = {"written": answer["written"]}
    return without_placeholders(
        {
            "answer": shown,
            "answer_confidence": entry["answer_confidence"],
            "facts": [{"fact": f["fact"], "source": f["source"], "quote": f["quote"], "quote_found": f["verified"]} for f in entry["facts"]],
            "work": list(entry["work"]),
            "reports": entry["reports"],
        }
    )


def warnings_of(cand, challenge_signals=()):
    """The gate's warnings, the injection signals in this question's student text, and in the challenge's."""
    found = list(cand.warnings)
    found += [f"possible instruction in the {s['where']} ({s['signal']})" for s in cand.signals]
    found += list(challenge_signals)
    return found


def goal_of(cand, plan):
    goals = plan.get("learning_goals") if isinstance(plan.get("learning_goals"), list) else []
    number = cand.candidate.get("goal")
    ok = isinstance(number, int) and not isinstance(number, bool) and 1 <= number <= len(goals)
    return {"number": number, "text": goals[number - 1]} if ok else None


def sim_of(cand):
    """What the question sets and uses on the sim, as the generator wrote it (the controls it left null dropped):
    pass B checks it against the card and the question's steps. Pass A is never sent it (it solves from what a
    student sees)."""
    c = cand.candidate
    return {"sim_setup": c["sim_setup"], "controls_used": c["controls_used"], "observes": c["observes"], "measured_with": c["measured_with"]}


def audit_item(cand, plan, entry, challenge_signals=()):
    q = cand.question
    return {
        "id": cand.id,
        "key": key_of(cand),
        "options": [{"option": i, "text": text, "feedback": q["choice_feedback"][i]} for i, text in enumerate(q["choices"])] if cand.answer_type == "choice" else [],
        "goal": goal_of(cand, plan),
        "sim": sim_of(cand),
        "symbols": list(q["symbols"]) if cand.answer_type == "algebra" else [],
        "generator_claims": claims_of(cand, plan),
        "blind": blind_view(cand, entry),
        "comparison": entry["comparison"],
        "warnings": warnings_of(cand, challenge_signals),
    }


def payload(card, plan, cands, audited, chosen, entries, challenge_signals=()):
    """What pass B receives: pass A's payload (the chosen and audited questions only, with the options in the
    generator's own order) and, for each question audited, the key, the options with their feedback, the goal, the
    symbols, the generator's claims, pass A's result and code's comparison and the warnings; then the chosen ids.

    `entries` is pass A's checked entries by candidate id."""
    ids = {c.id for c in audited} | {c.id for c in chosen}
    shown = [c for c in cands if c.id in ids]
    return {
        "simulation": solve.simulation_block(card),
        "challenge": solve.challenge_block(plan),
        "candidates": [solve.candidate_view(c, shuffled=False) for c in shown],
        "audit": [audit_item(c, plan, entries[c.id], challenge_signals) for c in audited],
        "chosen": [c.id for c in chosen],
    }


# --- What pass B returns (§4.2, §4.3) -------------------------------------------------------------------------


def part_schema():
    """One part shape, reused in arrays, with `part` and `criterion` as enums: per-part objects would come to about
    100 properties, at the strict-mode limit. Checks, then reason, then grade, then confidence, then fix."""
    string, array, obj = gschema.string, gschema.array, gschema.obj
    return obj(
        part={"type": "string", "enum": list(criteria.PARTS)},
        checks=array(obj(criterion={"type": "string", "enum": criteria.ALL_CRITERIA}, met={"type": "string", "enum": list(MET)}, quote=string())),
        reason=string(),
        grade={"type": "integer"},
        confidence={"type": "string", "enum": list(criteria.CONFIDENCES)},
        fix=string(),
    )


def reply_schema(audited_ids, chosen_ids):
    """Strict structured output. `id` is an enum of the audited ids and a pair's ids are an enum of the chosen ones.
    Reply, question, option, part, check: five levels deep."""
    string, array, obj = gschema.string, gschema.array, gschema.obj
    # No question to audit (every slot's leader is gone and only the challenge is re-graded): strict mode refuses an
    # empty enum, so the id is plain text and the validator insists on an empty list.
    ids = {"type": "string", "enum": list(audited_ids)} if audited_ids else string()
    return obj(
        questions=array(
            obj(
                id=ids,
                resolution={"type": "string", "enum": list(criteria.RESOLUTIONS)},
                parts=array(part_schema()),
                options=array(obj(option={"type": "integer"}, type={"type": "string", "enum": list(criteria.OPTION_TYPES)}, parts=array(part_schema()))),
                overall_feedback=string(),
            )
        ),
        challenge=obj(
            parts=array(part_schema()),
            pairs=array(
                obj(
                    ids=array({"type": "string", "enum": list(chosen_ids)}),
                    problem={"type": "string", "enum": list(criteria.PAIR_PROBLEMS)},
                    quote=string(),
                    why=string(),
                )
            ),
        ),
    )


def part_problem(part, names, answer_type, *, right=False):
    """Why a part is wrong, "" when it is fine: a criterion that isn't one of its own, or a grade that isn't a whole
    number from 1 to 10. A criterion left out or named twice is not a reason to refuse the reply: criteria.band_checks
    counts a missing one as unsure (and the report says so) and a repeated one once."""
    wanted = [name for name, _ in criteria.criteria_for(names, answer_type, right=right)]
    extra = sorted({check["criterion"] for check in part["checks"] if check["criterion"] not in wanted})
    if extra:
        return f"{names} may check only {', '.join(wanted)} (not allowed: {', '.join(extra)})"
    if part["grade"] not in GRADES:
        return f"{names}'s grade must be a whole number from 1 to 10"
    return ""


def parts_problem(parts, wanted, answer_type, *, right=False):
    """Why a list of parts is wrong: each wanted part exactly once, with its own criteria and a grade 1-10."""
    names = [part["part"] for part in parts]
    if sorted(names) != sorted(wanted):
        missing = [n for n in wanted if n not in names]
        return f"the parts must be exactly {', '.join(wanted)}" + (f" (missing {', '.join(missing)})" if missing else "")
    for part in parts:
        problem = part_problem(part, part["part"], answer_type, right=right)
        if problem:
            return problem
    return ""


def resolution_problem(comparison, resolution):
    """The resolution must agree with code's comparison: agreed means agreed; a disagreement or a comparison that
    couldn't be made has one of the four others; a written question (in_substance) has any of the five."""
    if comparison == AGREED:
        return "" if resolution == "agreed" else "the comparison agreed, so the resolution must be agreed"
    if comparison in (DISAGREED, COULDNT_COMPARE):
        return "" if resolution in NOT_AGREED else f"the comparison was {comparison}, so the resolution must be one of {', '.join(NOT_AGREED)}"
    return ""


def validator(audited, chosen):
    """validate(result) for complete_json: a ValueError means malformed, which gets one retry.

    The reply matches the schema; every audited id appears once; each question has each required part once, each
    part only its own criteria (one left out counts as unsure), each grade a whole number 1-10; the resolution agrees with code's comparison;
    a choice question has one entry per option, a written or algebra one has none; the challenge has its three
    parts; a pair names two different chosen ids. `audited` is [(Cand, comparison)]."""
    by_id = {cand.id: (cand, comparison) for cand, comparison in audited}
    chosen_ids = [cand.id for cand in chosen]
    schema = reply_schema(list(by_id), chosen_ids)

    def validate(result):
        issues = gschema.check(result, schema)
        if issues:
            raise ValueError("; ".join(issue.message for issue in issues[:3]))
        seen = [q["id"] for q in result["questions"]]
        unknown = [i for i in dict.fromkeys(seen) if i not in by_id]
        if unknown:
            raise ValueError(f"{', '.join(unknown)} wasn't sent to be audited")
        repeated = sorted({i for i in seen if seen.count(i) > 1})
        if repeated:
            raise ValueError(f"{', '.join(repeated)} audited twice")
        missing = [i for i in by_id if i not in seen]
        if missing:
            raise ValueError(f"{', '.join(missing)} not audited")
        for question in result["questions"]:
            cand, comparison = by_id[question["id"]]
            problem = question_problem(question, cand, comparison)
            if problem:
                raise ValueError(f"{cand.id}: {problem}")
        problem = parts_problem(result["challenge"]["parts"], list(criteria.CHALLENGE_PARTS), "choice")
        if problem:
            raise ValueError(f"challenge: {problem}")
        for pair in result["challenge"]["pairs"]:
            if len(pair["ids"]) != 2 or pair["ids"][0] == pair["ids"][1]:
                raise ValueError("a pair must name two different chosen questions")

    return validate


def question_problem(question, cand, comparison):
    """Why one audited question's entry is wrong, "" when it is right."""
    problem = resolution_problem(comparison, question["resolution"])
    if problem:
        return problem
    problem = parts_problem(question["parts"], criteria.required_parts(cand.answer_type), cand.answer_type)
    if problem:
        return problem
    options = question["options"]
    if cand.answer_type != "choice":
        return "a question that isn't multiple choice has no options to grade" if options else ""
    count = len(cand.question["choices"])
    if sorted(o["option"] for o in options) != list(range(count)):
        return f"options must have one entry for each option, numbered 0 to {count - 1}"
    for option in options:
        right = option["option"] == cand.question["answer"]
        problem = parts_problem(option["parts"], list(criteria.OPTION_PARTS), cand.answer_type, right=right)
        if problem:
            return f"option {option['option']}: {problem}"
    return ""


# --- The call -------------------------------------------------------------------------------------------------


@dataclass
class AuditResult:
    ok: bool
    error: str = ""  # the short code when it failed
    reply: dict = field(default_factory=dict)  # the validated reply, as the model wrote it (verdict.py reads it)
    payload: dict = field(default_factory=dict)  # what was sent, for the report


def run(card, plan, cands, audited, chosen, entries, challenge_signals=(), *, challenge=None, eval_run=None):
    """Pass B: one call for `audited` (the Cands to grade) and the challenge parts for `chosen`. Never raises: a
    failed call is `ok=False` with its code, and those questions are then "not evaluated" (§6.5).

    `entries` is pass A's entries by id; every audited candidate needs one."""
    sent = {}
    try:
        sent = payload(card, plan, cands, audited, chosen, entries, challenge_signals)
        result = llm.complete_json(
            STAGE,
            llm.load_prompt(settings.LLM_STAGES[STAGE]["prompt"]),
            sent,
            reply_schema([c.id for c in audited], [c.id for c in chosen]),
            validate=validator([(c, entries[c.id]["comparison"]) for c in audited], chosen),
            challenge=challenge,
            eval_run=eval_run,
        )
        return AuditResult(ok=True, reply=result, payload=sent)
    except llm.LLMError as error:
        return AuditResult(ok=False, error=str(error), payload=sent)
    except Exception as exc:
        if not safety.net_on():
            raise
        safety.log_crash("pass B", exc)
        return AuditResult(ok=False, error=f"{safety.INTERNAL}: {safety.describe(exc)}", payload=sent)
