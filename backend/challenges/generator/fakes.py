"""A fake model for the evaluator's tests and for `manage.py evaluate_examples --fake`: no network, no key.

FakeLLM stands in for the client's `responses.create`: it reads the request the way the real model would (the
instructions aside, only the payload), and answers in the shape the stage's strict schema asks for. Its default
answers are honest: pass A solves each question from the example's own correct answer, and pass B grades every
check yes. A test breaks one thing at a time through `edits` (change the honest reply) or `script` (replace a
whole answer with a reply, raw text, a failed call or an exception).

Not a test module (its name doesn't start with "test"), and nothing here reaches a network.
"""

import json
from types import SimpleNamespace

from . import criteria


def response(text, status="completed", reason=None):
    """A Responses API result with just the fields llm.py reads."""
    return SimpleNamespace(
        status=status,
        incomplete_details=SimpleNamespace(reason=reason) if reason else None,
        output_text=text,
        output=[SimpleNamespace(type="message", content=[SimpleNamespace(type="output_text")])],
        usage=SimpleNamespace(input_tokens=1200, output_tokens=400),
    )


class Raw:
    """A script item: a reply sent as it is (a string that isn't JSON, a cut-off reply with status "incomplete")."""

    def __init__(self, text="", status="completed", reason=None):
        self.args = (text, status, reason)


class FakeLLM:
    """Callable with the signature of `responses.create(**request)`.

    calls: [(stage, payload)] of every request, in order.
    script: {stage: [item, ...]}; the n-th request of a stage takes the n-th item (then the honest answer):
        an Exception is raised; a Raw is sent as it is; a dict is the reply; a callable(payload, honest) -> reply.
    edits: {stage: callable(payload, honest) -> reply}, applied to every honest answer of the stage."""

    def __init__(self, example=None):
        self.example = example
        self.calls = []
        self.script = {}
        self.edits = {}

    def __call__(self, **request):
        stage = request["text"]["format"]["name"]
        payload = json.loads(request["input"])
        self.calls.append((stage, payload))
        queue = self.script.get(stage) or []
        item = queue.pop(0) if queue else None
        if isinstance(item, BaseException):
            raise item
        if isinstance(item, Raw):
            return response(*item.args)
        if isinstance(item, (dict, list, str)):
            return response(json.dumps(item))
        honest = self.honest(stage, payload)
        if callable(item):
            honest = item(payload, honest)
        elif stage in self.edits:
            honest = self.edits[stage](payload, honest)
        return response(json.dumps(honest))

    def calls_of(self, stage):
        return [payload for name, payload in self.calls if name == stage]

    def honest(self, stage, payload):
        return self.solve(payload) if stage == "evaluate_solve" else self.audit(payload)

    # --- pass A, honest: every question answered from the example's own correct answer -------------------------

    def truth(self, slot):
        """The example's question for a slot (1-based): the answer the model would reach from the card's physics."""
        return self.example["challenge"]["questions"][slot - 1]

    def solve(self, payload):
        fact = self.example["facts"][0]
        entries = []
        for cand in payload["candidates"]:
            q = self.truth(cand["slot"])
            pick = expression = written = None
            if cand["answer_type"] == "choice":
                right = q["choices"][q["answer"]]
                pick = cand["options"].index(right) if right in cand["options"] else 0
            elif cand["answer_type"] == "algebra":
                expression = q["answer"]
            else:
                written = q["answer"][0]
            entries.append(
                {
                    "id": cand["id"],
                    "facts_needed": [{"fact": fact["fact"], "source": "card", "quote": fact["quote"]}],
                    "work": ["Start from the card's physics.", "Apply it to the set-up in the question."],
                    "pick": pick,
                    "expression": expression,
                    "written": written,
                    "answer_confidence": "high",
                    "one_answer": {"reason": "Only one answer follows from the card.", "met": "yes", "other_answers": []},
                    "doable": {"reason": "Every step uses the named controls.", "met": "yes", "blocked_step": ""},
                    "clear": {"reason": "One task, with everything needed.", "met": "yes", "quote": ""},
                }
            )
        return {"candidates": entries}

    # --- pass B, honest: every check yes, a grade the checks allow ---------------------------------------------

    def audit(self, payload):
        views = {c["id"]: c for c in payload["candidates"]}
        questions = [self.audited(item, views[item["id"]]) for item in payload["audit"]]
        parts = [self.part(name, "choice") for name in criteria.CHALLENGE_PARTS]
        return {"questions": questions, "challenge": {"parts": parts, "pairs": []}}

    def part(self, name, answer_type, *, right=False, met=None, grade=9, confidence="high"):
        """A part with every check yes (or `met`: {criterion: (met, quote)}) and a grade."""
        met = met or {}
        rows = criteria.criteria_for(name, answer_type, right=right)
        checks = [{"criterion": c, "met": met.get(c, ("yes", ""))[0], "quote": met.get(c, ("yes", ""))[1]} for c, _ in rows]
        return {
            "part": name,
            "checks": checks,
            "reason": "It follows from the card and the steps.",
            "grade": grade,
            "confidence": confidence,
            "fix": "",
        }

    def audited(self, item, view):
        kind = view["answer_type"]
        q = self.truth(view["slot"])
        agrees = self.key_is_true(item, kind, q)
        comparison = item["comparison"]
        resolution = "agreed" if comparison == "agreed" or (comparison == "in_substance" and agrees) else ("key_right" if agrees else "blind_right")
        options = []
        if kind == "choice":
            for i, _ in enumerate(item["options"]):
                right = i == item["key"]
                options.append(
                    {
                        "option": i,
                        "type": "key" if right else "misconception",
                        "parts": [self.part("option", kind), self.part("feedback", kind, right=right)],
                    }
                )
        return {
            "id": item["id"],
            "resolution": resolution,
            "parts": [self.part(name, kind) for name in criteria.required_parts(kind)],
            "options": options,
            "overall_feedback": "The question works as written. Nothing needs to change first.",
        }

    @staticmethod
    def key_is_true(item, kind, q):
        """Does the question's key match the example's own answer (what an honest auditor finds in the card)?"""
        if kind == "choice":
            return item["options"][item["key"]]["text"] == q["choices"][q["answer"]]
        if kind == "algebra":
            return item["key"] == q["answer"]
        return item["key"]["references"] == q["answer"]
