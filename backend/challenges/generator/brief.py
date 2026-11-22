"""Step 1 of level (b), in code: the sim card becomes the brief that call 1 receives (GENERATE_CALL §3).

Nothing here calls an LLM. The Card holds what every later check needs: each control with its range or its
options, and each readout and tool marked as giving a number or not.
"""

import random
import re
from dataclasses import dataclass

from ..guardrails.injection import screen
from ..checks import NUMBER_TOKEN, is_number
from .bank import example_for, hidden_values, load_bank
from .convert import example_as_reply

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


def takes_numbers(param):
    """Can a number be set on this control? Not when the card says "no numbers", when its default is text
    (a menu or a switch: "Sodium", "light bulb"), or when it has no unit, range or numeric default at all
    (checkboxes, "drag the magnet")."""
    if "no numbers" in (param.get("control") or "").lower():
        return False
    if isinstance(param.get("default"), str):
        return False
    has_range = is_number(param.get("min")) and is_number(param.get("max"))
    return bool(param.get("unit")) or has_range or is_number(param.get("default"))


def build_controls(simulation):
    controls = []
    for param in simulation.parameters or []:
        if not isinstance(param, dict) or not param.get("name"):
            continue
        low, high = param.get("min"), param.get("max")
        controls.append(
            {
                "name": param["name"],
                "label": param.get("label") or param["name"],
                "unit": param.get("unit") or "",
                "range": [low, high] if is_number(low) and is_number(high) else None,
                "takes_numbers": takes_numbers(param),
                "control": param.get("control") or "",
            }
        )
    return controls


def readout_gives_number(readout):
    note = (readout.get("note") or "").lower()
    return bool(readout.get("unit")) and not any(phrase in note for phrase in NO_NUMBERS)


def tool_gives_number(tool):
    reads = tool.get("reads") or ""
    return bool(READS_A_UNIT.search(reads) or READS_A_QUANTITY.search(reads))


def build_observables(simulation):
    found = []
    for readout in simulation.readouts or []:
        if isinstance(readout, dict) and readout.get("name"):
            found.append(
                {
                    "name": readout["name"],
                    "label": readout.get("label") or readout["name"],
                    "from": "readout",
                    "gives_number": readout_gives_number(readout),
                    "note": readout.get("note") or "",
                }
            )
    for tool in simulation.tools or []:
        if isinstance(tool, dict) and tool.get("name"):
            found.append(
                {
                    "name": tool["name"],
                    "label": tool.get("label") or tool["name"],
                    "from": "tool",
                    "gives_number": tool_gives_number(tool),
                    "reads": tool.get("reads") or "",
                }
            )
    return found


class Card:
    """One simulation's card, as the checks use it."""

    def __init__(self, simulation):
        self.simulation = simulation
        self.title = simulation.title or ""
        self.description = simulation.description or ""
        self.physics_model = simulation.physics_model or ""
        self.controls = build_controls(simulation)
        self.observables = build_observables(simulation)
        self.control = {c["name"]: c for c in self.controls}
        self.observable = {o["name"]: o for o in self.observables}

    def text(self):
        """Every word on the card, for the quote check (G14): description, physics, controls, readouts, tools."""
        parts = [self.description, self.physics_model]
        for group in (self.simulation.parameters, self.simulation.readouts, self.simulation.tools):
            for item in group or []:
                if isinstance(item, dict):
                    parts += [value for value in item.values() if isinstance(value, str)]
        return "\n".join(parts)


def possible_hidden_numbers(card):
    """For a sim with no example file: numbers in physics_model that appear nowhere else on the card
    (ASSUMPTIONS: "possibly hidden", a warning in student text). Single digits are formula coefficients
    (the 2 in 2 pi), not values, so they're left out."""
    elsewhere = set(NUMBER_TOKEN.findall("\n".join([card.description] + [
        str(value) for group in (card.simulation.parameters, card.simulation.readouts, card.simulation.tools)
        for item in group or [] if isinstance(item, dict) for value in item.values()
    ])))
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
    """The slots for `count` questions: the default mix, repeated."""
    return [
        {"slot": i + 1, "pattern": DEFAULT_MIX[i % 3][0], "answer_type": DEFAULT_MIX[i % 3][1]} for i in range(count)
    ]


def check_inputs(topic, slots):
    """Problems with the author's request, as short messages ([] when fine). The topic is untrusted text."""
    problems = []
    if not MIN_QUESTIONS <= len(slots) <= MAX_QUESTIONS:
        problems.append(f"Ask for {MIN_QUESTIONS} to {MAX_QUESTIONS} questions.")
    if any(slot.get("answer_type") not in ANSWER_TYPES for slot in slots):
        problems.append("Answer types are choice, text or algebra.")
    if len(topic or "") > MAX_TOPIC_CHARS:
        problems.append(f"The topic is too long (max {MAX_TOPIC_CHARS} characters).")
    if screen(topic or ""):
        problems.append("The topic reads like an instruction; describe the physics instead.")
    return problems


def pick_examples(title, bank, seed):
    """The sim's own example activity plus one other sim's, picked by the seed; a sim with no file of its
    own gets two other sims' activities (DESIGN §2)."""
    rng = random.Random(seed)
    own = example_for(bank, title)
    others = [example for example in bank if example is not own]
    if own is not None:
        return [own, rng.choice(others)]
    return rng.sample(others, 2)


@dataclass
class Brief:
    payload: dict  # what call 1 receives
    examples: list  # the raw example activities that went in (the run records which)
    seed: int


def build_brief(simulation, *, slots, topic="", seed, bank=None, avoid=None):
    """The brief for call 1: controls with ranges or options, observables, physics, the request, examples."""
    bank = load_bank() if bank is None else bank
    card = Card(simulation)
    examples = pick_examples(card.title, bank, seed)
    known = example_for(bank, card.title)
    payload = {
        "simulation": {
            "title": card.title,
            "description": card.description,
            "controls": card.controls,
            "observables": card.observables,
            "physics_model": card.physics_model,
            "hidden_values": hidden_values(known),
        },
        "request": {"level": "basic", "topic": (topic or "").strip(), "slots": slots},
        "examples": [example_as_reply(example, card=None, with_patterns=True) for example in examples],
        "avoid": {"titles": list((avoid or {}).get("titles", [])), "prompts": list((avoid or {}).get("prompts", []))},
    }
    return Brief(payload=payload, examples=examples, seed=seed)
