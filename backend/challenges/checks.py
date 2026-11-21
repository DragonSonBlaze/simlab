"""Non-blocking warnings for a challenge. Pure logic, no DB writes; level (b) reuses it.

Input is validated challenge data (ChallengeWriteSerializer.validated_data) and its Simulation.
Each warning is {"question": 0-based index or None, "field": "...", "message": "..."}.
Sim cards are loose (min/max may be missing, `control` is free text), so every lookup uses .get().
"""

import re
from decimal import Decimal

NUMBER_TOKEN = re.compile(r"\d+(?:\.\d+)?")


def warning(question, field, message):
    return {"question": question, "field": field, "message": message}


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def fmt(number):
    """1.50 -> "1.5", 2.0 -> "2", 1e-05 -> "0.00001": the way a number is written in prose."""
    text = format(Decimal(str(abs(number))), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return ("-" if number < 0 else "") + text


def number_tokens(text):
    """Every whole number written in the text, normalised like fmt(), so "0.50" matches 0.5."""
    return {fmt(Decimal(token)) for token in NUMBER_TOKEN.findall(text)}


def with_unit(number, unit):
    return f"{fmt(number)} {unit}" if unit else fmt(number)


# --- Set-up values against the sim card ---


def check_setup(index, question, card, sim_title):
    found = []
    for key, value in question["sim_setup"].items():
        field = f"sim_setup.{key}"
        param = card.get(key)
        if param is None:
            found.append(warning(index, field, f"{key} isn't a control on {sim_title}."))
            param = {}
        label, unit = param.get("label") or key, param.get("unit") or ""
        if is_number(value):
            found += check_range(index, field, value, param, label, unit)
            if "no numbers" in (param.get("control") or "").lower():
                found.append(warning(index, field, f"{label} has no numbers, so it can't be given a numeric value."))
        if not prose_mentions(question["setup_instructions"], key, label, value):
            shown = with_unit(value, unit) if is_number(value) else value
            found.append(warning(index, "setup_instructions", f"The set-up steps don't mention {label} = {shown}."))
    return found


def check_range(index, field, value, param, label, unit):
    low, high = param.get("min"), param.get("max")
    if is_number(high) and value > high:
        return [warning(index, field, f"{label} {with_unit(value, unit)} is above the max of {with_unit(high, unit)}.")]
    if is_number(low) and value < low:
        return [warning(index, field, f"{label} {with_unit(value, unit)} is below the min of {with_unit(low, unit)}.")]
    return []


def prose_mentions(steps, key, label, value):
    # PhET students can only follow the written steps, so each set-up row must appear in them.
    steps_lower = steps.lower()
    names = {label.lower(), key.lower(), key.replace("_", " ").lower()}
    if not any(name in steps_lower for name in names):
        return False
    if is_number(value):
        return fmt(value) in number_tokens(steps)
    return value.lower() in steps_lower


# --- Answer keys ---


def check_measured_with(index, question, tool_names):
    name = question.get("measured_with")
    if name and name not in tool_names:
        return [warning(index, "measured_with", f"{name} isn't a tool or readout on this sim.")]
    return []


def check_tolerance(index, question):
    value, tolerance, unit = question["answer"], question["tolerance"], question["unit"]
    if not value:
        return []  # a percentage of 0 means nothing
    share = tolerance / abs(value)
    tol_text, value_text = f"±{with_unit(tolerance, unit)}", with_unit(value, unit)
    if share > 0.2:
        message = f"{tol_text} is {round(share * 100)}% of {value_text}, so almost any answer passes."
        return [warning(index, "tolerance", message)]
    if share < 0.01:
        message = f"{tol_text} is under 1% of {value_text}, tighter than a hand-taken measurement."
        return [warning(index, "tolerance", message)]
    return []


def check_wrong_answers(index, question):
    """The author's common wrong answers: missing, or placed where their hint can never show."""
    rows, key, tol = question["wrong_answers"], question["answer"], question["tolerance"]
    if not rows:
        message = (
            f"Question {index + 1} has no common wrong answers. Add the values students typically get "
            "(for example using g = 10 instead of 9.8, or skipping a unit conversion) with a hint for each."
        )
        return [warning(index, "wrong_answers", message)]
    found = []
    values = [row["value"] for row in rows]
    for value in values:
        # Grading checks "correct" first, so this hint would never be reached.
        if within(value, key, tol):
            message = (
                f"Common wrong answer {fmt(value)} is within the tolerance of the correct answer, "
                "so students who give it are marked correct and never see its hint."
            )
            found.append(warning(index, "wrong_answers", message))
    for i, first in enumerate(values):
        for second in values[i + 1 :]:
            # Each hint catches answers within ±tol of its value, so two ranges overlap once the
            # values are less than 2·tol apart. Grading takes the first matching row there.
            if within(first, second, 2 * tol):
                message = (
                    f"Common wrong answers {fmt(first)} and {fmt(second)} are too close to tell apart: "
                    "an answer between them only gets the first hint."
                )
                found.append(warning(index, "wrong_answers", message))
    return found


def within(a, b, tol):
    # The same edge allowance as grading/numeric.py, so a check and a grade never disagree.
    return abs(a - b) <= tol + 1e-9 * max(1, abs(b))


def check_rubric(index, question):
    if len(question["rubric"].splitlines()) < 2:
        return [warning(index, "rubric", "Only one rubric criterion: partial credit isn't possible.")]
    return []


def check_choice_feedback(index, question):
    found = []
    for i, feedback in enumerate(question["choice_feedback"]):
        if i != question["answer"] and not feedback.strip():
            found.append(warning(index, "choice_feedback", f"Option {i + 1} has no feedback for students who pick it."))
    return found


# --- Hidden answers in text students see ---


def student_texts(data):
    """(question index or None, field, where it is in words, text) for every text a student sees."""
    yield None, "statement", "the statement", data["statement"]
    for i, goal in enumerate(data["learning_goals"]):
        yield None, "learning_goals", f"learning goal {i + 1}", goal
    for index, q in enumerate(data["questions"]):
        name = f"Question {index + 1}'s"
        yield index, "prompt", f"{name} prompt", q["prompt"]
        yield index, "setup_instructions", f"{name} set-up steps", q["setup_instructions"]
        for i, choice in enumerate(q["choices"]):
            yield index, "choices", f"{name} option {i + 1}", choice
        for i, row in enumerate(q["wrong_answers"]):
            yield index, "wrong_answers", f"{name} hint for common wrong answer {i + 1}", row["feedback"]
        for key, value in q["sim_setup"].items():
            yield index, f"sim_setup.{key}", f"{name} set-up value {key}", fmt(value) if is_number(value) else value


def check_leaked_answers(data):
    """A numeric answer written in student-facing text gives the answer away."""
    answers = [(i, fmt(q["answer"])) for i, q in enumerate(data["questions"]) if q["answer_type"] == "numeric"]
    found = []
    for index, field, where, text in student_texts(data):
        tokens = number_tokens(text)
        for owner, answer in answers:
            if answer.lstrip("-") in tokens:
                message = f"Question {owner + 1}'s answer {answer} appears in {where}."
                found.append(warning(index, field, message))
    return found


def check_challenge(data, simulation):
    """Return the list of warnings for validated challenge data on `simulation`."""
    card = {p.get("name"): p for p in (simulation.parameters or []) if isinstance(p, dict)}
    tool_names = {t.get("name") for t in (simulation.tools or []) + (simulation.readouts or []) if isinstance(t, dict)}
    sim_title = simulation.title or "this sim"

    found = []
    for index, q in enumerate(data["questions"]):
        found += check_setup(index, q, card, sim_title)
        found += check_measured_with(index, q, tool_names)
        if q["answer_type"] == "numeric":
            found += check_tolerance(index, q)
            found += check_wrong_answers(index, q)
        if q["answer_type"] == "text":
            found += check_rubric(index, q)
        if q["answer_type"] == "choice":
            found += check_choice_feedback(index, q)
    found += check_leaked_answers(data)
    return found
