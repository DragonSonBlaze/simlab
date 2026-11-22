"""Step 1 of level (b), in code: the sim card becomes the brief that call 1 receives (GENERATE_CALL §3).

Nothing here calls an LLM. The Card holds what every later check needs: each control with its range or its
options, and each readout and tool marked as giving a number or not.
"""

import math
import random
import re
from dataclasses import dataclass

from ..checks import NUMBER_TOKEN, is_number
from ..guardrails.injection import screen
from . import safety, schema
from .bank import example_for, hidden_values, load_bank
from .convert import example_as_reply
from .folding import fold

MAX_TOPIC_CHARS = 200
MIN_QUESTIONS, MAX_QUESTIONS = 1, 5
ANSWER_TYPES = ("choice", "text", "algebra")  # numeric stays frozen, as in level (a)
# The default mix (decision D1): a prediction, a written explanation, an algebra derivation, repeated.
DEFAULT_MIX = (("predict", "choice"), ("observe_explain", "text"), ("derive", "algebra"))

# Words on a card that say a readout shows no numbers.
NO_NUMBERS = ("no numbers", "without numbers", "no numeric", "not numeric", "qualitative")
# A tool "gives a number" when its `reads` names a unit ("length in cm") or a quantity it measures.
UNITS = r"(?:s|ms|cm|m|km|kg|g|V|mV|A|uA|mA|eV|J|N|C|nC|Hz|nm|deg|%|V/m|m/s|m/s\^2)"
READS_A_UNIT = re.compile(r"\bin\s+" + UNITS + r"(?![A-Za-z])")
READS_A_QUANTITY = re.compile(r"\b(magnitude|distance)\b", re.IGNORECASE)


NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")  # a control, readout or tool name; used with fullmatch
# The text fields that are read, by group. A value that is set but isn't text is a problem with the card.
TEXT_FIELDS = {
    "parameters": ("label", "unit", "control"),
    "readouts": ("label", "unit", "note"),
    "tools": ("label", "reads"),
}


def list_of(value):
    return value if isinstance(value, list) else []


def is_text(value):
    return isinstance(value, str)


def finite(value):
    """A number that can be compared and printed: not a bool, not NaN or infinity (an int is always finite)."""
    return is_number(value) and (isinstance(value, int) or math.isfinite(value))


def clean_items(simulation, group, problems, taken):
    """The usable entries of one group of the card (parameters, readouts or tools), as plain dicts with
    their text fields cleaned. Whatever is wrong is added to `problems` and the entry is left out; `taken`
    holds the names already used in the same namespace. Never raises."""
    raw = getattr(simulation, group, None)
    if raw is not None and raw != [] and not isinstance(raw, list):
        problems.append(f"{group} isn't a list")
    found = []
    for i, item in enumerate(list_of(raw)):
        if not isinstance(item, dict):
            problems.append(f"{group} item {i + 1} isn't an object")
            continue
        name = item.get("name")
        if name is None or (isinstance(name, str) and name == ""):
            continue
        if not is_text(name):
            problems.append(f"{group} item {i + 1} has a name that isn't text")
            continue
        if not NAME.fullmatch(name):
            problems.append(f"{name!r} isn't a plain name (letters, digits, underscore)")
            continue
        if name in taken:
            problems.append(f"two entries are named {name}")
            continue
        taken.add(name)
        clean = {"name": name, "min": item.get("min"), "max": item.get("max"), "default": item.get("default")}
        for field in TEXT_FIELDS[group]:
            value = item.get(field)
            if value is not None and not is_text(value):
                problems.append(f"{name}.{field} isn't text")
            clean[field] = value if is_text(value) else ""
        found.append(clean)
    return found


def takes_numbers(param):
    """Can a number be set on this control? Not when the card says "no numbers", when its default is text
    (a menu or a switch: "Sodium", "light bulb"), or when it has no unit, range or numeric default at all
    (checkboxes, "drag the magnet"). `param` is a cleaned entry (clean_items)."""
    if "no numbers" in param.get("control", "").lower():
        return False
    if isinstance(param.get("default"), str):
        return False
    has_range = is_number(param.get("min")) and is_number(param.get("max"))
    return bool(param.get("unit")) or has_range or is_number(param.get("default"))


def takes_whole_numbers(param):
    """Does the control only step through whole numbers? The card says so ("whole numbers"), or it is set by
    buttons and has no slider ("buttons below the pendulum"): a student can't set 1.5 on either. A slider with
    arrow buttons is a slider. A control that takes no numbers at all is not one."""
    text = param.get("control", "").lower()
    return takes_numbers(param) and ("whole number" in text or ("button" in text and "slider" not in text))


def build_controls(simulation, problems=None):
    problems = [] if problems is None else problems
    controls = []
    for param in clean_items(simulation, "parameters", problems, set()):
        low, high = param["min"], param["max"]
        controls.append(
            {
                "name": param["name"],
                "label": param["label"] or param["name"],
                "unit": param["unit"],
                "range": [low, high] if finite(low) and finite(high) and low <= high else None,
                "takes_numbers": takes_numbers(param),
                "whole_numbers": takes_whole_numbers(param),
                "control": param["control"],
            }
        )
    return controls


def readout_gives_number(readout):
    note = readout.get("note", "").lower()
    return bool(readout.get("unit")) and not any(phrase in note for phrase in NO_NUMBERS)


def tool_gives_number(tool):
    reads = tool.get("reads", "")
    return bool(READS_A_UNIT.search(reads) or READS_A_QUANTITY.search(reads))


def build_observables(simulation, problems=None):
    problems = [] if problems is None else problems
    taken, found = set(), []  # readouts and tools share one namespace: observes and measured_with name either
    for readout in clean_items(simulation, "readouts", problems, taken):
        found.append(
            {
                "name": readout["name"],
                "label": readout["label"] or readout["name"],
                "from": "readout",
                "gives_number": readout_gives_number(readout),
                "note": readout["note"],
            }
        )
    for tool in clean_items(simulation, "tools", problems, taken):
        found.append(
            {
                "name": tool["name"],
                "label": tool["label"] or tool["name"],
                "from": "tool",
                "gives_number": tool_gives_number(tool),
                "reads": tool["reads"],
            }
        )
    return found


class Card:
    """One simulation's card, as the checks use it.

    Never raises, whatever the card holds. Whatever is wrong with it is listed in `problems` (empty when the
    card is usable), and the entries that can't be read are left out of controls and observables. A card with
    problems is a G13 reject before anything else: level (a)'s code is never called with it."""

    def __init__(self, simulation):
        self.simulation = simulation
        self.problems = []
        title = getattr(simulation, "title", None)
        self.title = title if is_text(title) else ""
        self.controls = build_controls(simulation, self.problems)
        self.observables = build_observables(simulation, self.problems)
        self.control = {c["name"]: c for c in self.controls}
        self.observable = {o["name"]: o for o in self.observables}
        self.description = self._text_field("description")
        self.physics_model = self._text_field("physics_model")
        self._folded = None

    def _text_field(self, name):
        value = getattr(self.simulation, name, None)
        if value is not None and not is_text(value):
            self.problems.append(f"{name} isn't text")
        return value if is_text(value) else ""

    def items(self):
        """Every entry of parameters, readouts and tools that is an object, for the text of the card."""
        for group in ("parameters", "readouts", "tools"):
            for item in list_of(getattr(self.simulation, group, None)):
                if isinstance(item, dict):
                    yield item

    def segments(self):
        """The card's texts one by one: description, physics_model, then every text value of every entry."""
        parts = [self.description, self.physics_model]
        for item in self.items():
            parts += [value for value in item.values() if isinstance(value, str)]
        return parts

    def text(self):
        """Every word on the card in one string, for other users of the whole text."""
        return "\n".join(self.segments())

    def folded_segments(self):
        """`segments`, folded (folding.fold), the empty ones dropped. A quote has to sit inside one of them
        (G14), so it can't span two fields. Computed once."""
        if self._folded is None:
            self._folded = [folded for folded in (fold(part) for part in self.segments()) if folded]
        return self._folded


def possible_hidden_numbers(card):
    """For a sim with no example file: numbers in physics_model that appear nowhere else on the card
    (ASSUMPTIONS: "possibly hidden", a warning in student text). Single digits are formula coefficients
    (the 2 in 2 pi), not values, so they're left out."""
    elsewhere = set(
        NUMBER_TOKEN.findall("\n".join([card.description] + [str(value) for item in card.items() for value in item.values()]))
    )
    model = set(NUMBER_TOKEN.findall(card.physics_model))
    return {token for token in model - elsewhere if len(token.replace(".", "")) > 1}


def existing_titles(simulation):
    """Titles of the challenges already on this sim (for `avoid`)."""
    from ..models import Challenge  # here, so this module loads without the database

    found = Challenge.objects.filter(simulation=simulation).exclude(title="").order_by("id")
    return list(found.values_list("title", flat=True))


def existing_avoid(simulation):
    """What call 1 must not repeat: the titles and the question prompts already on this sim. Every one of
    them is sent while each sim has few (ASSUMPTIONS); a backend check before the call is FUTURE_SCOPE §14."""
    return {"titles": existing_titles(simulation), "prompts": existing_prompts(simulation)}


def existing_prompts(simulation):
    """Prompts of the questions already on this sim (for `avoid` and the novelty check G12). Prompts only."""
    from ..models import Question  # here, so this module loads without the database

    found = Question.objects.filter(challenge__simulation=simulation).order_by("id")
    return list(found.values_list("prompt", flat=True))


def default_slots(count):
    """The slots for `count` questions: the default mix, repeated. A count that isn't a number is 0, and
    one outside 0 to 5 is brought into it, so this never raises."""
    try:
        n = int(count)
    except (TypeError, ValueError, OverflowError):
        n = 0
    n = max(0, min(n, MAX_QUESTIONS))
    return [{"slot": i + 1, "pattern": DEFAULT_MIX[i % 3][0], "answer_type": DEFAULT_MIX[i % 3][1]} for i in range(n)]


def slot_problems(slots):
    """Why the request's slots can't be used ([] when they can): a list of 1 to 5 objects, each numbered in
    order from 1, with an answer type this level supports and a pattern that is text (or absent)."""
    if not isinstance(slots, list):
        return ["the slots must be a list"]
    if not MIN_QUESTIONS <= len(slots) <= MAX_QUESTIONS:
        return [f"Ask for {MIN_QUESTIONS} to {MAX_QUESTIONS} questions."]
    found = []
    for i, slot in enumerate(slots):
        if not isinstance(slot, dict):
            found.append(f"slot {i + 1}: isn't an object")
            continue
        number = slot.get("slot")
        if isinstance(number, bool) or not isinstance(number, int) or number != i + 1:
            found.append(f"slot {i + 1}: the slot number must be {i + 1}")
        if not any(slot.get("answer_type") == kind for kind in ANSWER_TYPES):
            found.append(f"slot {i + 1}: answer_type must be one of {', '.join(ANSWER_TYPES)}")
        if "pattern" in slot and not isinstance(slot["pattern"], str):
            found.append(f"slot {i + 1}: the pattern must be text")
    return found


def check_inputs(topic, slots):
    """Problems with the author's request, as short messages ([] when fine). The topic is untrusted text.
    Never raises."""
    try:
        problems = slot_problems(slots)
        if topic is not None and not isinstance(topic, str):
            problems.append("The topic must be text.")
        elif isinstance(topic, str):
            if len(topic) > MAX_TOPIC_CHARS:
                problems.append(f"The topic is too long (max {MAX_TOPIC_CHARS} characters).")
            if screen(topic):
                problems.append("The topic reads like an instruction; describe the physics instead.")
        return problems
    except Exception as exc:
        if not safety.net_on():
            raise
        safety.log_crash("the request check", exc)
        return ["The request couldn't be read."]


def pick_examples(title, bank, seed):
    """The sim's own example activity plus one other sim's, picked by the seed; a sim with no file of its
    own gets two other sims' activities (DESIGN §2). A bank too small gives fewer."""
    rng = random.Random(seed)
    own = example_for(bank, title)
    others = [example for example in bank if example is not own]
    if own is not None:
        return [own] + (rng.sample(others, 1) if others else [])
    return rng.sample(others, min(2, len(others)))


@dataclass
class Brief:
    payload: dict  # what call 1 receives; None when the brief couldn't be built
    examples: list  # the raw example activities that went in (the run records which)
    seed: int
    error: str = ""  # why there is no payload: a request or a card that can't be used


def avoid_lists(avoid):
    """{"titles": [...], "prompts": [...]} from whatever `avoid` is: only lists of text are kept."""
    avoid = avoid if isinstance(avoid, dict) else {}
    return {key: [item for item in list_of(avoid.get(key)) if isinstance(item, str)] for key in ("titles", "prompts")}


def build_brief(simulation, *, slots, topic="", seed, bank=None, avoid=None):
    """The brief for call 1: controls with ranges or options, observables, physics, the request, examples.
    Never raises: a request or a card that can't be used gives a Brief with an `error` and no payload."""
    try:
        return make_brief(simulation, slots, topic, seed, bank, avoid)
    except Exception as exc:
        if not safety.net_on():
            raise
        safety.log_crash("the brief", exc)
        return Brief(payload=None, examples=[], seed=seed, error=f"the brief couldn't be built ({safety.describe(exc)})")


def make_brief(simulation, slots, topic, seed, bank, avoid):
    problems = slot_problems(slots)
    if problems:
        return Brief(payload=None, examples=[], seed=seed, error="; ".join(problems))
    card = Card(simulation)
    problems = schema.card_problems(card)
    if problems:
        return Brief(payload=None, examples=[], seed=seed, error="the card can't be used: " + "; ".join(problems))
    bank = load_bank() if bank is None else bank
    bank = bank if isinstance(bank, list) else []
    examples = pick_examples(card.title, bank, seed)
    known = example_for(bank, card.title)
    if isinstance(avoid, list):
        avoid = {"prompts": avoid}
    payload = {
        "simulation": {
            "title": card.title,
            "description": card.description,
            "controls": card.controls,
            "observables": card.observables,
            "physics_model": card.physics_model,
            "hidden_values": hidden_values(known),
        },
        "request": {"level": "basic", "topic": topic.strip() if isinstance(topic, str) else "", "slots": slots},
        "examples": [example_as_reply(example, card=None, with_patterns=True) for example in examples],
        "avoid": avoid_lists(avoid),
    }
    return Brief(payload=payload, examples=examples, seed=seed)
