"""The evaluator's report (EVALUATE_CALL §7): one plain dict a run stores (b5), shows the author and counts for the eval.

Per slot: kept or empty, the overall and what set it, why a slot is empty. Per candidate: the gate results, pass A's
answer, facts (verified or not) and comparison, pass B's resolution and every part (checks with their quotes and
whether code found them, the reason, the grade as given and after the band and the caps, the confidence, the fix),
every flag, and the option permutation. The failed calls, each with the last reply the validator refused (cut short). The challenge: its parts, the pairs, kept or dropped and why. Counts, which
the eval's headlines read. The versions: the generator's and both evaluator prompts, the models and their settings,
the seed, the example bank's hash and the thresholds. JSON-safe throughout.
"""

import hashlib
from collections import Counter

from django.conf import settings

from .. import llm
from . import gate, solve, verdict
from .bank import EXAMPLES_DIR

GENERATOR_PROMPT = "prompts/generate_challenge_v1"  # call 1's prompt folder (b3 wires the stage that uses it)
STAGES = ("evaluate_solve", "evaluate_audit")


def bank_hash():
    """A short fingerprint of the example bank (its file names and contents): the same bank, the same hash."""
    digest = hashlib.sha256()
    for path in sorted(EXAMPLES_DIR.glob("*.json")):
        digest.update(path.name.encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()[:16]


def prompt_version(path):
    return str(path).rstrip("/").rsplit("/", 1)[-1]


def versions(run):
    """What produced this report: prompts, models and their settings, the seed, the bank, the thresholds."""
    stages = {}
    for stage in STAGES:
        config = settings.LLM_STAGES[stage]
        stages[stage] = {
            "prompt": prompt_version(config["prompt"]),
            "model": config["model"],
            "model_settings": llm.model_settings_for(stage, config["model"]),
            "max_output_tokens": config["max_output_tokens"],
            "deadline_s": config.get("deadline_s", settings.LLM_DEADLINE_S),
        }
    generator = settings.LLM_STAGES.get("generate_challenge", {}).get("prompt", GENERATOR_PROMPT)
    return {
        "generator": prompt_version(generator),
        "solve": stages["evaluate_solve"],
        "audit": stages["evaluate_audit"],
        "seed": run.seed,
        "bank": bank_hash(),
        "thresholds": dict(run.cfg),
    }


# --- Per candidate --------------------------------------------------------------------------------------------


def part_flags(where, part):
    found = [f"{where}: {flag}" for flag in part["flags"]]
    found += [f"{where}: the quote for {c['criterion']} isn't in the text" for c in part["checks"] if c["met"] == "no" and c["verified"] is False]
    return found


def verdict_flags(found):
    """Every flag of one question's verdict: lower than its checks, capped, a quote code couldn't find, a typed
    option, the weak cap, a text held back."""
    if not found["evaluated"]:
        return list(found["flags"])
    flags = list(found["flags"])
    for name, part in found["parts"].items():
        flags += part_flags(name, part)
    for option in found["options"]:
        for name, part in option["parts"].items():
            flags += part_flags(f"{name} of option {option['option']}", part)
    flags += [f"text held back: {key}" for key in found["held_back"]]
    return flags


def candidate_status(run, cand):
    found = run.verdicts.get(cand.id)
    if found is None:
        return "not_chosen"
    if not found["evaluated"]:
        return "not_evaluated"
    return "dropped" if verdict.is_dropped(found) else "kept"


def solve_view(run, cand):
    """Pass A's entry for a candidate, as stored."""
    entry = run.solve.entries.get(cand.id) if run.solve is not None else None
    return None if entry is None else dict(entry)


def candidate_report(run, cand):
    found = run.verdicts.get(cand.id)
    entry = solve_view(run, cand)
    flags = verdict_flags(found) if found else []
    if entry:
        flags += [f"pass A: the {name} quote isn't in the text" for name in entry["unverified"]]
        flags += [f"pass A text held back: {key}" for key in entry["held_back"]]
    return {
        "id": cand.id,
        "slot": cand.slot,
        "index": cand.index,
        "answer_type": cand.answer_type,
        "status": candidate_status(run, cand),
        "gate": {"warnings": list(cand.warnings)},
        "injection_signals": list(cand.signals),
        "permutation": list(cand.permutation),
        "pass_a": entry,
        "pass_b": found,
        "flags": flags,
    }


def gate_rejected_report(run):
    """The candidates the gate rejected: not sent to either pass."""
    found = []
    for slot in run.slot_results:
        found += [{"id": None, "slot": slot["slot"], "index": r["index"], "status": "gate_rejected", "gate": {"rejects": r["reasons"]}} for r in slot["gate_rejected"]]
    return found


# --- Counts ---------------------------------------------------------------------------------------------------


def gate_counts(run):
    """How many candidates, and the plan, each gate check fired for, at each level: a check that fired several times
    on one candidate (two texts, say) counts once for it."""
    counts = {"reject": Counter(), "warn": Counter()}
    groups = [plan_results(run)]
    for slot in run.gated.get("slots", []) if isinstance(run.gated.get("slots"), list) else []:
        for results in slot if isinstance(slot, list) else []:
            groups.append([r for r in results if isinstance(r, gate.Result)] if isinstance(results, list) else [])
    for results in groups:
        for level in counts:
            counts[level].update({r.check for r in results if r.level == level})
    return {level: dict(sorted(found.items())) for level, found in counts.items()}


def slot_counts(run):
    """The slots by what became of them, for the headline "how many passed": a slot passed when its question was
    kept, was graded by pass B, and the challenge itself wasn't dropped. Strong, Review and not evaluated are the
    kept slots by their display."""
    kept = [r for r in run.slot_results if r["status"] == "kept"]
    graded = [r for r in kept if r["evaluated"]]
    return {
        "slots_passed": 0 if run.challenge.get("dropped") else len(graded),
        "slots_strong": sum(r["display"] == verdict.DISPLAY_STRONG for r in graded),
        "slots_review": sum(r["display"] != verdict.DISPLAY_STRONG for r in graded),
        "slots_not_evaluated": len(kept) - len(graded),
        "slots_empty": sum(r["status"] == "empty" for r in run.slot_results),
    }


def part_named(found, name):
    """A verdict's part from the name `set_by` uses: "answer", "options_as_a_set", "feedback of option 2"."""
    if " of option " in name:
        part, number = name.split(" of option ")
        option = next((o for o in found["options"] if str(o["option"]) == number), None)
        return option["parts"].get(part) if option else None
    return found["parts"].get(name)


def has_evidence(part):
    """Did something other than the model's grade lower this part: a core criterion that is a verified no (a quote
    code found), or a cap code applied (a comparison, a resolution or a flagged pair)?"""
    return bool(part) and (bool(part["capped_by"]) or any(c["core"] and c["counts_as"] == "no" for c in part["checks"]))


def drops_on_grade_alone(run, graded):
    """Questions, and the challenge, dropped where no part that set the overall had that evidence. Kept as an
    invariant: it should always be 0, because a grade of 1 or 2 needs a verified core "no" or a cap code applied
    (criteria.grade_part raises a bare low grade to NO_EVIDENCE_FLOOR). Anything else is a bug."""
    found = sum(1 for v in graded if verdict.is_dropped(v) and not any(has_evidence(part_named(v, name)) for name in v["set_by"]))
    challenge = run.challenge
    grade = challenge.get("grade")
    if challenge.get("dropped") and grade is not None and grade < run.cfg["drop_below"]:
        found += not any(has_evidence(challenge["parts"].get(name)) for name in challenge["set_by"])
    return found


def part_name(label):
    """"feedback of option 0" -> "feedback"."""
    return label.split(" of option ")[0]


def counts(run, candidates, calls):
    verdicts = [c["pass_b"] for c in candidates if c.get("pass_b")]
    graded = [v for v in verdicts if v["evaluated"]]
    entries = [c["pass_a"] for c in candidates if c.get("pass_a")]
    all_parts = [part for v in graded for part in v["parts"].values()]
    all_parts += [part for v in graded for o in v["options"] for part in o["parts"].values()]
    all_parts += list(run.challenge.get("parts", {}).values())
    unverified = sum(1 for part in all_parts for c in part["checks"] if c["met"] == "no" and c["verified"] is False)
    unverified += sum(len(e["unverified"]) for e in entries)
    unverified += sum(1 for pair in run.challenge.get("pairs", []) if not pair["verified"])
    shown = Counter("not_evaluated" if not v["evaluated"] else v["display"].lower() for v in verdicts)
    return {
        "gate": gate_counts(run),
        "comparisons": dict(Counter(e["comparison"] for e in entries)),
        "resolutions": dict(Counter(v["resolution"] for v in graded)),
        "questions": {name: shown.get(name, 0) for name in ("strong", "review", "dropped", "not_evaluated")},
        "drops_on_grade_alone": drops_on_grade_alone(run, graded),
        "drops_by_part": dict(Counter(part_name(name) for v in graded if verdict.is_dropped(v) for name in v["set_by"])),
        "grades_lower_than_their_checks": sum("lower than its checks" in part["flags"] for part in all_parts),
        "grades_raised_for_lack_of_evidence": sum(any(f.startswith("raised from") for f in part["flags"]) for part in all_parts),
        "grades_above_their_band_capped": sum(part["given"] > part["band"][1] for part in all_parts),
        "grades_capped_by_a_rule": sum(bool(part["capped_by"]) for part in all_parts),
        "unverified_quotes": unverified,
        "criteria_ignored": sum(" isn't a criterion of " in flag for part in all_parts for flag in part["flags"]),
        "texts_held_back": sum(len(v["held_back"]) for v in graded) + sum(len(e["held_back"]) for e in entries) + len(run.challenge.get("held_back", [])),
        "slots": dict(Counter(r["status"] for r in run.slot_results)),
        **slot_counts(run),
        "calls": dict(Counter(call["stage"] for call in calls)),
        "calls_failed": sum(1 for call in calls if not call["ok"]),
    }


def plan_results(run):
    """The gate's results for the plan (title, statement, goals, facts), as check_reply made them."""
    found = run.gated.get("plan") if isinstance(run.gated, dict) else None
    return [r for r in found if isinstance(r, gate.Result)] if isinstance(found, list) else []


def call_list(run):
    """Every call the run made, in order: pass A once, pass B once or twice."""
    found = []
    if run.solve is not None and run.cands:
        found.append({"stage": "evaluate_solve", "ok": run.solve.ok, "error": run.solve.error, "candidates": [c.id for c in run.cands]})
    found += [
        {"stage": "evaluate_audit", "ok": call["result"].ok, "error": call["result"].error, "audited": call["audited"], "chosen": call["chosen"]}
        for call in run.audits
    ]
    return found


def failures(run):
    """The calls that failed, so the next failure can be read: pass A's and pass B's, each {call (1-based, in order), error,
    reply_excerpt}. The excerpt is the last reply the validator refused, cut short, "" when the call failed some other way
    (a timeout, a cut-off reply). A call that worked has no entry, and no reply is ever stored for it."""
    a = [{"call": 1, "error": run.solve.error, "reply_excerpt": run.solve.reply_excerpt}] if run.solve is not None and not run.solve.ok else []
    b = [{"call": i, "error": call["result"].error, "reply_excerpt": call["result"].reply_excerpt} for i, call in enumerate(run.audits, start=1) if not call["result"].ok]
    return a, b


# --- The report ------------------------------------------------------------------------------------------------


def make_report(run):
    """The plain dict of one evaluator run: see the module's docstring."""
    cands = [candidate_report(run, cand) for cand in run.cands]
    calls = call_list(run)
    pass_a_failures, pass_b_failures = failures(run)
    return {
        "status": run.status,
        "error": run.error,
        "plan": {"rejects": [str(r) for r in gate.rejected(plan_results(run))], "warnings": [str(r) for r in gate.warnings(plan_results(run))]},
        "slots": run.slot_results,
        "candidates": cands + gate_rejected_report(run),
        "challenge": run.challenge,
        "calls": calls,
        "pass_a_failures": pass_a_failures,
        "pass_b_failures": pass_b_failures,
        "counts": counts(run, cands, calls),
        "versions": versions(run),
    }
