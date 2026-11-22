"""Step 3 of level (b), in code: the gate G1-G18 (DESIGN §3 step 3, GENERATE_CALL §4).

Every check is its own function, so each can be tested alone. A check returns a list of Results: [] when the
candidate passes, one Result per problem when it doesn't. A Result carries the G-number, its level ("reject":
the candidate is out; "warn": it stays and the author is told), the reason, and where in the reply it was found.

The checks run on one candidate at a time (check_candidate), plus the plan once (check_plan: facts, goals,
title, statement). No LLM and no moderation request: check_outputs is called with moderate=False. The one
request to moderation per run belongs to the runner (b5).

Never a crash (DESIGN §3 step 3): every public entry point (check_reply, check_plan, check_candidate,
check_between) answers a bad reply, a bad card or a bad request with a reject, never an exception. The known
failures are handled where they happen; the try/except at the entry points is the last-resort net (safety.py),
off while tests run so that a bug still fails its test.

Level (a) is used as a library, read-only: ChallengeWriteSerializer (G2), check_setup (G7),
read / symbol_name (G3), steps_hold and the equivalence check (G16), check_outputs / card_terms / context_for (G10, G11).
"""

import math
import re
from dataclasses import dataclass, field
from decimal import Decimal

from ..author_serializers import ChallengeWriteSerializer
from ..checks import check_setup, fmt, is_number, number_tokens
from ..grading.algebra.compare import equivalent
from ..grading.algebra.derivation import steps_hold
from ..grading.algebra.parse import Unreadable, positive, read, read_relation, symbol_name
from ..guardrails.output import STOP_TERMS, card_terms, check_outputs, context_for
from . import brief, novelty, policies, safety, schema
from .bank import bank_questions, example_for, hidden_values, load_bank
from .brief import Card, possible_hidden_numbers
from .convert import ANSWER_BLOCKS, question_payload
from .folding import fold, fold_quote
from .safety import INTERNAL

REJECT, WARN = "reject", "warn"
MIN_QUOTE_WORDS = 3  # a quote shorter than this proves nothing about the card
FACT_ID = re.compile(r"f\d+")
FACT_MENTION = re.compile(r"\bf\d+\b")
MAX_GOALS = 4


@dataclass(frozen=True)
class Result:
    check: str  # "G4"
    level: str  # REJECT or WARN
    reason: str
    where: str = ""  # the field, e.g. "sim_setup.length" or "facts.1.quote"

    def __str__(self):
        return f"{self.check} {self.level}: {self.reason}" + (f" ({self.where})" if self.where else "")


def reject(check, reason, where=""):
    return Result(check, REJECT, reason, where)


def warn(check, reason, where=""):
    return Result(check, WARN, reason, where)


def rejected(results):
    return [r for r in results if r.level == REJECT]


def warnings(results):
    return [r for r in results if r.level == WARN]


def fired(results, level=REJECT):
    """The G-numbers that fired at this level."""
    return {r.check for r in results if r.level == level}


def crash(where, exc, level=REJECT):
    """The Result for an exception the net caught: logged with its traceback, and treated as a failure."""
    safety.log_crash(where, exc)
    return Result(INTERNAL, level, f"{where} crashed ({safety.describe(exc)}), so it is treated as rejected", where)


def card_reject(ctx):
    """One G13 reject per problem of the card, [] when it is usable. Checked before level (a)'s code is called."""
    return [reject("G13", f"this sim's card can't be used for generation: {p}", "card") for p in ctx.card.problems]


def goals_of(plan):
    """The plan's learning goals, [] when the plan or the field isn't what it should be (G1 reports that)."""
    goals = plan.get("learning_goals") if isinstance(plan, dict) else None
    return goals if isinstance(goals, list) else []


# --- What a check needs to know ---------------------------------------------------------------------


@dataclass
class GateContext:
    simulation: object  # the Simulation row (G2 needs its id; the guard looks at the other sims)
    card: Card
    slot: dict  # {"slot", "pattern", "answer_type"}
    plan: dict  # the reply's facts, learning_goals, title, statement
    facts: dict  # fact id -> fact
    bad_facts: dict  # fact id -> why its quote failed (G14)
    hidden: list  # numbers the card keeps from students
    possible_hidden: set  # number tokens that might be hidden, for a sim with no example file
    references: list  # (label, prompt) of every example and every question already on the sim (G12)
    candidate_schema: dict = field(default_factory=dict)
    term_cache: dict = field(default_factory=dict)  # the other sims' terms, worked out once per run (other_terms)

    @property
    def answer_type(self):
        return self.slot["answer_type"]

    def other_terms(self):
        """The words of the other sims' cards that this card doesn't use (other_sim_terms), once per run."""
        if "terms" not in self.term_cache:
            self.term_cache["terms"] = other_sim_terms(self.simulation, self.card)
        return self.term_cache["terms"]


def fact_problems(facts, card):
    """{fact id: reason} for every fact whose quote is not on the card word for word (G14).

    Both sides are folded first (folding.fold): case, spacing, curly quotes, dashes, ligatures, superscripts and
    invisible characters don't matter. A quote has to sit inside one text of the card (a description, the physics,
    a label, a note ...), starting and ending at a word boundary; the punctuation around it is not part of it,
    and an ellipsis inside it is not allowed (that is two quotes)."""
    found = {}
    for fact in facts:
        quote = fold_quote(fact.get("quote"))
        if len(quote.split()) < MIN_QUOTE_WORDS:
            found[fact["id"]] = f"the quote of {fact['id']} is too short to check"
        else:
            pattern = re.compile(r"(?<!\w)" + re.escape(quote) + r"(?!\w)")
            if not any(pattern.search(segment) for segment in card.folded_segments()):
                found[fact["id"]] = f"the quote of {fact['id']} isn't on the card"
    return found


def make_context(simulation, slot, plan, *, bank=None, skip=None, existing=(), term_cache=None):
    """The context for one slot's candidates.

    skip: (example title, question index) left out of the novelty references, so an example can be
    checked against all the others; the seeded-defect tests use it. existing: prompts already on the sim.
    term_cache: a dict shared by the contexts of one run, so the other sims' terms are read once."""
    bank = load_bank() if bank is None else bank
    card = Card(simulation)
    known = example_for(bank, card.title)
    plan = plan if isinstance(plan, dict) else {}  # a malformed reply is G1's to report, not a crash here
    existing = [prompt for prompt in existing if isinstance(prompt, str)] if isinstance(existing, (list, tuple)) else []
    raw_facts = plan.get("facts") if isinstance(plan.get("facts"), list) else []
    facts = [f for f in raw_facts if isinstance(f, dict) and isinstance(f.get("id"), str)]
    references = [
        (f"{example['simulation']['title']}, example question {index + 1}", question["prompt"])
        for example, index, question in bank_questions(bank)
        if skip != (example["simulation"]["title"], index)
    ]
    references += [("a question already on this sim", prompt) for prompt in existing]
    return GateContext(
        simulation=simulation,
        card=card,
        slot=slot,
        plan=plan,
        facts={f["id"]: f for f in facts},
        bad_facts=fact_problems(facts, card),
        hidden=[h["value"] for h in hidden_values(known)],
        possible_hidden=set() if known else possible_hidden_numbers(card),
        references=references,
        candidate_schema=schema.candidate_schema(card),
        term_cache={} if term_cache is None else term_cache,
    )


# --- The other sims' words (G10) ---------------------------------------------------------------------------------


def collapse(text):
    """One space between words: level (a)'s card_terms leaves two where it takes out "(B)"."""
    return " ".join(str(text).split())


def contains_term(text, term):
    return re.search(r"(?<![a-z])" + re.escape(term) + r"(?![a-z])", text) is not None


def other_sim_terms(simulation, card):
    """The words of every OTHER sim's card that this sim's card doesn't use, for the off-context-term guard.

    Built with level (a)'s card_terms, less its STOP_TERMS (generic physics words), with the spaces collapsed.
    Level (a) compared the terms as they came and fired on two good examples: Faraday's own "Magnetic Field (B)
    arrows" is stored with a double space, so it no longer matched itself and the other sim's "field arrows"
    fired. A term that sits inside one of this card's own terms is dropped for that reason. Empty when this
    card can't be read (the card check rejects it before this is used)."""
    from ..models import Simulation  # here, so this module loads without the database

    if card.problems:
        return set()
    own = {collapse(term) for term in card_terms(simulation)[0]}
    found = set()
    for other in Simulation.objects.exclude(pk=simulation.pk):
        try:
            terms = card_terms(other)[0]
        except Exception:  # another sim's card that can't be read has no terms to offer
            continue
        found |= {collapse(term) for term in terms}
    found -= STOP_TERMS | {""}
    return {term for term in found if not any(contains_term(mine, term) for mine in own)}


# --- Small helpers -----------------------------------------------------------------------------------


def normal(text):
    """The way two option texts are compared (G3): folded, so "doesn't" and "doesn’t" are the same."""
    return fold(text)


def setup_of(candidate):
    """sim_setup without the controls the model left null."""
    return {k: v for k, v in (candidate.get("sim_setup") or {}).items() if v is not None}


def blank(text):
    return not isinstance(text, str) or not text.strip()


def appears(value, description):
    """Is `value` one of the words or phrases in the control's own description (ignoring case)?"""
    pattern = r"(?<![A-Za-z0-9])" + re.escape(value.strip()) + r"(?![A-Za-z0-9])"
    return bool(value.strip()) and re.search(pattern, description or "", re.IGNORECASE) is not None


# --- G1: the reply matches the schema -----------------------------------------------------------------


def count_issues(candidate):
    """Counts G1 owns inside a candidate (LIMITS): concepts, references, derivation lines."""
    found = []
    for path, (low, high) in schema.LIMITS.items():
        if not path.startswith("slots.*.candidates.*."):
            continue
        steps = path.split(".")[4:]
        value = candidate
        for step in steps:
            value = value.get(step) if isinstance(value, dict) else None
        if isinstance(value, list) and not low <= len(value) <= high:
            found.append(schema.Issue(".".join(steps), "count", f"{'.'.join(steps)} needs {low} to {high} items, has {len(value)}"))
    return found


def candidate_issues(candidate, ctx):
    """Every G1 issue of one candidate: schema, the answer block of the slot's type, counts."""
    issues = schema.check(candidate, ctx.candidate_schema)
    if not isinstance(candidate, dict):
        return issues
    wanted = ctx.answer_type
    for block in ANSWER_BLOCKS:
        present = candidate.get(block) is not None
        if block == wanted and not present:
            issues.append(schema.Issue(block, "type", f"the {block} block is missing: the slot asks for a {wanted} question"))
        elif block != wanted and present:
            issues.append(schema.Issue(block, "extra", f"the {block} block must be null: the slot asks for a {wanted} question"))
    return issues + count_issues(candidate)


def g1_candidate(candidate, ctx, issues=None):
    issues = candidate_issues(candidate, ctx) if issues is None else issues
    return [reject("G1", issue.message, issue.path) for issue in issues]


CANDIDATE_PATH = re.compile(r"^slots\.\d+\.candidates\.\d+\.")


def plan_issues(reply, ctx):
    """Every G1 issue of the plan part of the reply: fields and types, 2-6 facts with ids f1, f2, ..., two
    candidates per slot. Problems inside a candidate belong to that candidate (candidate_issues)."""
    full = schema.reply_schema(ctx.card)
    found = [i for i in schema.check(reply, full) if not CANDIDATE_PATH.match(i.path)]
    if not isinstance(reply, dict):
        return found
    facts = reply.get("facts")
    if isinstance(facts, list):
        low, high = schema.LIMITS["facts"]
        if not low <= len(facts) <= high:
            found.append(schema.Issue("facts", "count", f"{low} to {high} facts are needed, there are {len(facts)}"))
        ids = [f.get("id") for f in facts if isinstance(f, dict)]
        for i, fact_id in enumerate(ids):
            if isinstance(fact_id, str) and not FACT_ID.fullmatch(fact_id):
                found.append(schema.Issue(f"facts.{i}.id", "format", f"{fact_id!r} isn't an id like f1"))
        text_ids = [i for i in ids if isinstance(i, str)]  # a non-text id is a type issue already (and may not be hashable)
        if len(set(text_ids)) != len(text_ids):
            found.append(schema.Issue("facts", "format", "two facts have the same id"))
    low, high = schema.LIMITS["slots.*.candidates"]
    for i, slot in enumerate(reply.get("slots") if isinstance(reply.get("slots"), list) else []):
        candidates = slot.get("candidates") if isinstance(slot, dict) else None
        if isinstance(candidates, list) and not low <= len(candidates) <= high:
            found.append(schema.Issue(f"slots.{i}.candidates", "count", f"each slot needs {low} candidates, slot {i + 1} has {len(candidates)}"))
    return found


def g1_plan(reply, ctx, issues=None):
    issues = plan_issues(reply, ctx) if issues is None else issues
    return [reject("G1", issue.message, issue.path) for issue in issues]


# --- G2: level (a)'s serializer accepts it -------------------------------------------------------------


def g2_serializer(candidate, ctx):
    """A dry run of ChallengeWriteSerializer on the candidate as the author API's question. Nothing is saved.
    The title, statement and goals are placeholders: they belong to the plan, not to this candidate."""
    payload = {
        "simulation": ctx.simulation.pk,
        "title": "Draft",
        "statement": "Draft",
        "learning_goals": ["Draft"],
        "questions": [question_payload(candidate, ctx.answer_type)],
    }
    serializer = ChallengeWriteSerializer(data=payload)
    if serializer.is_valid():
        return []
    errors = serializer.errors.get("questions")
    if not (isinstance(errors, list) and errors and isinstance(errors[0], dict)):
        return [reject("G2", f"level (a)'s serializer refuses it: {dict(serializer.errors)}")]
    return [reject("G2", " ".join(str(m) for m in messages), field_name) for field_name, messages in errors[0].items()]


# --- G3: the answer rules of each type -----------------------------------------------------------------


def g3_answer_rules(candidate, ctx):
    rules = {"choice": g3_choice, "text": g3_text, "algebra": g3_algebra}
    return rules[ctx.answer_type](candidate, ctx)


def g3_choice(candidate, ctx):
    block, found = candidate["choice"], []
    options = block["options"]
    if not 3 <= len(options) <= 5:
        found.append(reject("G3", f"a choice question has 3 to 5 options, this has {len(options)}", "choice.options"))
    texts = [normal(o["text"]) for o in options]
    for i, option in enumerate(options):
        if blank(option["text"]):
            found.append(reject("G3", f"option {i + 1} has no text", f"choice.options.{i}.text"))
        if blank(option["feedback"]):
            found.append(reject("G3", f"option {i + 1} has no feedback", f"choice.options.{i}.feedback"))
    if len(set(texts)) != len(texts):
        found.append(reject("G3", "two options have the same text", "choice.options"))
    if not 0 <= block["answer"] < len(options):
        found.append(reject("G3", f"the answer {block['answer']} isn't one of the {len(options)} options", "choice.answer"))
    else:
        found += length_cue(block)
    return found


LENGTH_CUE = 1.2  # the right option this much longer than the longest wrong one gives it away


def length_cue(block):
    """A warning when the keyed option is the longest by a clear margin: students can pick it by its length
    without the physics (a model tends to write the right option in the most words)."""
    lengths = [len(o["text"].strip()) for o in block["options"]]
    right = lengths[block["answer"]]
    wrong = [n for i, n in enumerate(lengths) if i != block["answer"]]
    if wrong and max(wrong) and right >= LENGTH_CUE * max(wrong):
        return [warn("G3", "the right option is the longest by a clear margin, a length cue students can use without the physics", "choice.options")]
    return []


def g3_text(candidate, ctx):
    block, found = candidate["text"], []
    points, references = block["points"], block["references"]
    if not 2 <= len(points) <= 5:
        found.append(reject("G3", f"a written question has 2 to 5 rubric points, this has {len(points)}", "text.points"))
    for i, row in enumerate(points):
        if blank(row["point"]):
            found.append(reject("G3", f"rubric point {i + 1} is empty", f"text.points.{i}.point"))
    if not references or any(blank(ref) for ref in references):
        found.append(reject("G3", "a written question needs at least one reference answer, none of them empty", "text.references"))
    return found


GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ", "eta": "η",
    "theta": "θ", "vartheta": "θ", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π", "rho": "ρ",
    "sigma": "σ", "tau": "τ", "phi": "φϕ", "varphi": "φϕ", "chi": "χ", "psi": "ψ", "omega": "ω", "Gamma": "Γ",
    "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
    "ell": "ℓ",
}
SUBSCRIPTS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def symbol_in_text(symbol, text):
    """Does the question's text mention this LaTeX symbol? "\\Phi" counts as Φ, "m_1" as m_1, m1 or m₁."""
    symbol = symbol.strip()
    if symbol.startswith("\\"):
        found = re.match(r"\\([A-Za-z]+)", symbol)
        if not found:
            return False  # "\\," or "\\1": a backslash with no command name
        command = found.group(1)  # a subscript on a Greek letter is not looked for
        return f"\\{command}" in text or any(ch in text for ch in GREEK.get(command, ""))
    base, _, sub = symbol.partition("_")
    sub = sub.strip("{} ")
    forms = {base + sub, base + "_" + sub, base + sub.translate(SUBSCRIPTS)} if sub else {base}
    return any(re.search(r"(?<![A-Za-z])" + re.escape(form) + r"(?![A-Za-z])", text) for form in forms)


def g3_algebra(candidate, ctx):
    block, found = candidate["algebra"], []
    symbols, key = block["symbols"], block["answer"]
    names = [symbol_name(s) for s in symbols]
    for i, (symbol, name) in enumerate(zip(symbols, names)):
        where = f"algebra.symbols.{i}"
        if name is None:
            found.append(reject("G3", f"{symbol!r} isn't one LaTeX symbol", where))
        elif name == "d":
            found.append(reject("G3", "no symbol may be named d: level (a)'s reader takes d\\sin as a differential", where))
        elif not symbol_in_text(symbol, candidate["prompt"]):
            found.append(reject("G3", f"the symbol {symbol} is declared but the prompt never mentions it", where))
    if len(set(names)) != len(names):
        found.append(reject("G3", "a symbol is declared twice", "algebra.symbols"))
    if None not in names:
        try:
            read(key, set(names))
        except Unreadable as problem:
            if problem.code == "unknown_symbols":
                used = ", ".join(problem.detail["unknown"])
                found.append(reject("G3", f"the key uses {used}, which isn't a declared symbol", "algebra.answer"))
            else:
                found.append(reject("G3", f"the key can't be read as LaTeX ({problem.code})", "algebra.answer"))
    return found


# --- G4, G5, G6: names, ranges and options on the card ----------------------------------------------------


def g4_names(candidate, ctx):
    """Every name is a control of the card; and the question has a scenario: it uses at least one control, and
    every control it sets is one it lists (a question that sets loops without listing it as used is a gap in
    what the model says it does)."""
    found = []
    if not candidate["controls_used"]:
        found.append(reject("G4", "the question uses no control, so it has no scenario to set up", "controls_used"))
    for key in setup_of(candidate):
        if key not in ctx.card.control:
            found.append(reject("G4", f"{key} isn't a control on this sim", f"sim_setup.{key}"))
        elif key not in candidate["controls_used"]:
            found.append(reject("G4", f"it sets {key} but doesn't list it as a control it uses", f"sim_setup.{key}"))
    for i, name in enumerate(candidate["controls_used"]):
        if name not in ctx.card.control:
            found.append(reject("G4", f"{name} isn't a control on this sim", f"controls_used.{i}"))
    return found


def g5_ranges(candidate, ctx):
    found = []
    for key, value in setup_of(candidate).items():
        control = ctx.card.control.get(key)
        if control is None or not is_number(value) or not control["takes_numbers"]:
            continue  # G4 and G6 own those
        label, unit = control["label"], control["unit"]
        if control["range"] is None:
            found.append(warn("G5", f"{label} has no range on the card: {value} can't be checked", f"sim_setup.{key}"))
            continue
        low, high = control["range"]
        if not low <= value <= high:
            found.append(reject("G5", f"{label} {value} {unit} is outside {low} to {high} {unit}".replace("  ", " "), f"sim_setup.{key}"))
    return found


# Words that describe a control rather than name one of its options: a value made only of these ("slider") is
# in the control's description but isn't something a student can choose.
GENERIC_WORDS = {
    "slider", "sliders", "menu", "preset", "presets", "button", "buttons", "arrow", "arrows", "checkbox", "checkboxes",
    "drag", "option", "options", "number", "numbers", "control", "controls", "with", "and", "or", "from", "to", "the", "a",
    "each", "below",
}


def only_generic_words(value):
    words = re.findall(r"[a-z0-9]+", fold(value))
    return bool(words) and all(word in GENERIC_WORDS for word in words)


def is_whole(value):
    """1.0 is whole; NaN and infinity are not."""
    return isinstance(value, int) or (math.isfinite(value) and value == int(value))


def g6_options(candidate, ctx):
    """A value a student can actually set: no number on a control that takes none, a whole number on a control
    that steps through them, and a text that is one of the control's options (as the card's control text or its
    label spells them: Wave Interference's "Sources on or off"), not just a word describing the control."""
    found = []
    for key, value in setup_of(candidate).items():
        control = ctx.card.control.get(key)
        if control is None:
            continue
        where = f"sim_setup.{key}"
        label = control["label"]
        if is_number(value) and not control["takes_numbers"]:
            found.append(reject("G6", f"{label} takes no numbers, so {value} can't be set", where))
        elif is_number(value) and control.get("whole_numbers") and not is_whole(value):
            found.append(reject("G6", f"{label} steps through whole numbers, so {value} can't be set", where))
        elif isinstance(value, str) and only_generic_words(value):
            found.append(reject("G6", f"{value!r} describes the control, it isn't one of the options of {label} ({control['control']})", where))
        elif isinstance(value, str) and not (appears(value, control["control"]) or appears(value, control["label"])):
            found.append(reject("G6", f"{value!r} isn't one of the options of {label} ({control['control']})", where))
    return found


# --- G7: the steps mention every value ----------------------------------------------------------------------


def g7_steps(candidate, ctx):
    """Level (a)'s check_setup, keeping only its "the steps don't mention it" problems (G5 and G6 own the rest).
    A value the written steps never mention is a scenario the student can't reproduce, so it is a reject."""
    card = {p["name"]: p for p in (ctx.simulation.parameters or []) if isinstance(p, dict) and p.get("name")}
    question = {"sim_setup": setup_of(candidate), "setup_instructions": candidate["setup_instructions"]}
    problems = check_setup(0, question, card, ctx.card.title or "this sim")
    return [reject("G7", p["message"], "setup_instructions") for p in problems if p["field"] == "setup_instructions"]


# --- G8, G9: observables -----------------------------------------------------------------------------------


def g8_observables(candidate, ctx):
    found = []
    if not candidate["observes"]:
        found.append(reject("G8", "the question observes no readout or tool, so there is nothing for the student to look at", "observes"))
    for i, name in enumerate(candidate["observes"]):
        if name not in ctx.card.observable:
            found.append(reject("G8", f"{name} isn't a readout or tool on this sim", f"observes.{i}"))
    name = candidate["measured_with"]
    if name and name not in ctx.card.observable:
        found.append(reject("G8", f"{name} isn't a readout or tool on this sim", "measured_with"))
    return found


def needs_a_number(candidate, ctx):
    """A question that takes a measurement: a derive_then_measure slot, or one the model itself calls "measure"."""
    return ctx.slot.get("pattern") == "derive_then_measure" or candidate["kind"] == "measure"


def g9_numbers(candidate, ctx):
    if not needs_a_number(candidate, ctx):
        return []
    names = list(candidate["observes"]) + ([candidate["measured_with"]] if candidate["measured_with"] else [])
    if any(ctx.card.observable.get(name, {}).get("gives_number") for name in names):
        return []
    return [reject("G9", "the question needs a number from the sim, but nothing it observes gives one", "observes")]


# --- G10, G11: the output guard and leaks --------------------------------------------------------------------

# Problem codes of level (a)'s guard that are G11's (a hidden value or the key written in student text).
G11_CODES = {"hidden_number", "leak"}
PROBLEM_WORDS = {
    "empty": "is empty",
    "too_long": "is too long",
    "too_short": "is too short",
    "too_many_sentences": "has too many sentences",
    "markup": "has markup or a link in it",
    "gibberish": "reads as gibberish",
    "profanity": "has a swear word in it",
    "person_judgement": "judges the student",
    "ai_self_reference": "talks about the AI or the prompt",
    "backstage": "names something backstage (the rubric, a reference answer, a control's code name)",
    "hidden_number": "contains a value the card keeps from students",
    "digits": "contains digits",
    "math": "contains maths",
    "option_reference": "refers to an option by its letter or number",
    "verdict_contradiction": "says the opposite of what this option is",
    "leak": "copies the answer",
    "off_context_term": "uses a word from another simulation",
}


# The texts a student must follow word by word: a word from another sim there is a reject. In any other student
# text (title, statement, goals, options, feedback) it may be honest story ("its gravity sensor is broken"), so
# it is a warning.
STEPS_AND_PROMPT = {"prompt", "setup_instructions"}


def run_guard(items, context):
    """Level (a)'s output guard on `items`, with no moderation request (the runner makes that one)."""
    found = []
    for verdict in check_outputs(items, context, moderate=False):
        for code in verdict.problems:
            check = "G11" if code in G11_CODES else "G10"
            reason = f"{verdict.key} {PROBLEM_WORDS.get(code, code)}"
            if code == "off_context_term":
                level = reject if verdict.key in STEPS_AND_PROMPT else warn
                found.append(level(check, reason, verdict.key))
            else:
                found.append(reject(check, reason, verdict.key))
    return found


def guard_context(question, ctx, hidden, keys=()):
    """Level (a)'s context for one question, adjusted for level (b).

    - Only a written question's reference answers are "the key" the prompt and steps may not copy. Level (a)
      also counts the rubric points, but a rubric point naturally echoes the prompt ("the period for the
      light bob and the heavy bob"), and the bank's own Pendulum question does.
    - The other sims' words are built here (other_sim_terms), not by level (a)'s context_for, which compared
      them badly (see other_sim_terms).
    """
    context = context_for(question, ctx.simulation, hidden=hidden)
    context.leak_sources = list(keys)
    context.other_sim_terms = ctx.other_terms()
    return context


def guard_candidate(candidate, ctx):
    """The guard on every text of a candidate: G10 and G11 results together."""
    student, author = policies.items_for_candidate(candidate, ctx.answer_type)
    question = question_payload(candidate, ctx.answer_type)
    keys = question["answer"] if ctx.answer_type == "text" else []
    # Students must not see hidden values; the author's notes may mention them.
    found = run_guard(student, guard_context(question, ctx, ctx.hidden, keys))
    return found + run_guard(author, guard_context(question, ctx, [], keys))


def guard_plan(reply, ctx):
    student, author = policies.items_for_plan(reply)
    question = {}  # the plan has no key of its own: only the hidden values matter
    found = run_guard(student, guard_context(question, ctx, ctx.hidden))
    return found + run_guard(author, guard_context(question, ctx, []))


def plan_texts(reply):
    """(where, text) of the plan's student texts: title, statement, goals."""
    return [("title", reply["title"]), ("statement", reply["statement"])] + [
        (f"learning_goals.{i}", goal) for i, goal in enumerate(reply["learning_goals"])
    ]


def g10_text_policy(candidate, ctx, guard=None):
    guard = guard_candidate(candidate, ctx) if guard is None else guard
    return [r for r in guard if r.check == "G10"]


def compact(latex):
    return re.sub(r"\\left|\\right|\s+", "", latex or "")


def student_text(candidate):
    """The text a student reads in a candidate (prompt, steps, options), for the leak and hidden-value checks."""
    texts = [candidate["prompt"], candidate["setup_instructions"]]
    if candidate.get("choice"):
        texts += [o["text"] for o in candidate["choice"]["options"]]
    return texts


def g11_leaks(candidate, ctx, guard=None):
    """No hidden value in student text or in sim_setup; the key not in the prompt or steps. The guard finds a hidden
    value and a written answer in a text; the algebra key is compared here, spacing ignored. (Level (a)'s
    check_leaked_answers is not used: it only knows numeric keys, and level (b) has none.)"""
    guard = guard_candidate(candidate, ctx) if guard is None else guard
    found = [r for r in guard if r.check == "G11"]
    if ctx.answer_type == "algebra":
        key = compact(candidate["algebra"]["answer"])
        for where in ("prompt", "setup_instructions"):
            if key and key in compact(candidate[where]):
                found.append(reject("G11", f"the key is written in the {where}", where))
    found += g11_setup_values(candidate, ctx)
    student, _ = policies.items_for_candidate(candidate, ctx.answer_type)
    found += maybe_hidden([(item.key, item.text) for item in student], ctx, setup_of(candidate))
    return found


def hidden_forms(values):
    """The hidden values as the guard writes them (level (a)'s context_for): fmt of a number's size, else its text."""
    return {fmt(abs(h)) if is_number(h) else str(h) for h in values}


def g11_setup_values(candidate, ctx):
    """sim_setup is sent to students (level (a)'s student question includes it), so a value in it is student text:
    a number equal to a value the card keeps hidden would give it away, and "gravity": 14.2 would give away
    Planet X's gravity. Reads the numbers as fmt() writes them, so 14.20 is 14.2."""
    hidden, found = hidden_forms(ctx.hidden), []
    for key, value in setup_of(candidate).items():
        if is_number(value) and fmt(abs(value)) in hidden:
            label = ctx.card.control.get(key, {}).get("label", key)
            found.append(reject("G11", f"{label} {fmt(value)} is a value the card keeps hidden, and sim_setup is sent to students", f"sim_setup.{key}"))
    return found


def possible_forms(ctx):
    """ctx.possible_hidden written the way number_tokens() writes a number ("0.50" and "0.5" are the same)."""
    return {fmt(Decimal(token)) for token in ctx.possible_hidden}


def maybe_hidden(texts, ctx, setup=None):
    """A warning for each text (where, text) with a number that might be a value the card keeps hidden: a sim with
    no example file has no list of them, so any number only the physics model has is suspect (ASSUMPTIONS)."""
    possible = possible_forms(ctx)
    if not possible:
        return []
    found = []
    for where, text in texts:
        maybe = number_tokens(text if isinstance(text, str) else "") & possible
        if maybe:
            found.append(warn("G11", f"{', '.join(sorted(maybe))} may be a value the card keeps hidden", where))
    for key, value in (setup or {}).items():
        shown = fmt(abs(value)) if is_number(value) else None
        maybe = {shown} & possible if shown else number_tokens(value if isinstance(value, str) else "") & possible
        if maybe:
            found.append(warn("G11", f"{', '.join(sorted(maybe))} may be a value the card keeps hidden, and sim_setup is sent to students", f"sim_setup.{key}"))
    return found


# --- G12: novelty --------------------------------------------------------------------------------------------


def g12_novelty(candidate, ctx):
    found = []
    for label, text in ctx.references:
        score = novelty.similarity(candidate["prompt"], text)
        if score >= novelty.THRESHOLD:
            found.append(reject("G12", f"the prompt is a near-copy of {label} (similarity {score:.2f})", "prompt"))
    return found


# --- G13: structure ------------------------------------------------------------------------------------------


def g13_candidate(candidate, ctx):
    scenario = candidate["scenario"].strip()
    if scenario.lower().startswith("not possible:"):
        return [reject("G13", f"the model says this slot isn't possible: {scenario[len('not possible:'):].strip()}", "scenario")]
    return []


def g13_plan(reply, slots):
    """The challenge as a whole: title, statement, 1-4 goals, and every requested slot filled in order.
    `slots` is the request's slots. A failure here fails the run."""
    found = []
    if blank(reply.get("title")):
        found.append(reject("G13", "the challenge has no title", "title"))
    if blank(reply.get("statement")):
        found.append(reject("G13", "the challenge has no statement", "statement"))
    goals = reply.get("learning_goals")
    if not isinstance(goals, list) or not 1 <= len(goals) <= MAX_GOALS or any(blank(g) for g in goals):
        found.append(reject("G13", f"1 to {MAX_GOALS} learning goals are needed, none of them empty", "learning_goals"))
    filled = reply.get("slots") if isinstance(reply.get("slots"), list) else []
    numbers = [s.get("slot") if isinstance(s, dict) else None for s in filled]
    if numbers != [slot["slot"] for slot in slots]:
        found.append(reject("G13", f"the slots must be {[s['slot'] for s in slots]} in order, they are {numbers}", "slots"))
    for i, slot in enumerate(filled):
        candidates = slot.get("candidates") if isinstance(slot, dict) else None
        if not isinstance(candidates, list) or not candidates:
            found.append(reject("G13", f"slot {i + 1} has no candidate", f"slots.{i}.candidates"))
    return found


# --- G14: quotes ----------------------------------------------------------------------------------------------


def g14_facts(reply, ctx):
    """Every fact's quote is on the card word for word, ignoring case and spacing. A fact that fails is
    rejected; so is any candidate that uses it (g14_candidate)."""
    facts = [f for f in reply.get("facts", []) if isinstance(f, dict) and isinstance(f.get("id"), str)]
    index = {f["id"]: i for i, f in enumerate(facts)}
    return [reject("G14", reason, f"facts.{index[fact_id]}.quote") for fact_id, reason in fact_problems(facts, ctx.card).items()]


def g14_candidate(candidate, ctx):
    used = list(candidate["facts_used"])
    if candidate.get("text"):
        used += [row["fact"] for row in candidate["text"]["points"]]
    if candidate.get("choice"):
        used += FACT_MENTION.findall(candidate["choice"]["why_right"])
    return [
        reject("G14", f"it uses {fact_id}, whose quote isn't on the card", "facts_used")
        for fact_id in dict.fromkeys(used)
        if fact_id in ctx.bad_facts
    ]


# --- G15: references hold, and the decision agrees with its explanation ---------------------------------------


def g15_references(candidate, ctx):
    found = []
    goal, facts_used = candidate["goal"], candidate["facts_used"]
    goals = len(goals_of(ctx.plan))
    if not 1 <= goal <= goals:
        found.append(reject("G15", f"goal {goal} isn't one of the {goals} learning goals", "goal"))
    if not facts_used:
        found.append(reject("G15", "the candidate names no fact it rests on", "facts_used"))
    for i, fact_id in enumerate(facts_used):
        if fact_id not in ctx.facts:
            found.append(reject("G15", f"{fact_id} isn't a fact of the plan", f"facts_used.{i}"))
    if ctx.answer_type == "choice":
        found += g15_choice(candidate["choice"], ctx)
    elif ctx.answer_type == "text":
        for i, row in enumerate(candidate["text"]["points"]):
            if row["fact"] != "seen" and row["fact"] not in ctx.facts:
                found.append(reject("G15", f"rubric point {i + 1} rests on {row['fact']!r}, which isn't a fact or 'seen'", f"text.points.{i}.fact"))
    return found


def g15_choice(block, ctx):
    found = []
    no_misconception = [i for i, o in enumerate(block["options"]) if blank(o["misconception"])]
    if len(no_misconception) != 1:
        found.append(reject("G15", f"exactly one option has no misconception (the right one), {len(no_misconception)} do", "choice.options"))
    elif no_misconception[0] != block["answer"]:
        found.append(
            reject(
                "G15",
                f"the key is option {block['answer'] + 1} but the option with no misconception is option {no_misconception[0] + 1}",
                "choice.answer",
            )
        )
    named = FACT_MENTION.findall(block["why_right"])
    if not named:
        found.append(reject("G15", "why_right names no fact", "choice.why_right"))
    for fact_id in dict.fromkeys(named):
        if fact_id not in ctx.facts:
            found.append(reject("G15", f"why_right names {fact_id}, which isn't a fact of the plan", "choice.why_right"))
    return found


# --- G16: the derivation ---------------------------------------------------------------------------------------


def g16_derivation(candidate, ctx):
    """The derivation holds line by line (level (a)'s steps_hold, 8 random points), its last line is the key, and
    it does some work: not every line is just the key again."""
    if ctx.answer_type != "algebra":
        return []
    block = candidate["algebra"]
    names = [symbol_name(s) for s in block["symbols"]]
    if None in names:
        return []  # G3 reports the symbol; there is nothing to check the derivation against
    try:
        key = read(block["answer"], set(names))
    except Unreadable:
        return []  # G3 reports the key
    where = "algebra.derivation"
    try:
        left, _ = read_relation(block["derivation"][-1], set(names))
    except (Unreadable, IndexError):
        return [reject("G16", "the last line of the derivation can't be read as one equation", where)]
    unknown = getattr(left, "name", None)
    if not unknown or unknown in names or not steps_hold(block["derivation"], unknown, key, set(names)):
        return [reject("G16", "the derivation doesn't hold line by line and end at the key", where)]
    if all(restates_key(line, unknown, key, names) for line in block["derivation"]):
        return [reject("G16", "the derivation only restates the key", where)]
    return []


def restates_key(line, unknown, key, names):
    """Is this line just "unknown = the key" again, in other words (g = 4\\pi^2 L/T^2, then g = 4\\pi^2 L T^{-2})?

    A line that can't be read with the declared symbols (one with an intermediate, like Faraday's
    \\varepsilon = N\\varepsilon_1) is a line that does some work, so it is not a restatement."""
    try:
        left, right = read_relation(line, set(names))
    except Unreadable:
        return False
    declared = {positive(name) for name in names}
    if left != positive(unknown) or not right.free_symbols <= declared:
        return False
    return equivalent(right, key, declared)


# --- Running the gate -------------------------------------------------------------------------------------------

# G-number -> the functions that implement it (the plan-level ones first). The report and the tests use it.
CHECKS = {
    "G1": (g1_plan, g1_candidate),
    "G2": (g2_serializer,),
    "G3": (g3_answer_rules,),
    "G4": (g4_names,),
    "G5": (g5_ranges,),
    "G6": (g6_options,),
    "G7": (g7_steps,),
    "G8": (g8_observables,),
    "G9": (g9_numbers,),
    "G10": (g10_text_policy,),
    "G11": (g11_leaks,),
    "G12": (g12_novelty,),
    "G13": (g13_plan, g13_candidate),
    "G14": (g14_facts, g14_candidate),
    "G15": (g15_references,),
    "G16": (g16_derivation,),
}  # G17 and G18 (between the chosen questions) are added after check_between, at the end of this file

# Blocking G1 problems make the other checks meaningless (a field is missing or has the wrong type);
# a bad name or an extra field doesn't: the check for that name reports it too.
BLOCKING = {"type", "missing"}


def check_candidate(candidate, ctx):
    """G1 to G16 for one candidate, as a list of Results. Never raises (see safety.py for the last resort)."""
    results = []
    try:
        if ctx.card.problems:
            return card_reject(ctx)  # level (a)'s code is never called with a card it can't read
        issues = candidate_issues(candidate, ctx)
        results = g1_candidate(candidate, ctx, issues)
        if any(issue.kind in BLOCKING for issue in issues):
            return results
        guard = guard_candidate(candidate, ctx)
        results += g2_serializer(candidate, ctx) + g3_answer_rules(candidate, ctx)
        for check in (g4_names, g5_ranges, g6_options, g7_steps, g8_observables, g9_numbers):
            results += check(candidate, ctx)
        results += g10_text_policy(candidate, ctx, guard) + g11_leaks(candidate, ctx, guard)
        for check in (g12_novelty, g13_candidate, g14_candidate, g15_references, g16_derivation):
            results += check(candidate, ctx)
        return results
    except Exception as exc:
        if not safety.net_on():
            raise
        return results + [crash("the candidate", exc)]


def check_plan(reply, slots, ctx):
    """The checks on the plan: G1 (fields, facts, slots), G13 (title, statement, goals, slots), G14 (quotes),
    and the guard on the title, statement, goals, storyline and facts. A reject here fails the run (G13)
    or drops a fact (G14). Never raises."""
    results = []
    try:
        if ctx.card.problems:
            return card_reject(ctx)
        issues = plan_issues(reply, ctx)
        results = g1_plan(reply, ctx, issues)
        if any(issue.kind in BLOCKING for issue in issues):
            return results  # a field is missing or has the wrong type: nothing else can be read
        results += g13_plan(reply, slots)
        results += g14_facts(reply, ctx)
        results += guard_plan(reply, ctx)
        results += maybe_hidden(plan_texts(reply), ctx)
        return results
    except Exception as exc:
        if not safety.net_on():
            raise
        return results + [crash("the plan", exc)]


def check_reply(simulation, reply, slots, *, bank=None, existing=()):
    """The whole gate on a reply: {"plan": results, "slots": [[results of each candidate] per slot]}.

    Never raises on a bad reply, a bad card or a bad request: a request or a card that can't be used is a G13
    reject before anything else, and a reply whose plan can't be read (not an object, a field missing or of the
    wrong type) stops at G1. A crash inside one candidate costs that candidate only (check_candidate)."""
    try:
        bank = load_bank() if bank is None else bank
        bad = brief.slot_problems(slots)
        if bad:
            return {"plan": [reject("G13", "the request can't be used: " + "; ".join(bad), "request")], "slots": []}
        problems = schema.card_problems(Card(simulation))
        if problems:
            return {"plan": [reject("G13", f"this sim's card can't be used for generation: {p}", "card") for p in problems], "slots": []}
        terms = {}  # the other sims' words, read once for the whole reply
        plan_context = make_context(simulation, slots[0], reply, bank=bank, existing=existing, term_cache=terms)
        out = {"plan": check_plan(reply, slots, plan_context), "slots": []}
        if any(issue.kind in BLOCKING for issue in plan_issues(reply, plan_context)):
            return out  # the plan can't be read, so neither can the slots
        for slot, entry in zip(slots, reply.get("slots", [])):
            context = make_context(simulation, slot, reply, bank=bank, existing=existing, term_cache=terms)
            out["slots"].append([check_candidate(candidate, context) for candidate in entry.get("candidates", [])])
        return out
    except Exception as exc:
        if not safety.net_on():
            raise
        return {"plan": [crash("the reply", exc)], "slots": []}


# --- G17, G18: between the chosen questions --------------------------------------------------------------------


def check_between(reply, chosen):
    """The chosen questions as a set, one per slot, after picking: what code can check between them.

    G17 (warn): every learning goal is served by at least one chosen question.
    G18 (reject): no chosen question is a near-copy of another; the later one is rejected, so the pick can try
    that slot's other candidate. Whether the questions fit together beyond this is the evaluate call's job.
    Never raises: anything unexpected is one INTERNAL warning."""
    try:
        found = []
        chosen = [c if isinstance(c, dict) else {} for c in (chosen if isinstance(chosen, list) else [])]
        goals = reply.get("learning_goals") if isinstance(reply, dict) else None
        served = {c.get("goal") for c in chosen if type(c.get("goal")) is int}
        for number in range(1, len(goals) + 1 if isinstance(goals, list) else 1):
            if number not in served:
                found.append(warn("G17", f"no question serves learning goal {number}", "learning_goals"))
        for j, later in enumerate(chosen):
            for i in range(j):
                score = novelty.similarity(str(chosen[i].get("prompt", "")), str(later.get("prompt", "")))
                if score >= novelty.THRESHOLD:
                    found.append(reject("G18", f"slot {j + 1}'s question is a near-copy of slot {i + 1}'s (similarity {score:.2f})", f"slots.{j}"))
        return found
    except Exception as exc:
        if not safety.net_on():
            raise
        return [crash("the checks between questions", exc, level=WARN)]


CHECKS["G17"] = CHECKS["G18"] = (check_between,)
