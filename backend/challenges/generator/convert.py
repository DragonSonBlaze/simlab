"""The two converters (GENERATE_CALL §4.3 and examples/README).

1. example -> reply shape: an example question (the author API's fields plus `meta` and `why`) becomes a
   candidate exactly as call 1 returns it, with an empty misconception on the right option. The brief
   shows these to the model, and the seeded-defect tests start from them.
2. reply candidate -> the author API's question, which level (a)'s serializer checks (G2) and the editor opens.

No LLM, no database.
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


def without_unset(candidate):
    """The candidate with the controls the model left null removed from sim_setup (a copy)."""
    found = copy.deepcopy(candidate)
    if isinstance(found.get("sim_setup"), dict):
        found["sim_setup"] = {key: value for key, value in found["sim_setup"].items() if value is not None}
    return found


def question_payload(candidate, answer_type):
    """One candidate as a question of the level (a) author API (POST /api/author/challenges/).

    choice: options become choices and choice_feedback; text: points become the rubric, one per line, and the
    references become the answer; algebra: symbols and answer carry over. Misconceptions, facts, scenario,
    why_right and the derivation stay out: they go to the run's report."""
    candidate = without_unset(candidate)
    out = {
        "kind": candidate["kind"],
        "answer_type": answer_type,
        "prompt": candidate["prompt"],
        "setup_instructions": candidate["setup_instructions"],
        "sim_setup": candidate["sim_setup"],
        "measured_with": candidate["measured_with"],
        "answer": None,
        "choices": [],
        "choice_feedback": [],
        "rubric": "",
        "symbols": [],
    }
    if answer_type == "choice":
        block = candidate["choice"]
        out["answer"] = block["answer"]
        out["choices"] = [option["text"] for option in block["options"]]
        out["choice_feedback"] = [option["feedback"] for option in block["options"]]
    elif answer_type == "text":
        block = candidate["text"]
        out["answer"] = list(block["references"])
        out["rubric"] = "\n".join(row["point"] for row in block["points"])
    else:
        block = candidate["algebra"]
        out["answer"] = block["answer"]
        out["symbols"] = list(block["symbols"])
    return out


def challenge_payload(simulation_id, plan, chosen):
    """The author API's challenge payload: `plan` is the reply's title, statement and goals; `chosen` is one
    (candidate, answer_type) per question, in order."""
    return {
        "simulation": simulation_id,
        "title": plan["title"],
        "statement": plan["statement"],
        "learning_goals": list(plan["learning_goals"]),
        "questions": [question_payload(candidate, answer_type) for candidate, answer_type in chosen],
    }
