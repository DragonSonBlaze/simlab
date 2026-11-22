"""One table: every leaf field of call 1's reply schema -> the gate checks that validate it, or a named
reason why none is needed (GENERATE_CALL §4.4).

The test in tests_validate.py walks the schema built from a sim card and fails if a field is missing from
the table, so a field can't be added to the schema without deciding how it's checked (the pattern of level
(a)'s tests_guard_coverage.py). The functions that check a field are the gate's: gate.CHECKS maps each
G-number to them.
"""

from dataclasses import dataclass

from . import gate

C = "slots.*.candidates.*."


@dataclass(frozen=True)
class Validator:
    gates: tuple  # the G-numbers that check the field
    why: str = ""  # what they check, in a few words

    @property
    def functions(self):
        return tuple(f for number in self.gates for f in gate.CHECKS[number])


@dataclass(frozen=True)
class NoCheck:
    reason: str  # why code needs no check on this field


def checked(why, *gates):
    return Validator(gates, why)


# Leaf path -> Validator (or NoCheck). "*" is an array item; sim_setup.* is one value per control.
FIELDS = {
    # the plan
    "facts.*.id": checked("f + number, unique", "G1"),
    "facts.*.quote": checked("found on the card word for word", "G14"),
    "facts.*.fact": checked("author text policy", "G10"),
    "learning_goals.*": checked("1-4 goals; student text policy, no hidden value (a possibly hidden one warns), a word from another sim is a warning; each served by a chosen question", "G13", "G10", "G11", "G17"),
    "storyline": checked("author text policy", "G10"),
    "title": checked("present; student text policy, no hidden value (a possibly hidden one warns), a word from another sim is a warning", "G13", "G10", "G11"),
    "statement": checked("present; student text policy, no hidden value (a possibly hidden one warns), a word from another sim is a warning", "G13", "G10", "G11"),
    "slots.*.slot": checked("every requested slot, in order", "G13"),
    # each candidate: the why
    C + "goal": checked("an existing learning goal; together the chosen questions serve every goal", "G15", "G17"),
    C + "facts_used.*": checked("an existing fact, whose quote was found", "G15", "G14"),
    C + "scenario": checked("author text policy; 'Not possible:' is out", "G10", "G13"),
    # the sim
    C + "controls_used.*": checked("at least one; a control on the card; every control set in sim_setup is listed", "G1", "G4"),
    C + "observes.*": checked("at least one; a readout or tool on the card; a number when one is needed", "G1", "G8", "G9"),
    C + "sim_setup.*": checked("a control on the card, in range (a whole number where the control steps through them), or one of its options (as the control text or its label spells them, not a word that only describes the control); a number or text of level (a)'s shape; not a value the card keeps hidden (sent to students), a possibly hidden one warns", "G2", "G4", "G5", "G6", "G11"),
    C + "setup_instructions": checked("states every sim_setup value (a value the steps leave out is a reject); student text policy (a word from another sim is a reject), no hidden value, no key", "G2", "G7", "G10", "G11"),
    C + "measured_with": checked("a readout or tool on the card", "G1", "G2", "G8"),
    C + "kind": checked("one of predict, experiment, measure, explain", "G1", "G2"),
    C + "prompt": checked("level (a)'s format; student text policy (a word from another sim is a reject), no hidden value, no key; not a near-copy, nor of another chosen question", "G2", "G10", "G11", "G12", "G18"),
    # a choice question
    C + "choice.options.*.misconception": checked("author text policy; empty only on the keyed option", "G10", "G15"),
    C + "choice.options.*.text": checked("3-5 different options, the right one not the longest by 1.2 times or more (a warning); student text policy (a word from another sim is a warning, a possibly hidden number warns)", "G2", "G3", "G10", "G11"),
    C + "choice.options.*.feedback": checked("every option has one; verdict and no leaked key; a word from another sim is a warning, a possibly hidden number warns", "G2", "G3", "G10", "G11"),
    C + "choice.why_right": checked("names a fact of the plan; author text policy", "G15", "G10"),
    C + "choice.answer": checked("in range; the one option with no misconception", "G2", "G3", "G15"),
    # a written question
    C + "text.points.*.fact": checked("a fact of the plan, or 'seen'", "G15"),
    C + "text.points.*.point": checked("2-5 points, one rubric line each; author text policy", "G2", "G3", "G10"),
    C + "text.references.*": checked("at least one; author text policy; not copied into the prompt", "G2", "G3", "G10", "G11"),
    # an algebra question
    C + "algebra.symbols.*": checked("one LaTeX symbol, not d, mentioned in the prompt", "G2", "G3", "G10"),
    C + "algebra.derivation.*": checked("holds line by line; the last line is the key; not every line only restates the key", "G16", "G10"),
    C + "algebra.answer": checked("reads with the declared symbols; ends the derivation; not in the prompt", "G2", "G3", "G16", "G11"),
    # metadata
    C + "meta.topic": checked("author text policy", "G10"),
    C + "meta.concepts.*": checked("1-3 tags; length and markup", "G1", "G10"),
}
