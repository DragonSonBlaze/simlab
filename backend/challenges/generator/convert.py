"""The two converters (GENERATE_CALL §4.3 and examples/README).

1. example -> reply shape: an example question (the author API's fields plus `meta` and `why`) becomes a
   candidate exactly as call 1 returns it, with an empty misconception on the right option. The brief
   shows these to the model, and the seeded-defect tests start from them.
2. reply candidate -> the author API's question, which level (a)'s serializer checks (G2) and the editor opens.

No LLM, no database. The reply -> question converters are total (they accept anything); the example ->
reply ones read the bundled bank only, so a broken example raises: that is a developer error.
"""

import copy

ANSWER_BLOCKS = ("choice", "text", "algebra")


def example_candidate(example, index, card=None):
    """Question `index` of an example activity, in the shape of one candidate of call 1's reply.

    With a Card, sim_setup lists every control (null where the example doesn't set it), which is the shape
    the strict schema gives; without one, only the values the example sets."""
    q = copy.deepcopy(example["challenge"]["questions"][index])
    why, meta = q["why"], q["meta"]
    setup = q["sim_setup"]
    if card is not None:
        setup = {name: setup.get(name) for name in card.control}
    return {
        "goal": why["goal"],
        "facts_used": why["facts_used"],
        "scenario": why["scenario"],
        "controls_used": meta["controls_used"],
        "observes": meta["observes"],
        "sim_setup": setup,
        "setup_instructions": q["setup_instructions"],
        "measured_with": q["measured_with"],
        "kind": q["kind"],
        "prompt": q["prompt"],
        **answer_blocks(q),
        "meta": {"topic": meta["topic"], "concepts": meta["concepts"]},
    }


def answer_blocks(q):
    """The three answer blocks of a candidate: the one for the question's type, the other two null."""
    why, kind = q["why"], q["answer_type"]
    blocks = dict.fromkeys(ANSWER_BLOCKS)
    if kind == "choice":
        wrong = iter(q["meta"].get("misconceptions", []))
        options = [
            {
                "misconception": "" if i == q["answer"] else next(wrong),
                "text": text,
                "feedback": q["choice_feedback"][i],
            }
            for i, text in enumerate(q["choices"])
        ]
        blocks["choice"] = {"options": options, "why_right": why["why_right"], "answer": q["answer"]}
    elif kind == "text":
        points = [line for line in q["rubric"].split("\n") if line.strip()]
        facts = why["point_facts"]
        if len(points) != len(facts):
            raise ValueError("an example's rubric lines and why.point_facts must line up")
        blocks["text"] = {
            "points": [{"fact": fact, "point": point} for fact, point in zip(facts, points)],
            "references": q["answer"],
        }
    else:
        blocks["algebra"] = {"symbols": q["symbols"], "derivation": why["derivation"], "answer": q["answer"]}
    return blocks


def example_as_reply(example, card=None, with_patterns=False, candidates_per_slot=1):
    """A whole example activity in the shape of call 1's reply: facts, goals, title, statement, one entry
    per question. `with_patterns` adds each slot's pattern (the brief shows it; the schema has no such field)."""
    challenge = example["challenge"]
    slots = []
    for index, q in enumerate(challenge["questions"]):
        slot = {"slot": index + 1}
        if with_patterns:
            slot["pattern"] = q["meta"]["pattern"]
        slot["candidates"] = [example_candidate(example, index, card) for _ in range(candidates_per_slot)]
        slots.append(slot)
    return {
        "facts": copy.deepcopy(example["facts"]),
        "learning_goals": list(challenge["learning_goals"]),
        "storyline": example.get("storyline", ""),
        "title": challenge["title"],
        "statement": challenge["statement"],
        "slots": slots,
    }


def _d(value):
    return value if isinstance(value, dict) else {}


def _l(value):
    return value if isinstance(value, list) else []


def _s(value):
    return value if isinstance(value, str) else ""


def without_unset(candidate):
    """The candidate with the controls the model left null removed from sim_setup (a copy). Not an object: {}."""
    if not isinstance(candidate, dict):
        return {}
    found = copy.deepcopy(candidate)
    if isinstance(found.get("sim_setup"), dict):
        found["sim_setup"] = {key: value for key, value in found["sim_setup"].items() if value is not None}
    return found


def question_payload(candidate, answer_type):
    """One candidate as a question of the level (a) author API (POST /api/author/challenges/).

    choice: options become choices and choice_feedback; text: points become the rubric, one per line, and the
    references become the answer; algebra: symbols and answer carry over. Misconceptions, facts, scenario,
    why_right and the derivation stay out: they go to the run's report.

    Total: whatever the candidate holds, the result has these eleven keys with a field of the right kind
    (empty where the candidate has nothing usable). A rejected candidate may still be kept, marked "needs
    attention" (D5), so a malformed one has to turn into a question too."""
    candidate = without_unset(candidate)
    out = {
        "kind": _s(candidate.get("kind")),
        "answer_type": answer_type,
        "prompt": _s(candidate.get("prompt")),
        "setup_instructions": _s(candidate.get("setup_instructions")),
        "sim_setup": _d(candidate.get("sim_setup")),
        "measured_with": _s(candidate.get("measured_with")),
        "answer": None,
        "choices": [],
        "choice_feedback": [],
        "rubric": "",
        "symbols": [],
    }
    if answer_type == "choice":
        block = _d(candidate.get("choice"))
        answer = block.get("answer")
        out["answer"] = answer if isinstance(answer, int) and not isinstance(answer, bool) else None
        options = _l(block.get("options"))
        out["choices"] = [_s(_d(option).get("text")) for option in options]
        out["choice_feedback"] = [_s(_d(option).get("feedback")) for option in options]
    elif answer_type == "text":
        block = _d(candidate.get("text"))
        out["answer"] = [ref for ref in _l(block.get("references")) if isinstance(ref, str)]
        # a point is one line: whitespace inside it (a newline too) becomes a single space
        out["rubric"] = "\n".join(" ".join(_s(_d(row).get("point")).split()) for row in _l(block.get("points")))
    elif answer_type == "algebra":
        block = _d(candidate.get("algebra"))
        out["answer"] = _s(block.get("answer"))
        out["symbols"] = [symbol for symbol in _l(block.get("symbols")) if isinstance(symbol, str)]
    return out


def challenge_payload(simulation_id, plan, chosen):
    """The author API's challenge payload: `plan` is the reply's title, statement and goals; `chosen` is one
    (candidate, answer_type) per question, in order. Total, like question_payload."""
    plan = _d(plan)
    pairs = []
    for item in chosen if isinstance(chosen, (list, tuple)) else []:
        pairs.append(tuple(item) if isinstance(item, (list, tuple)) and len(item) == 2 else ({}, ""))
    return {
        "simulation": simulation_id,
        "title": _s(plan.get("title")),
        "statement": _s(plan.get("statement")),
        "learning_goals": [_s(goal) for goal in _l(plan.get("learning_goals"))],
        "questions": [question_payload(candidate, answer_type) for candidate, answer_type in pairs],
    }
