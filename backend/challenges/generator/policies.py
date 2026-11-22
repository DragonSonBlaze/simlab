"""Level (b)'s output-guard policies: one per kind of text call 1 writes (G10, G11).

Level (a)'s own policies (guardrails/output.py) are for short hints and suggestions: no digits, no maths. A
challenge's questions, steps and options need both, so level (b) defines its own, with the same Policy class
and the same checks (length, markup, tone, no "Right" in a wrong option's feedback, no backstage words).
Student text is what a student reads; author text is for the reviewing author, who sees it beside the form.

items_for_plan() and items_for_candidate() list every text a reply holds, each with its policy. The coverage
test in tests_validate.py checks that no string field of the schema is left out.
"""

from ..guardrails.output import ALGEBRA_LATEX, AUTHOR, OutputItem, Policy

STUDENT = dict(audience="student", allow_digits=True, allow_math=True)

# What a student reads
TITLE = Policy(max_chars=120, min_words=2, audience="student", allow_digits=True)
STATEMENT = Policy(max_chars=700, min_words=10, **STUDENT)
LEARNING_GOAL = Policy(max_chars=250, min_words=4, **STUDENT)
SETUP_STEPS = Policy(max_chars=700, min_words=8, **STUDENT)
PROMPT = Policy(max_chars=700, min_words=6, **STUDENT)
OPTION = Policy(max_chars=300, min_words=1, **STUDENT)  # "Doubles." is a fair option
WRONG_FEEDBACK = Policy(max_chars=450, min_words=6, verdict="negative", **STUDENT)
RIGHT_FEEDBACK = Policy(max_chars=450, min_words=6, verdict="positive", **STUDENT)

# What the author reads beside the form
FACT = Policy(max_chars=250, min_words=4, **AUTHOR)
STORYLINE = Policy(max_chars=300, min_words=6, **AUTHOR)
SCENARIO = Policy(max_chars=350, min_words=6, **AUTHOR)
MISCONCEPTION = Policy(max_chars=200, min_words=2, **AUTHOR)
WHY_RIGHT = Policy(max_chars=350, min_words=4, **AUTHOR)
RUBRIC_POINT = Policy(max_chars=350, min_words=4, **AUTHOR)
REFERENCE_ANSWER = Policy(max_chars=900, min_words=10, **AUTHOR)
TOPIC = Policy(max_chars=80, min_words=1, **AUTHOR)
# A concept is a tag that may be a formula ("emf = N ΔΦ / Δt"), so it gets only the length, markup and swear checks.
CONCEPT = Policy(max_chars=80, min_words=0, latex=True, **AUTHOR)
# LaTeX the model wrote (symbols, derivation lines, the key): level (a)'s LaTeX policy; SymPy checks the maths.
LATEX = ALGEBRA_LATEX


def items_for_plan(reply):
    """(student items, author items) for the plan: facts, goals, storyline, title, statement."""
    student = [OutputItem("title", reply["title"], TITLE), OutputItem("statement", reply["statement"], STATEMENT)]
    student += [OutputItem(f"learning_goals.{i}", goal, LEARNING_GOAL) for i, goal in enumerate(reply["learning_goals"])]
    author = [OutputItem("storyline", reply["storyline"], STORYLINE)]
    author += [OutputItem(f"facts.{i}.fact", fact["fact"], FACT) for i, fact in enumerate(reply["facts"])]
    return student, author


def items_for_candidate(candidate, answer_type):
    """(student items, author items) for one candidate. The key's text may not appear in the prompt or steps
    (item-level leak sources), nor the right option in a wrong option's feedback."""
    keyed = ()
    if answer_type == "choice":
        block = candidate["choice"]
        keyed = (block["options"][block["answer"]]["text"],) if 0 <= block["answer"] < len(block["options"]) else ()
    student = [
        OutputItem("setup_instructions", candidate["setup_instructions"], SETUP_STEPS, keyed),
        OutputItem("prompt", candidate["prompt"], PROMPT, keyed),
    ]
    author = [
        OutputItem("scenario", candidate["scenario"], SCENARIO),
        OutputItem("meta.topic", candidate["meta"]["topic"], TOPIC),
    ]
    author += [OutputItem(f"meta.concepts.{i}", c, CONCEPT) for i, c in enumerate(candidate["meta"]["concepts"])]

    if answer_type == "choice":
        block = candidate["choice"]
        for i, option in enumerate(block["options"]):
            right = i == block["answer"]
            student.append(OutputItem(f"choice.options.{i}.text", option["text"], OPTION))
            student.append(
                OutputItem(
                    f"choice.options.{i}.feedback",
                    option["feedback"],
                    RIGHT_FEEDBACK if right else WRONG_FEEDBACK,
                    () if right else keyed,
                )
            )
            if option["misconception"]:  # empty for the right option: nothing to write
                author.append(OutputItem(f"choice.options.{i}.misconception", option["misconception"], MISCONCEPTION))
        author.append(OutputItem("choice.why_right", block["why_right"], WHY_RIGHT))
    elif answer_type == "text":
        block = candidate["text"]
        author += [OutputItem(f"text.points.{i}.point", row["point"], RUBRIC_POINT) for i, row in enumerate(block["points"])]
        author += [OutputItem(f"text.references.{i}", ref, REFERENCE_ANSWER) for i, ref in enumerate(block["references"])]
    else:
        block = candidate["algebra"]
        author += [OutputItem(f"algebra.symbols.{i}", s, LATEX) for i, s in enumerate(block["symbols"])]
        author += [OutputItem(f"algebra.derivation.{i}", line, LATEX) for i, line in enumerate(block["derivation"])]
        author.append(OutputItem("algebra.answer", block["answer"], LATEX))
    return student, author


# --- The evaluator's own texts (EVALUATE_CALL §3.2, §4.3): pass A's and pass B's, which the author reads ----------
# New author policies, checked with moderate=False (the runner makes the one moderation request). A text that
# fails is held back from the panel; the grade it came with stands.
SOLVE_FACT = Policy(max_chars=250, min_words=3, **AUTHOR)
SOLVE_WORK = Policy(max_chars=300, min_words=0, latex=True, **AUTHOR)  # a line of working: words or a formula
SOLVE_REASON = Policy(max_chars=400, min_words=3, **AUTHOR)
SOLVE_OTHER_ANSWER = Policy(max_chars=300, min_words=1, **AUTHOR)
SOLVE_WRITTEN = Policy(max_chars=900, min_words=5, **AUTHOR)
SOLVE_EXPRESSION = LATEX
AUDIT_REASON = Policy(max_chars=500, min_words=3, **AUTHOR)
AUDIT_FIX = Policy(max_chars=300, min_words=2, **AUTHOR)
AUDIT_OVERALL = Policy(max_chars=700, min_words=5, **AUTHOR)
AUDIT_PAIR_WHY = Policy(max_chars=300, min_words=3, **AUTHOR)

HELD_BACK = "[held back by the output checks]"


def guard_texts(items):
    """{key: text to show} for a list of OutputItems: the text cleaned when it passes, HELD_BACK when it fails, ""
    when there was nothing to check. Second value: {key: [problem codes]} for the ones held back. No moderation
    request, no sim: the evaluator's texts are for the author, so only the author-text checks apply."""
    from ..guardrails.output import OutputContext, check_outputs

    items = [item for item in items if isinstance(item.text, str) and item.text.strip()]
    shown, held = {}, {}
    for verdict in check_outputs(items, OutputContext(), moderate=False):
        if verdict.ok:
            shown[verdict.key] = verdict.text
        else:
            shown[verdict.key] = HELD_BACK
            held[verdict.key] = list(verdict.problems)
    return shown, held
