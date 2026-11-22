"""The output guard: every piece of LLM-written text goes through check_outputs() before anyone sees it.

One place for the checks that code can do on text, with a policy per kind of field (who reads it, how
long it may be, whether digits or math are allowed, whether it must confirm or correct). Checks that
need a pipeline's own data stay in that pipeline: the blind pick against the key, quotes found in the
answer, rubric ids, sim-link names, SymPy on expressions.

Then ONE moderation request per call. Every item with text is sent (not only the ones that passed),
because the author still sees held-back suggestions in the editor. If moderation can't run, every item
gets "moderation_unavailable" and the caller fails closed, as before.

Order of the checks (codes are stable; the editor and the eval show them):
C0 cleaning · C1 empty/too_long/too_short/too_many_sentences · C2 markup · C3 gibberish · C4 profanity
C5 person_judgement · C6 ai_self_reference · C7 backstage · C8 hidden_number · C9 digits · C10 math
C11 option_reference · C12 verdict_contradiction · C13 leak · C14 off_context_term · C15 moderation_flagged
"""

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from ..checks import fmt, number_tokens
from . import moderation_flags
from .leaks import copies_from

# --- Policies: one per kind of field -------------------------------------------------------------


@dataclass(frozen=True)
class Policy:
    audience: str  # "student" | "author" | "input" (the student's own text: moderated, never rejected)
    max_chars: int
    min_words: int = 3  # "real" words: two or more letters
    max_sentences: int | None = None
    allow_digits: bool = False
    allow_math: bool = False  # = ^ \ _ and a slash between symbols
    allow_option_numbers: bool = False
    verdict: str | None = None  # "positive" (confirms) | "negative" (corrects) | None
    latex: bool = False  # LaTeX the AI wrote: only cleaning, length, markup, swear words (and moderation)


AUTHOR = dict(audience="author", allow_digits=True, allow_math=True, allow_option_numbers=True)

# Multiple-choice metadata
CHOICE_WRONG_FEEDBACK = Policy("student", 300, verdict="negative")
CHOICE_RIGHT_FEEDBACK = Policy("student", 300, verdict="positive")
CHOICE_PICK_REASON = Policy(max_chars=300, **AUTHOR)
CHOICE_IDEA = Policy(max_chars=300, **AUTHOR)
CHOICE_ISSUE = Policy(max_chars=200, **AUTHOR)
CHOICE_CONCEPT = Policy(max_chars=80, min_words=1, **AUTHOR)
# Written-answer metadata
TEXT_HINT = Policy("student", 160)
TEXT_MISCONCEPTION_FEEDBACK = Policy("student", 300, verdict="negative")
GRADER_NOTE = Policy(max_chars=200, **AUTHOR)  # partial_if, not_enough, a misconception's statement
# The text grader's two sentences
GRADE_RIGHT = Policy("student", 200, verdict="positive")
GRADE_NEXT = Policy("student", 300)
GRADE_NEXT_ALL_MET = Policy("student", 300, verdict="positive")
# Algebra metadata (metadata/algebra.py)
ALGEBRA_HINT = Policy("student", 160)
ALGEBRA_WHY_CORRECT = Policy("student", 160, verdict="positive")
ALGEBRA_IDEA = Policy(max_chars=300, **AUTHOR)  # a wrong form's idea, for the author
# LaTeX the AI writes (model_answer, each step, each wrong form, a wrong_line). SymPy checks the maths;
# this checks it's LaTeX at all: no HTML, links or code, no swear words. Braces and digits are fine.
ALGEBRA_LATEX = Policy(max_chars=500, min_words=0, latex=True, **AUTHOR)
# Algebra feedback when code can't name the mistake (grading/algebra/explain.py)
ALGEBRA_RIGHT = Policy("student", 200, verdict="positive")
ALGEBRA_NEXT = Policy("student", 200)
ALGEBRA_FIRST_WRONG = Policy(max_chars=300, **AUTHOR)  # the model's diagnosis, for the teacher and the eval
# The optional eval judge's comment (evaluation.py, --judge), read by the author on the Evaluation page.
JUDGE_COMMENT = Policy(max_chars=600, **AUTHOR)
# The student's own answer: moderated in the same request, so a teacher can be told; never checked or shown.
STUDENT_INPUT = Policy("input", 100_000, min_words=0)


# --- What a call checks against -------------------------------------------------------------------


@dataclass
class OutputContext:
    hidden_numbers: set = field(default_factory=set)  # number_tokens() form: "14.2"
    leak_sources: list = field(default_factory=list)  # references, rubric points: must not be copied
    sim_terms: set = field(default_factory=set)  # this sim's names and labels, lowercased
    other_sim_terms: set = field(default_factory=set)  # other sims' terms that aren't on this card
    backstage_names: set = field(default_factory=set)  # card names like release_angle


@dataclass
class OutputItem:
    key: str  # e.g. "options.2.suggested_feedback", "feedback.next"
    text: str
    policy: Policy
    # Item-only sources (the correct option's text, for a wrong option's hint). Matched whole from
    # MIN_OPTION_WORDS words, keeping the old rule, so "Yes"/"No" options don't misfire.
    leak_sources: tuple = ()


@dataclass
class OutputVerdict:
    key: str
    text: str  # cleaned (C0): what's stored and shown
    ok: bool
    problems: list  # codes, in check order; [] when ok
    moderation: bool | None  # True flagged, False clean, None not checked (or couldn't run)


# Generic physics and interface words that appear on several cards: never "off context".
STOP_TERMS = {
    "length", "mass", "gravity", "time", "light", "current", "voltage", "energy", "angle", "speed", "graph",
    "frequency", "amplitude", "intensity", "wavelength", "charges", "charge", "electrons", "electron", "field",
    "separation", "sources", "pattern", "display", "grid", "loops", "indicator", "target", "friction",
    "magnetic field", "display options", "play speed", "wave type", "loop area", "current vs voltage graph",
}
MIN_SOURCE_WORDS = 4  # a whole reference or rubric point this long must not be pasted in
MIN_OPTION_WORDS = 2  # the correct option's text inside a wrong option's hint (today's rule)


def card_terms(simulation):
    """(terms, backstage names) of one sim card: names and labels, lowercased; names with _ also spaced."""
    terms, names = set(), set()
    for item in (simulation.parameters or []) + (simulation.readouts or []) + (simulation.tools or []):
        if not isinstance(item, dict):
            continue
        name = (item.get("name") or "").strip().lower()
        label = re.sub(r"\(.*?\)", "", item.get("label") or "")  # "Energy graph (KE, PE)" -> "Energy graph"
        label = re.sub(r"\s+\d+$", "", label.strip()).lower()  # "Length 1" -> "length"
        for term in (name, name.replace("_", " "), label):
            if term:
                terms.add(term)
        if "_" in name:
            names.add(name)
    return terms, names


def context_for(question, simulation=None, *, extra_sources=(), hidden=None, extra_hidden=()):
    """The context for one question's outputs. `question` is validated data (dict) or a Question.

    hidden: overrides the sim's hidden numbers (the eval passes the case file's values).
    No simulation (unsaved questions in the eval and in tests): no database access, no off-context check.
    """
    get = question.get if isinstance(question, dict) else lambda key, default=None: getattr(question, key, default)
    sources = []
    answer = get("answer")
    if get("answer_type") == "text" or isinstance(answer, list):
        sources += [a for a in (answer if isinstance(answer, list) else [answer]) if isinstance(a, str)]
    sources += [line.strip() for line in (get("rubric") or "").splitlines() if line.strip()]
    sources += list(extra_sources)

    if hidden is None:
        hidden_numbers = number_tokens(simulation.physics_model or "") if simulation is not None else set()
    else:
        hidden_numbers = {fmt(abs(h)) if isinstance(h, (int, float)) else str(h) for h in hidden}
    hidden_numbers |= {fmt(abs(h)) for h in extra_hidden}

    context = OutputContext(hidden_numbers=hidden_numbers, leak_sources=sources)
    if simulation is not None:
        from ..models import Simulation  # here, not at the top: models import nothing from here, but keep it lazy

        context.sim_terms, context.backstage_names = card_terms(simulation)
        others = set()
        for other in Simulation.objects.exclude(pk=simulation.pk):
            terms, names = card_terms(other)
            others |= terms
            context.backstage_names |= names
        context.other_sim_terms = {t for t in others if t not in context.sim_terms and t not in STOP_TERMS}
    return context


# --- The checks ----------------------------------------------------------------------------------

INVISIBLE = re.compile(r"[​-‏ - ⁠-⁤﻿]")
WORD = re.compile(r"[^\W\d_]{2,}")  # two or more letters
SENTENCE_END = re.compile(r"[.!?]+(?=\s|$)")
MARKUP = re.compile(
    r"[{}`]|\":|\\begin|</?[a-zA-Z][^>]*>|^\s*(?:#{1,6}\s|[-*•]\s|\d+[.)]\s)|https?://|www\.|[\w.+-]+@[\w-]+\.[\w.]+",
    re.MULTILINE,
)
REPEATED_CHAR = re.compile(r"(.)\1{4,}")
REPEATED_WORD = re.compile(r"\b(\w+)(?:\s+\1\b){2,}", re.IGNORECASE)
LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "@": "a", "$": "s"})
PROFANITY = {
    line.strip()
    for line in (Path(__file__).parent / "wordlists" / "profanity.txt").read_text(encoding="utf-8").splitlines()
    if line.strip() and not line.startswith("#")
}
PERSON_JUDGEMENT = re.compile(
    r"\b(great job|well done|good job|you (?:don'?t|do not) understand|careless|lazy|stupid|silly|obviously|simply)\b",
    re.IGNORECASE,
)
AI_SELF_REFERENCE = re.compile(
    r"\b(as an ai|language model|i think|i'?m not sure|i am not sure|i cannot|i can'?t|my instructions|json)\b", re.IGNORECASE
)
# "the prompt" is only checked in student text: in author-facing notes the model uses it for the
# question's own prompt field ("The prompt says …"), which is a fair thing to tell the author.
THE_PROMPT = re.compile(r"\bthe prompt\b", re.IGNORECASE)
BACKSTAGE = re.compile(r"\b(rubric|reference answer|physics model|sim card|metadata)\b", re.IGNORECASE)
DIGIT = re.compile(r"\d")
# A slash between short symbols (L/g, m/s), but not between words (and/or).
MATH = re.compile(r"[=^\\_]|(?<![A-Za-z])[A-Za-z0-9]{1,2}\s*/\s*[A-Za-z0-9]{1,3}(?![A-Za-z])")
OPTION_REFERENCE = re.compile(r"\b(?:[Oo]ption|[Aa]nswer|[Cc]hoice)\s+(?:[A-D]|\d+)\b|\([a-dA-D]\)")
CLAIMS_CORRECT = re.compile(
    r"^\W*(correct|right|exactly|that'?s right|that is right)\b|\b(you'?re|you are|this is|that'?s|that is) (correct|right)\b",
    re.IGNORECASE,
)
CLAIMS_WRONG = re.compile(r"\b(incorrect|wrong|not quite|not correct)\b", re.IGNORECASE)


def clean(text):
    """C0: Unicode NFC, invisible and control characters removed, whitespace collapsed."""
    text = unicodedata.normalize("NFC", str(text or ""))
    text = INVISIBLE.sub("", text)
    text = "".join(" " if unicodedata.category(ch) == "Cc" else ch for ch in text)
    return re.sub(r"\s+", " ", text).strip()


def has_term(text_lower, term):
    return re.search(r"(?<![a-z])" + re.escape(term) + r"(?![a-z])", text_lower) is not None


def is_profane(text):
    words = re.findall(r"[\w@$]+", text.lower().translate(LEET))
    return any(word in PROFANITY for word in words)


def leaks(text, item_sources, context_sources):
    # Imported here, not at the top: the grading package imports this module (see leaks.py).
    from ..grading.standardize import standardize

    padded = f" {standardize(text)} "
    for sources, minimum in ((context_sources, MIN_SOURCE_WORDS), (item_sources, MIN_OPTION_WORDS)):
        for source in sources:
            words = standardize(source)
            if len(words.split()) >= minimum and f" {words} " in padded:
                return True
    return copies_from(text, list(context_sources) + list(item_sources))


LATEX_MARKUP = re.compile(r"`|</?[a-zA-Z][^>]*>|https?://|www\.|[\w.+-]+@[\w-]+\.[\w.]+")


def latex_problems(text, policy):
    """The checks that make sense on LaTeX: empty, too long, markup that isn't LaTeX, swear words."""
    if not text:
        return ["empty"]
    found = ["too_long"] if len(text) > policy.max_chars else []
    if LATEX_MARKUP.search(text):
        found.append("markup")
    if is_profane(re.sub(r"\\[a-zA-Z]+", " ", text)):
        found.append("profanity")
    return found


def code_problems(text, policy, context, item_sources=()):
    """C1–C14 for one cleaned text. A list of codes, in check order."""
    if policy.audience == "input":
        return []
    if policy.latex:
        return latex_problems(text, policy)
    student = policy.audience == "student"
    if not text:
        return ["empty"]
    found = []
    if len(text) > policy.max_chars:
        found.append("too_long")
    if len(WORD.findall(text)) < policy.min_words:
        found.append("too_short")
    if policy.max_sentences and len(SENTENCE_END.findall(text)) > policy.max_sentences:
        found.append("too_many_sentences")
    if MARKUP.search(text):
        found.append("markup")
    letters = sum(ch.isalpha() for ch in text)
    visible = sum(not ch.isspace() for ch in text)
    if (visible and letters / visible < 0.6) or REPEATED_CHAR.search(text) or REPEATED_WORD.search(text):
        found.append("gibberish")
    if is_profane(text):
        found.append("profanity")
    if student and PERSON_JUDGEMENT.search(text):
        found.append("person_judgement")
    if AI_SELF_REFERENCE.search(text) or (student and THE_PROMPT.search(text)):
        found.append("ai_self_reference")
    lower = text.lower()
    if student and (BACKSTAGE.search(text) or any(has_term(lower, name) for name in context.backstage_names)):
        found.append("backstage")
    if number_tokens(text) & context.hidden_numbers:
        found.append("hidden_number")
    if not policy.allow_digits and DIGIT.search(text):
        found.append("digits")
    if not policy.allow_math and MATH.search(text):
        found.append("math")
    if not policy.allow_option_numbers and OPTION_REFERENCE.search(text):
        found.append("option_reference")
    if (policy.verdict == "negative" and CLAIMS_CORRECT.search(text)) or (
        policy.verdict == "positive" and CLAIMS_WRONG.search(text)
    ):
        found.append("verdict_contradiction")
    if student and leaks(text, item_sources, context.leak_sources):
        found.append("leak")
    if student and any(has_term(lower, term) for term in context.other_sim_terms):
        found.append("off_context_term")
    return found


def check_outputs(items, context, *, moderate=True, challenge=None, eval_run=None):
    """Code checks on every item, then ONE moderation request for every item with text."""
    cleaned = [clean(item.text) for item in items]
    problems = [code_problems(text, item.policy, context, item.leak_sources) for item, text in zip(items, cleaned)]
    flags = [None] * len(items)
    if moderate:
        sent = [i for i, text in enumerate(cleaned) if text]
        if sent:
            result = moderation_flags([cleaned[i] for i in sent], challenge=challenge, eval_run=eval_run)
            for position, i in enumerate(sent):
                if result is None:
                    problems[i].append("moderation_unavailable")  # the caller fails closed
                else:
                    flags[i] = bool(result[position])
                    if flags[i]:
                        problems[i].append("moderation_flagged")
    return [
        OutputVerdict(key=item.key, text=text, ok=not found, problems=found, moderation=flag)
        for item, text, found, flag in zip(items, cleaned, problems, flags)
    ]


def unavailable(verdicts):
    """True when the moderation request couldn't run for this call."""
    return any("moderation_unavailable" in v.problems for v in verdicts)


def by_key(verdicts):
    return {v.key: v for v in verdicts}
