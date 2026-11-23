"""From pass B's grades to decisions (EVALUATE_CALL §5-§6). Pure code: no LLM, no database.

The model grades; code decides. Nothing here is taken from the model's words. For each audited question: every
part's grade is kept inside the band its checks allow (criteria.py), the answer part is capped by what the blind
solve and the audit said (§6.1), the overall is the lowest of the parts that matter (§6.2), and the question is
dropped, Review or Strong by the thresholds in settings.GENERATOR_EVALUATOR (DECISIONS D.1). The challenge as a
whole is graded the same way (§6.4). Pass B's texts go through the output guard with author policies and are held
back when they fail; the grade they came with stands.
"""

from django.conf import settings

from ..guardrails.output import OutputItem
from . import criteria, policies
from .criteria import Verifier

DISPLAY_STRONG, DISPLAY_REVIEW, DISPLAY_DROPPED = "Strong", "Review", "Dropped"
LOW = "low"


def thresholds():
    """The settings, copied (a run records them)."""
    return dict(settings.GENERATOR_EVALUATOR)


# --- Where a quote may come from ---------------------------------------------------------------------------------


def question_texts(cand):
    """Every text of a question a quote may be found in: prompt, steps, options, feedback, the key, the references
    and rubric points, the symbols."""
    q = cand.question
    texts = [q["prompt"], q["setup_instructions"], *q["choices"], *q["choice_feedback"], *q["symbols"]]
    if cand.answer_type == "algebra" and isinstance(q["answer"], str):
        texts.append(q["answer"])
    if cand.answer_type == "text":
        texts += [*q["answer"], *[line for line in q["rubric"].split("\n") if line.strip()]]
    return texts


def challenge_texts(plan):
    plan = plan if isinstance(plan, dict) else {}
    goals = plan.get("learning_goals") if isinstance(plan.get("learning_goals"), list) else []
    return [plan.get("title"), plan.get("statement"), *goals]


def verifier_for(cand, plan, card):
    """A quote about this question is found in its own text, the challenge's text or on the card."""
    return Verifier(question_texts(cand), challenge_texts(plan), card=card)


def challenge_verifier(cands, plan, card):
    """A quote about the challenge is found in the challenge's text, any chosen question's text or on the card."""
    return Verifier(*[question_texts(c) for c in cands], challenge_texts(plan), card=card)


# --- One part ----------------------------------------------------------------------------------------------------


def judge_part(part, answer_type, verify, *, right=False, extra_flags=(), checks=None):
    """A part, banded: the grade pass B gave, the band its checks allow, the grade kept inside it, every check with
    its evidence (a quote and whether code found it), and the flags. The part's texts are filled in later."""
    rows = criteria.criteria_for(part["part"], answer_type, right=right)
    checks = part["checks"] if checks is None else checks
    banded = criteria.grade_part(rows, checks, part["grade"], verify)
    # A criterion that isn't one of this part's own (no_giveaway on the keyed option, a criterion of another part) is not
    # malformed: band_checks never looks at it, so it can't change a band; it is flagged here.
    own = {name for name, _ in rows}
    foreign = list(dict.fromkeys(c["criterion"] for c in checks if isinstance(c, dict) and c.get("criterion") not in own))
    ignored = [f"{name} isn't a criterion of {part['part']}: ignored" for name in foreign]
    return {
        "part": part["part"],
        "given": banded.given,
        "band": list(banded.band),
        "rule": banded.rule,
        "grade": banded.grade,
        "confidence": part["confidence"],
        "checks": banded.checks,
        "flags": list(extra_flags) + ignored + banded.flags,
        "reason": "",
        "fix": "",
        "capped_by": "",
    }


def cap(part, ceiling, why):
    """Lower a part's grade to `ceiling` for a reason code decided (§6.1). Flags it; a lower grade stands."""
    if part["grade"] > ceiling:
        part["flags"].append(f"capped from {part['grade']} to {ceiling}: {why}")
        part["capped_by"] = why
        part["grade"] = ceiling


def is_core(part):
    return criteria.has_core(part["part"], "choice")


def core_low(part):
    """Does this part have a core criterion and a low confidence from pass B?"""
    return part["confidence"] == LOW and is_core(part)


# --- The answer's caps (§6.1) -----------------------------------------------------------------------------------


def answer_caps(comparison, resolution, written, cfg):
    """[(ceiling, reason, applies_to_question_too)] for the answer part. For choice and algebra the comparison is
    code's; a written question's comparison is in_substance, so its resolution alone decides. A comparison that
    couldn't be made adds its own cap; the resolution's caps apply as well."""
    found = []
    if comparison == "couldnt_compare":
        found.append((cfg["couldnt_compare_cap"], "the blind answer couldn't be compared with the key", False))  # and the resolution still counts
    if resolution == "agreed":
        return found
    if resolution == "key_right":
        note = "the blind answer didn't agree in substance; check the references" if written else "the blind solve disagreed; check the key"
        found.append((cfg["disagreed_key_right_cap"], note, False))
    elif resolution == "both_defensible":
        found.append((cfg["sided_with_blind_cap"], "the key and the blind answer are both defensible, so the question has no one answer", True))
    else:
        found.append((cfg["sided_with_blind_cap"], f"the audit says {resolution}: the blind answer was right or neither was", False))
    return found


# --- One question (§6.2) ----------------------------------------------------------------------------------------


def question_items(item):
    """The guard's items for every text pass B wrote about one question."""
    items = [OutputItem("overall_feedback", item["overall_feedback"], policies.AUDIT_OVERALL)]
    for part in item["parts"]:
        items += part_items(part, f"parts.{part['part']}")
    for option in item["options"]:
        for part in option["parts"]:
            items += part_items(part, f"options.{option['option']}.{part['part']}")
    return items


def part_items(part, prefix):
    return [
        OutputItem(f"{prefix}.reason", part["reason"], policies.AUDIT_REASON),
        OutputItem(f"{prefix}.fix", part["fix"], policies.AUDIT_FIX),
    ]


def fill_texts(result, shown, prefix):
    result["reason"] = shown.get(f"{prefix}.reason", "")
    result["fix"] = shown.get(f"{prefix}.fix", "")
    return result


def label(name, option=None):
    return name if option is None else f"{name} of option {option}"


def judge_question(cand, item, comparison, verify, cfg=None):
    """The verdict on one audited question: `item` is its entry in pass B's validated reply, `comparison` code's
    (agreed, disagreed, couldnt_compare, in_substance), `verify` the Verifier for this question.

    Returns a plain dict: every part (given, band, grade, checks with evidence, flags, texts), the options, the
    answer's caps, the overall and what set it, and Strong / Review / Dropped."""
    cfg = thresholds() if cfg is None else cfg
    shown, held = policies.guard_texts(question_items(item))
    kind = cand.answer_type
    flags = []

    parts = {}
    for raw in item["parts"]:
        parts[raw["part"]] = fill_texts(judge_part(raw, kind, verify), shown, f"parts.{raw['part']}")

    options = []
    for raw in sorted(item["options"], key=lambda o: o["option"]):
        i = raw["option"]
        right = i == cand.question["answer"]
        by_name = {p["part"]: p for p in raw["parts"]}
        checks, type_flags = criteria.apply_type_rules(raw["type"], by_name["option"]["checks"], is_key=right)
        option_part = fill_texts(judge_part(by_name["option"], kind, verify, checks=checks, extra_flags=type_flags), shown, f"options.{i}.option")
        feedback_part = fill_texts(judge_part(by_name["feedback"], kind, verify, right=right), shown, f"options.{i}.feedback")
        options.append({"option": i, "type": raw["type"], "right": right, "parts": {"option": option_part, "feedback": feedback_part}})

    # the answer's caps: what the blind solve and the audit said
    resolution = item["resolution"]
    ceilings = answer_caps(comparison, resolution, kind == "text", cfg)
    for ceiling, why, both in ceilings:
        cap(parts["answer"], ceiling, why)
        if both:
            cap(parts["question"], ceiling, why)
    if kind == "text" and ceilings and comparison != "couldnt_compare":
        parts["answer"]["flags"].append("a written question has no comparison code can make: this rests on the audit's resolution alone")

    # the type part (choice only): the lowest of the set, the worst option and the worst feedback
    type_rows = []
    if "options_as_a_set" in parts:
        type_rows.append((parts["options_as_a_set"]["grade"], "options_as_a_set"))
    for option in options:
        for name in ("option", "feedback"):
            type_rows.append((option["parts"][name]["grade"], label(name, option["option"])))
    type_part = None
    if type_rows:
        lowest = min(grade for grade, _ in type_rows)
        type_part = {"grade": lowest, "set_by": [name for grade, name in type_rows if grade == lowest]}

    # the overall: the lowest of answer, sim_can_show_it, question and the type part
    rows = [(parts[name]["grade"], name) for name in ("answer", "sim_can_show_it", "question")]
    if type_part:
        rows += [(type_part["grade"], name) for name in type_part["set_by"]]
    overall = min(grade for grade, _ in rows)
    set_by = [name for grade, name in rows if grade == overall]
    weak = [name for name in ("sim_needed", "value") if parts[name]["grade"] <= 4]
    weak_capped = bool(weak) and overall > cfg["weak_cap"]
    if weak_capped:
        flags.append(f"{' and '.join(weak)} graded 4 or under: the overall is at most {cfg['weak_cap']}")
        overall, set_by = cfg["weak_cap"], list(weak)

    confidence_low = [name for name, part in parts.items() if core_low(part)]
    confidence_low += [label(name, o["option"]) for o in options for name in ("option", "feedback") if core_low(o["parts"][name])]
    held_keys = sorted(held)
    return {
        "id": cand.id,
        "evaluated": True,
        "resolution": resolution,
        "comparison": comparison,
        "parts": parts,
        "options": options,
        "type_part": type_part,
        "overall": overall,
        "set_by": set_by,
        "weak_capped": weak_capped,
        "display": display(overall, confidence_low, cfg),
        "low_confidence": confidence_low,
        "overall_feedback": shown.get("overall_feedback", ""),
        "held_back": held_keys,
        "flags": flags,
    }


def display(overall, low_confidence_parts, cfg):
    """Dropped under drop_below; Strong from strong_from unless a core part has a low confidence; else Review."""
    if overall < cfg["drop_below"]:
        return DISPLAY_DROPPED
    if overall >= cfg["strong_from"] and not low_confidence_parts:
        return DISPLAY_STRONG
    return DISPLAY_REVIEW


def not_evaluated(cand, why):
    """A question pass B couldn't audit (§6.5): Review, never Strong, never dropped on grades."""
    return {
        "id": cand.id,
        "evaluated": False,
        "why": why,
        "parts": {},
        "options": [],
        "type_part": None,
        "overall": None,
        "set_by": [],
        "weak_capped": False,
        "display": DISPLAY_REVIEW,
        "low_confidence": [],
        "overall_feedback": "",
        "held_back": [],
        "flags": [f"not evaluated: {why}"],
    }


def is_dropped(verdict):
    return verdict["display"] == DISPLAY_DROPPED


# --- The challenge (§6.4) ---------------------------------------------------------------------------------------


def judge_challenge(reply_challenge, chosen, plan, card, cfg=None):
    """The challenge as a whole: its three parts banded, a flagged pair capping `builds`, the grade the lowest of
    the three. `chosen` is the final chosen Cands: a pair that names a question no longer chosen is ignored, and a
    pair counts only when its quote is found in the challenge's or a chosen question's text (evidence, D.2)."""
    cfg = thresholds() if cfg is None else cfg
    verify = challenge_verifier(chosen, plan, card)
    ids = {c.id for c in chosen}
    items = []
    for part in reply_challenge["parts"]:
        items += part_items(part, f"parts.{part['part']}")
    items += [OutputItem(f"pairs.{i}.why", pair["why"], policies.AUDIT_PAIR_WHY) for i, pair in enumerate(reply_challenge["pairs"])]
    shown, held = policies.guard_texts(items)

    parts = {part["part"]: fill_texts(judge_part(part, "choice", verify), shown, f"parts.{part['part']}") for part in reply_challenge["parts"]}
    pairs = []
    for i, pair in enumerate(reply_challenge["pairs"]):
        if not set(pair["ids"]) <= ids:
            continue
        found = verify(pair["quote"])
        pairs.append(
            {
                "ids": list(pair["ids"]),
                "problem": pair["problem"],
                "quote": pair["quote"] if found else "",
                "verified": found,
                "why": shown.get(f"pairs.{i}.why", ""),
                "flagged": found,
            }
        )
    flagged = [pair for pair in pairs if pair["flagged"]]
    if flagged:
        cap(parts["builds"], cfg["pair_caps_builds_at"], "a flagged pair of questions: " + "; ".join(f"{'/'.join(p['ids'])} {p['problem']}" for p in flagged))
    grade = min(part["grade"] for part in parts.values())
    return {
        "evaluated": True,
        "parts": parts,
        "pairs": pairs,
        "grade": grade,
        "set_by": [name for name, part in parts.items() if part["grade"] == grade],
        "held_back": sorted(held),
    }


def challenge_decision(grade, empty_slots, total_slots, questions_left, cfg=None):
    """(dropped, reasons): the challenge is dropped when its grade is under drop_below (None when it wasn't graded),
    or more than max_empty_slot_share of its slots are empty, or no question is left."""
    cfg = thresholds() if cfg is None else cfg
    reasons = []
    if grade is not None and grade < cfg["drop_below"]:
        reasons.append(f"its grade, {grade}, is under {cfg['drop_below']}")
    if total_slots and empty_slots / total_slots > cfg["max_empty_slot_share"]:
        reasons.append(f"{empty_slots} of {total_slots} slots are empty, more than {cfg['max_empty_slot_share']:.0%}")
    if questions_left == 0:
        reasons.append("no question is left")
    return bool(reasons), reasons
