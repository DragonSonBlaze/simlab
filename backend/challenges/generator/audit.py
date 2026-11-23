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

# The reply schema has 112 object properties, over call 1's limit (schema.MAX_OBJECT_PROPERTIES, 100, the older published
# limit). A one-off manual request on 2026-11-23 (a throwaway script, not kept; gpt-5.4-mini, strict mode, 16 output tokens)
# was accepted by OpenAI with HTTP 200 for this schema: 5 levels, 112 properties, 489 allowed values for six slots.
# So pass B's own check allows the measured size plus a small margin; call 1's limit is unchanged.
MAX_PROPERTIES = 120
NEEDS_OPTIONS = "choice"


def part_schema():
    """A graded part, the same shape wherever it is used and with no field naming it (the name of the field it sits in
    says which part it is): checks, then reason, then grade, then confidence, then fix."""
    string, array, obj = gschema.string, gschema.array, gschema.obj
    return obj(
        checks=array(obj(criterion={"type": "string", "enum": criteria.ALL_CRITERIA}, met={"type": "string", "enum": list(MET)}, quote=string())),
        reason=string(),
        grade={"type": "integer"},
        confidence={"type": "string", "enum": list(criteria.CONFIDENCES)},
        fix=string(),
    )


def reply_schema(audited_ids, chosen_ids):
    """Strict structured output with a named, required field for every part, so the model can't leave one out.

    A question is id, resolution, its five parts (answer, sim_can_show_it, sim_needed, question, value), options_as_a_set
    (null unless it's a choice question), options (null unless it's a choice question; else one {number, type, option,
    feedback} each), overall_feedback. The challenge is builds, fits_the_sim, goals_covered, pairs. `id` is an enum of the
    audited ids and a pair's ids are an enum of the chosen ones. Reply, question, option, part, check: five levels deep."""
    string, array, obj, nullable = gschema.string, gschema.array, gschema.obj, gschema.nullable
    # No question to audit (every slot's leader is gone and only the challenge is re-graded): strict mode refuses an
    # empty enum, so the id is plain text and the validator insists on an empty list.
    ids = {"type": "string", "enum": list(audited_ids)} if audited_ids else string()
    part = part_schema
    return obj(
        questions=array(
            obj(
                id=ids,
                resolution={"type": "string", "enum": list(criteria.RESOLUTIONS)},
                **{name: part() for name in criteria.QUESTION_PARTS},
                options_as_a_set=nullable(part()),
                options=nullable(
                    array(obj(number={"type": "integer"}, type={"type": "string", "enum": list(criteria.OPTION_TYPES)}, option=part(), feedback=part()))
                ),
                overall_feedback=string(),
            )
        ),
        challenge=obj(
            **{name: part() for name in criteria.CHALLENGE_PARTS},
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


# --- The reply, in the shape the rest of the evaluator reads -----------------------------------------------------


def named(name, part):
    """A graded part with its name as a field: the shape verdict.py reads."""
    return {"part": name, **part}


def internal(reply, answer_types):
    """The validated reply in the shape verdict.py reads: each question's `parts` a list of parts each with its `part`
    name, its `options` a list of {option, type, parts: [option, feedback]}, the challenge's `parts` likewise.

    `answer_types` is {audited id: answer type}. A question that isn't multiple choice keeps no options_as_a_set and no
    options, whatever the model wrote there (ignored, never a failure)."""
    questions = []
    for q in reply["questions"]:
        choice = answer_types[q["id"]] == NEEDS_OPTIONS
        parts = [named(name, q[name]) for name in criteria.QUESTION_PARTS]
        options = []
        if choice:
            parts.append(named(criteria.SET_PART, q[criteria.SET_PART]))
            options = [{"option": o["number"], "type": o["type"], "parts": [named(name, o[name]) for name in criteria.OPTION_PARTS]} for o in q["options"]]
        questions.append({"id": q["id"], "resolution": q["resolution"], "parts": parts, "options": options, "overall_feedback": q["overall_feedback"]})
    challenge = reply["challenge"]
    return {"questions": questions, "challenge": {"parts": [named(name, challenge[name]) for name in criteria.CHALLENGE_PARTS], "pairs": list(challenge["pairs"])}}


# --- The reply, checked ---------------------------------------------------------------------------------------


def resolution_problem(comparison, resolution):
    """The resolution must agree with code's comparison: agreed means agreed; a disagreement or a comparison that
    couldn't be made has one of the four others; a written question (in_substance) has any of the five."""
    if comparison == AGREED:
        return "" if resolution == "agreed" else "the comparison agreed, so the resolution must be agreed"
    if comparison in (DISAGREED, COULDNT_COMPARE):
        return "" if resolution in NOT_AGREED else f"the comparison was {comparison}, so the resolution must be one of {', '.join(NOT_AGREED)}"
    return ""


def part_problems(name, part, answer_type, *, right=False):
    """Every reason a part is wrong, [] when it is fine: a criterion that isn't one of its own, a grade that isn't a whole
    number from 1 to 10. A criterion left out or named twice is not a reason to refuse the reply: criteria.band_checks
    counts a missing one as unsure (and the report says so) and a repeated one once."""
    found = []
    wanted = [criterion for criterion, _ in criteria.criteria_for(name, answer_type, right=right)]
    extra = sorted({check["criterion"] for check in part["checks"] if check["criterion"] not in wanted})
    if extra:
        found.append(f"{name} may check only {', '.join(wanted)} (not allowed: {', '.join(extra)})")
    if part["grade"] not in GRADES:
        found.append(f"{name}'s grade must be a whole number from 1 to 10")
    return found


def question_problems(question, cand, comparison):
    """Every reason one audited question's entry is wrong, [] when it is right. Its five parts are there by the schema;
    a choice question also needs options_as_a_set and one entry per option; for any other question those two are ignored."""
    found = []
    problem = resolution_problem(comparison, question["resolution"])
    if problem:
        found.append(problem)
    kind = cand.answer_type
    for name in criteria.QUESTION_PARTS:
        found += part_problems(name, question[name], kind)
    if kind != NEEDS_OPTIONS:
        return found
    if question[criteria.SET_PART] is None:
        found.append(f"{criteria.SET_PART} must be graded for a multiple-choice question, not null")
    else:
        found += part_problems(criteria.SET_PART, question[criteria.SET_PART], kind)
    options = question["options"]
    count = len(cand.question["choices"])
    if options is None:
        found.append(f"options must have one entry for each option, numbered 0 to {count - 1}, not null")
        return found
    if sorted(o["number"] for o in options) != list(range(count)):
        found.append(f"options must have one entry for each option, numbered 0 to {count - 1}")
    for option in options:
        right = option["number"] == cand.question["answer"]
        for name in criteria.OPTION_PARTS:
            found += [f"option {option['number']}: {problem}" for problem in part_problems(name, option[name], kind, right=right)]
    return found


def challenge_problems(challenge):
    """Every reason the challenge's entry is wrong: a part with a criterion not its own or a bad grade, a pair that doesn't
    name two different chosen questions."""
    found = []
    for name in criteria.CHALLENGE_PARTS:
        found += [f"challenge: {problem}" for problem in part_problems(name, challenge[name], "choice")]
    for pair in challenge["pairs"]:
        if len(pair["ids"]) != 2 or pair["ids"][0] == pair["ids"][1]:
            found.append("challenge: a pair must name two different chosen questions")
    return found


def validator(audited, chosen):
    """validate(result) for complete_json: a ValueError means malformed, which gets one retry. Its message lists every
    problem found, for every question, joined with "; ".

    The reply matches the schema (which makes every named part present); every audited id appears once; each part has
    only its own criteria (one left out counts as unsure) and a grade that is a whole number 1-10; the resolution agrees with
    code's comparison; a choice question has options_as_a_set and one entry per option, any other question's are ignored;
    a pair names two different chosen ids. `audited` is [(Cand, comparison)]."""
    by_id = {cand.id: (cand, comparison) for cand, comparison in audited}
    chosen_ids = [cand.id for cand in chosen]
    schema = reply_schema(list(by_id), chosen_ids)

    def validate(result):
        issues = gschema.check(result, schema)
        if issues:
            raise ValueError("; ".join(issue.message for issue in issues))
        found = []
        seen = [q["id"] for q in result["questions"]]
        unknown = [i for i in dict.fromkeys(seen) if i not in by_id]
        if unknown:
            found.append(f"{', '.join(unknown)} wasn't sent to be audited")
        repeated = sorted({i for i in seen if seen.count(i) > 1})
        if repeated:
            found.append(f"{', '.join(repeated)} audited twice")
        missing = [i for i in by_id if i not in seen]
        if missing:
            found.append(f"{', '.join(missing)} not audited")
        for question in result["questions"]:
            if question["id"] in by_id:
                cand, comparison = by_id[question["id"]]
                found += [f"{cand.id}: {problem}" for problem in question_problems(question, cand, comparison)]
        found += challenge_problems(result["challenge"])
        if found:
            raise ValueError("; ".join(found))

    return validate


# --- The call -------------------------------------------------------------------------------------------------


@dataclass
class AuditResult:
    ok: bool
    error: str = ""  # the short code when it failed
    reply: dict = field(default_factory=dict)  # the validated reply, converted by internal() (verdict.py reads it)
    payload: dict = field(default_factory=dict)  # what was sent, for the report
    reply_excerpt: str = ""  # when the call failed validation after its retry: the last reply, cut short (never kept for a call that worked)


def run(card, plan, cands, audited, chosen, entries, challenge_signals=(), *, challenge=None, eval_run=None):
    """Pass B: one call for `audited` (the Cands to grade) and the challenge parts for `chosen`. Never raises: a
    failed call is `ok=False` with its code, and those questions are then "not evaluated" (§6.5).

    `entries` is pass A's entries by id; every audited candidate needs one."""
    sent, last = {}, {}
    try:
        sent = payload(card, plan, cands, audited, chosen, entries, challenge_signals)
        check = validator([(c, entries[c.id]["comparison"]) for c in audited], chosen)

        def validate(result):
            last["reply"] = result  # the reply of the latest attempt that reached the validator
            check(result)

        result = llm.complete_json(
            STAGE,
            llm.load_prompt(settings.LLM_STAGES[STAGE]["prompt"]),
            sent,
            reply_schema([c.id for c in audited], [c.id for c in chosen]),
            validate=validate,
            challenge=challenge,
            eval_run=eval_run,
        )
        return AuditResult(ok=True, reply=internal(result, {c.id: c.answer_type for c in audited}), payload=sent)
    except llm.LLMError as error:
        # Only a failure of the validator (its message starts "invalid:") has a reply worth keeping: a timeout or a cut-off
        # reply has none, and `last` may be the first attempt's.
        kept = solve.excerpt(last["reply"]) if "reply" in last and str(error).startswith("invalid:") else ""
        return AuditResult(ok=False, error=str(error), payload=sent, reply_excerpt=kept)
    except Exception as exc:
        if not safety.net_on():
            raise
        safety.log_crash("pass B", exc)
        return AuditResult(ok=False, error=f"{safety.INTERNAL}: {safety.describe(exc)}", payload=sent)
