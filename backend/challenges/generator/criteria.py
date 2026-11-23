"""The evaluator's criteria, option types and bands (EVALUATE_CALL §5). Pure code: no LLM, no database.

Pass B grades every part of a question against a fixed list of criteria, each answered yes, no or unsure with a
quote. This module holds the lists (which criteria a part has, which are core), the option types, and the band:
the grades a part's checks allow. The model grades; code keeps the grade inside its band, and a "no" counts
against a part only when code can find the quote it gave (D.2: evidence before a drop).
"""

import re
from dataclasses import dataclass, field

from .folding import fold, fold_quote

YES, NO, UNSURE = "yes", "no", "unsure"
MET = (YES, NO, UNSURE)

# The parts, in the order pass B returns them.
QUESTION_PARTS = ("answer", "sim_can_show_it", "sim_needed", "question", "value")
SET_PART = "options_as_a_set"  # choice only
OPTION_PARTS = ("option", "feedback")  # choice only, once per option
CHALLENGE_PARTS = ("builds", "fits_the_sim", "goals_covered")
PARTS = QUESTION_PARTS + (SET_PART,) + OPTION_PARTS + CHALLENGE_PARTS

# The option types (DECISIONS D.3). Code enforces two of them (apply_type_rules).
OPTION_TYPES = ("key", "misconception", "misread_sim", "procedural_slip", "reversal", "partial_truth", "filler", "also_correct")

RESOLUTIONS = ("agreed", "key_right", "blind_right", "both_defensible", "neither_right")
CONFIDENCES = ("high", "medium", "low")
PAIR_PROBLEMS = ("gives_away_another", "same_idea_twice")

# criterion -> is it core (EVALUATE_CALL §5.1: the criteria marked *). Per part, in the order pass B returns them.
ANSWER = (("key_follows_from_card", True), ("explanation_supports_key", False), ("holds_for_real_setup", False))
ANSWER_WRITTEN = (
    ("references_correct", True),
    ("blind_answer_agrees_in_substance", True),
    ("holds_for_real_setup", False),
)
CRITERIA = {
    "answer": ANSWER,
    "sim_can_show_it": (
        ("steps_doable", True),
        ("effect_visible", True),
        ("effect_big_enough", False),
        ("steps_not_over_directive", False),
    ),
    "sim_needed": (("answer_found_or_tested_in_sim", False), ("about_this_sim", False)),
    "question": (
        ("one_task", True),
        ("one_defensible_answer", True),
        ("nothing_missing", True),
        ("serves_goal", False),
        ("basic_level", False),
        ("conventions_stated", False),  # algebra only
    ),
    "value": (("tests_a_real_idea", False), ("wrong_answer_is_diagnostic", False), ("idea_is_new", False)),
    "options_as_a_set": (("alike_in_form", False), ("no_overlap", False), ("covers_common_wrong_ideas", False)),
    "option": (
        ("is_what_it_claims", True),
        ("plausible", False),
        ("misconception_matches", False),
        ("answers_the_question", False),
    ),
    "feedback": (
        ("correct_physics", True),
        ("no_giveaway", True),  # wrong options' feedback only
        ("names_the_idea", False),
        ("says_what_to_try", False),
    ),
    "builds": (("each_uses_what_came_before", False), ("storyline_holds", False)),
    # Core (Max's "same for challenge" drop rule, 2026-11-23): a challenge whose story or a question isn't about this sim
    # is broken. Without a core criterion a challenge could only be dropped on the model's bare grade, which D.2 forbids.
    "fits_the_sim": (("story_belongs_to_this_sim", True), ("every_question_belongs_to_this_sim", True)),
    "goals_covered": (("every_goal_served", False),),
}

# Every criterion name, once, for the reply schema's enum.
ALL_CRITERIA = list(dict.fromkeys(name for rows in (*CRITERIA.values(), ANSWER_WRITTEN) for name, _ in rows))
ANSWER_TYPES = ("choice", "text", "algebra")


def criteria_for(part, answer_type="choice", *, right=False):
    """[(criterion, core)] of a part, in order. `answer_type` picks the written answer criteria and adds
    conventions_stated for algebra only; `right` (the keyed option) leaves out no_giveaway, which is for wrong
    options' feedback only."""
    if part == "answer" and answer_type == "text":
        return list(ANSWER_WRITTEN)
    rows = list(CRITERIA[part])
    if part == "question" and answer_type != "algebra":
        rows = [row for row in rows if row[0] != "conventions_stated"]
    if part == "feedback" and right:
        rows = [row for row in rows if row[0] != "no_giveaway"]
    return rows


def required_parts(answer_type):
    """The parts pass B returns for a question of this type, in order (the options' own parts aside)."""
    return list(QUESTION_PARTS) + ([SET_PART] if answer_type == "choice" else [])


def has_core(part, answer_type="choice"):
    return any(core for _, core in criteria_for(part, answer_type))


# --- Quotes: a "no" needs words code can find -------------------------------------------------------------------

MIN_QUOTE_CHARS = 3  # a quote of one or two characters would be found in almost any text


class Verifier:
    """Is this quote in the texts it may come from? The question's own text, the challenge's text, the card.

    Both sides are folded as for G14 (folding.fold_quote): case, spacing, curly quotes, dashes and the
    punctuation round a quote don't matter. A quote has to sit inside one text, starting and ending on a word
    boundary, so it can't be stitched from two."""

    def __init__(self, *texts, card=None):
        self.segments = []
        for text in texts:
            for part in text if isinstance(text, (list, tuple)) else [text]:
                folded = fold(part) if isinstance(part, str) else ""
                if folded:
                    self.segments.append(folded)
        if card is not None:
            self.segments += card.folded_segments()

    def __call__(self, quote):
        found = fold_quote(quote) if isinstance(quote, str) else ""
        if len(found) < MIN_QUOTE_CHARS:
            return False
        pattern = re.compile(r"(?<!\w)" + re.escape(found) + r"(?!\w)")
        return any(pattern.search(segment) for segment in self.segments)


# --- Type rules ------------------------------------------------------------------------------------------------


def apply_type_rules(option_type, checks, *, is_key=False):
    """An option's checks with its type's rule applied, and the flags saying so. also_correct forces
    is_what_it_claims to "no" (the option is defensible as right, so it isn't a wrong option); filler forces
    plausible to "no" (nobody would pick it). The check keeps the quote the model wrote: if code can't find it
    the "no" is unverified, and the band follows (a core no without a verified quote is 3-4, not a drop). The
    rules are for wrong options: a type the keyed option can't have, or `key` on a wrong option, is flagged."""
    forced = {"also_correct": "is_what_it_claims", "filler": "plausible"}
    flags = []
    if is_key and option_type in forced:
        return list(checks), [f"the keyed option is typed {option_type}"]
    if not is_key and option_type == "key":
        flags.append("a wrong option is typed key")
    target = forced.get(option_type)
    out = []
    for check in checks:
        if check["criterion"] == target and check["met"] != NO:
            check = {**check, "met": NO}
            flags.append(f"typed {option_type}, so {target} is no")
        out.append(check)
    return out, flags


# --- The bands (EVALUATE_CALL §5.3) ---------------------------------------------------------------------------

BAND_ALL_YES = (9, 10)
BAND_ONE_OTHER = (7, 8)
BAND_SEVERAL_OTHERS = (5, 6)
BAND_CORE_DOUBT = (3, 4)
BAND_CORE_NO = (1, 2)
# The lowest grade a part can have without evidence (D.2, evidence before a drop). drop_below is 2.5, so a grade of 1
# or 2 drops; only a verified core "no" (band 1-2) or a cap code applies puts a part there, never the model's bare
# number. tests_criteria checks this stays above drop_below.
NO_EVIDENCE_FLOOR = BAND_CORE_DOUBT[0]


@dataclass
class Banded:
    """One part, banded. `statuses` says what each check counts as; `checks` keeps them with their evidence."""

    band: tuple
    rule: str  # why that band, in words
    given: int  # the grade pass B gave
    grade: int  # the grade after the band
    flags: list = field(default_factory=list)
    checks: list = field(default_factory=list)  # [{criterion, core, met, quote, verified, counts_as, missing}]

    @property
    def capped(self):
        return self.grade < self.given

    @property
    def lower_than_checks(self):
        return self.given < self.band[0]

    @property
    def raised(self):
        return self.grade > self.given


def count_as(met, quote, core, verify):
    """What a check counts as: yes, no (a core no with a quote code found), unsure, or unverified_no (a core no
    whose quote code can't find: counts as unsure)."""
    if met == YES:
        return YES
    if met == NO:
        return NO if (not core or verify(quote)) else "unverified_no"
    return UNSURE


def band_checks(rows, checks, verify):
    """(band, rule, checks) for a part: `rows` is criteria_for(...), `checks` pass B's [{criterion, met, quote}].

    A criterion missing from `checks` counts as unsure; one named twice counts once (the first)."""
    found = {}
    for check in checks if isinstance(checks, list) else []:
        if isinstance(check, dict) and check.get("criterion") not in found:
            found[check.get("criterion")] = check
    kept, core_no, core_doubt, others = [], [], [], 0
    for name, core in rows:
        check = found.get(name, {})
        met, quote = check.get("met"), check.get("quote", "")
        met = met if met in MET else UNSURE
        counts = count_as(met, quote, core, verify)
        verified = verify(quote) if met == NO else None
        kept.append({"criterion": name, "core": core, "met": met, "quote": quote if isinstance(quote, str) else "", "verified": verified, "counts_as": counts, "missing": name not in found})
        if core and counts == NO:
            core_no.append(name)
        elif core and counts != YES:
            core_doubt.append(name)
        elif not core and counts != YES:
            others += 1
    if core_no:
        return BAND_CORE_NO, "a core criterion is no, with a quote found: " + ", ".join(core_no), kept
    if core_doubt:
        return BAND_CORE_DOUBT, "a core criterion is unsure, or no without a quote found: " + ", ".join(core_doubt), kept
    if others == 0:
        return BAND_ALL_YES, "every criterion is yes", kept
    if others == 1:
        return BAND_ONE_OTHER, "every core criterion is yes; one other is not", kept
    return BAND_SEVERAL_OTHERS, "every core criterion is yes; more than one other is not", kept


def grade_part(rows, checks, grade, verify):
    """The grade pass B gave, kept inside the band its checks allow: a grade above the band is capped at its top; a
    grade below it is kept and flagged "lower than its checks", but never below NO_EVIDENCE_FLOOR unless the band is
    1-2: a grade that would drop the question needs a verified core "no" behind it (D.2), not the model's bare number."""
    band, rule, kept = band_checks(rows, checks, verify)
    given = grade if isinstance(grade, int) and not isinstance(grade, bool) else 1
    given = max(1, min(10, given))
    flags = [f"{check['criterion']} is missing: counts as unsure" for check in kept if check["missing"]]
    final = min(given, band[1])
    if final < given:
        flags.append(f"capped from {given} to {final}: {rule}")
    if given < band[0]:
        flags.append("lower than its checks")
    if band[0] >= NO_EVIDENCE_FLOOR and final < NO_EVIDENCE_FLOOR:
        flags.append(f"raised from {final} to {NO_EVIDENCE_FLOOR}: a grade of 1 or 2 needs a verified core no (evidence before a drop)")
        final = NO_EVIDENCE_FLOOR
    return Banded(band=band, rule=rule, given=given, grade=final, flags=flags, checks=kept)
