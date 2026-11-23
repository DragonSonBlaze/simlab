"""One table per pass: every leaf field of its reply schema -> the code check that validates it, or a named reason why
none is needed (EVALUATE_CALL §8; the same rule as validate.py for call 1, and level (a)'s tests_guard_coverage.py).

Three kinds of entry:
- Checked: code validates it (the validator, the reader, the band): the callables are named.
- Quoted: words the model says it copied; code finds them in the text (criteria.Verifier, or the gate's G14 for a
  card fact) or the quote doesn't count.
- Guarded: free text the model writes for the author; it goes through the output guard with this author Policy
  (moderate=False), and a text that fails is held back.
- NoCheck: nothing to check, with the reason.

tests_coverage.py walks both schemas and fails on a leaf with no entry, on an entry with no leaf, on a free-text
field that is neither Guarded nor Quoted, and on a Guarded policy that the code doesn't actually apply.
"""

from dataclasses import dataclass

from ..guardrails.output import Policy
from . import audit, criteria, gate, policies, solve, verdict


@dataclass(frozen=True)
class Checked:
    checks: tuple  # the functions that validate the field
    why: str = ""


@dataclass(frozen=True)
class Quoted:
    checks: tuple  # the functions that look for the quote
    why: str = ""


@dataclass(frozen=True)
class Guarded:
    policy: Policy
    why: str = ""


@dataclass(frozen=True)
class NoCheck:
    reason: str


C = "candidates.*."

# --- Pass A (solve.py) ----------------------------------------------------------------------------------------

SOLVE = {
    C + "id": Checked((solve.validator,), "an enum of the ids sent; every id appears exactly once"),
    C + "facts_needed.*.fact": Guarded(policies.SOLVE_FACT, "author text policy; held back if it fails"),
    C + "facts_needed.*.source": Checked((solve.validator, solve.read_item), "an enum (card, sim, general); only a card fact is checked against the card"),
    C + "facts_needed.*.quote": Quoted((gate.fact_problems,), "a card fact's quote is found on the card as G14 finds one; otherwise the fact is unverified and its quote isn't kept"),
    C + "work.*": Guarded(policies.SOLVE_WORK, "author text policy for each line; cut to four lines"),
    C + "pick": Checked((solve.answer_problem, solve.compare), "filled and in range for a choice question, null otherwise; mapped back through the shuffle and compared with the key"),
    C + "expression": Guarded(policies.SOLVE_EXPRESSION, "LaTeX policy; read with level (a)'s reader and compared with the key by solve.compare"),
    C + "written": Guarded(policies.SOLVE_WRITTEN, "author text policy; filled for a written question, null otherwise; pass B judges it, code doesn't compare"),
    C + "answer_confidence": Checked((solve.validator,), "an enum (high, medium, low); read by nothing but the report"),
    C + "one_answer.reason": Guarded(policies.SOLVE_REASON, "author text policy"),
    C + "one_answer.met": Checked((solve.validator,), "an enum (yes, no, unsure); counts toward the ranking (yes) and goes to pass B"),
    C + "one_answer.other_answers.*": Guarded(policies.SOLVE_OTHER_ANSWER, "author text policy for each"),
    C + "doable.reason": Guarded(policies.SOLVE_REASON, "author text policy"),
    C + "doable.met": Checked((solve.validator,), "an enum (yes, no, unsure); counts toward the ranking (yes) and goes to pass B"),
    C + "doable.blocked_step": Quoted((solve.read_item, criteria.Verifier), "when met is no, found in the question's steps; otherwise the report is unverified and the quote isn't kept"),
    C + "clear.reason": Guarded(policies.SOLVE_REASON, "author text policy"),
    C + "clear.met": Checked((solve.validator,), "an enum (yes, no, unsure); counts toward the ranking (yes) and goes to pass B"),
    C + "clear.quote": Quoted((solve.read_item, criteria.Verifier), "when met is no, found in the question; otherwise the report is unverified and the quote isn't kept"),
}


# --- Pass B (audit.py, verdict.py) ----------------------------------------------------------------------------


def part_rows(prefix):
    """The seven leaves of the one part shape, wherever it is used. Each part is a named, required field of its question
    or of the challenge, so none can be left out or named twice (strict mode: every property is required)."""
    return {
        prefix + "checks.*.criterion": Checked((verdict.judge_part, criteria.band_checks), "an enum; only the criteria of its part count: one that isn't the part's own is ignored and flagged (verdict.judge_part), one left out counts as unsure, one named twice counts once (criteria.band_checks); none is malformed"),
        prefix + "checks.*.met": Checked((criteria.band_checks,), "an enum (yes, no, unsure); decides the band the grade is kept inside"),
        prefix + "checks.*.quote": Quoted((criteria.Verifier, criteria.count_as), "a core no counts only when the quote is found in the question, the challenge or the card"),
        prefix + "reason": Guarded(policies.AUDIT_REASON, "author text policy; held back if it fails, the grade stands"),
        prefix + "grade": Checked((audit.part_problems, criteria.grade_part), "a whole number 1-10 (anything else is malformed); kept inside its band: capped above it, kept and flagged below it"),
        prefix + "confidence": Checked((verdict.core_low,), "an enum (high, medium, low); a low one on a core part shows Review"),
        prefix + "fix": Guarded(policies.AUDIT_FIX, "author text policy; blank is fine; held back if it fails"),
    }


Q = "questions.*."
AUDIT = {
    Q + "id": Checked((audit.validator,), "an enum of the audited ids; each exactly once"),
    Q + "resolution": Checked((audit.resolution_problem, verdict.answer_caps), "an enum; consistent with code's comparison; sets the answer's cap (§6.1)"),
    Q + "options.*.number": Checked((audit.question_problems,), "one entry per option, numbered 0 to n-1, for a choice question; null or ignored for the others (audit.internal)"),
    Q + "options.*.type": Checked((criteria.apply_type_rules,), "an enum of the option types; also_correct forces is_what_it_claims to no, filler forces plausible to no"),
    Q + "overall_feedback": Guarded(policies.AUDIT_OVERALL, "author text policy; held back if it fails"),
    "challenge.pairs.*.ids.*": Checked((audit.validator, verdict.judge_challenge), "two different chosen ids; a pair naming a question no longer chosen is ignored"),
    "challenge.pairs.*.problem": Checked((audit.validator,), "an enum (gives_away_another, same_idea_twice)"),
    "challenge.pairs.*.quote": Quoted((criteria.Verifier, verdict.judge_challenge), "a pair counts (caps builds) only when the quote is found in the challenge's or a chosen question's text"),
    "challenge.pairs.*.why": Guarded(policies.AUDIT_PAIR_WHY, "author text policy; held back if it fails, the pair stands"),
}
for name in (*criteria.QUESTION_PARTS, criteria.SET_PART):
    AUDIT.update(part_rows(Q + name + "."))
for name in criteria.OPTION_PARTS:
    AUDIT.update(part_rows(Q + "options.*." + name + "."))
for name in criteria.CHALLENGE_PARTS:
    AUDIT.update(part_rows("challenge." + name + "."))
