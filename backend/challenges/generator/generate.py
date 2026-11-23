"""Generate with AI, end to end (level (b) b4): call 1, the gate, the evaluator, and the author's payload.

Nothing is saved: the result goes to the author's editor, and the author saves it the normal way. Never raises.
"""

import logging
import random

from django.conf import settings

from .. import llm
from . import brief, evaluate, gate, report, safety
from . import schema as gschema

STAGE = "generate_challenge"
log = logging.getLogger(__name__)


def failed(error, seed, **extra):
    return {"ok": False, "error": error, "payload": None, "summary": None, "report": None, "seed": seed, **extra}


def generate(simulation, *, topic="", count=3, seed=None):
    seed = random.randrange(1, 2**31) if seed is None else seed
    try:
        return run(simulation, topic, count, seed)
    except Exception as exc:  # the never-crash net, also on while tests run: this is the endpoint's last line
        log.error("generate crashed: %s", safety.describe(exc), exc_info=exc)
        return failed(f"the generation failed: {safety.describe(exc)}", seed)


def run(simulation, topic, count, seed):
    slots = brief.default_slots(count)
    made = brief.build_brief(simulation, slots=slots, topic=topic, seed=seed, avoid=brief.existing_avoid(simulation))
    if made.error:
        return failed(made.error, seed)
    try:
        reply = llm.complete_json(
            STAGE,
            llm.load_prompt(settings.LLM_STAGES[STAGE]["prompt"]),
            made.payload,
            gschema.reply_schema(brief.Card(simulation)),
        )
    except llm.LLMError as error:
        return failed(f"the model call failed: {error}", seed)
    gated = gate.check_reply(simulation, reply, slots, existing=brief.existing_prompts(simulation))
    found = evaluate.evaluate(simulation, reply, slots, gated, seed=seed)
    made_report = report.make_report(found)
    payload = evaluate.author_payload(found)
    counts = made_report["counts"]
    challenge = made_report["challenge"]
    summary = {
        "passed": counts["slots_passed"],
        "of": len(slots),
        "strong": counts["slots_strong"],
        "review": counts["slots_review"],
        "empty": counts["slots_empty"],
        "challenge": challenge.get("display"),
        "slots": [
            {"outcome": s["status"], "display": s["display"], "overall": s["overall"], "set_by": s["set_by"]}
            for s in made_report["slots"]
        ],
    }
    error = ""
    if payload is None:
        error = found.error or "; ".join(challenge.get("reasons") or []) or "nothing usable came out of the checks; try again"
    return {"ok": payload is not None, "error": error, "payload": payload, "summary": summary, "report": made_report, "seed": seed}
