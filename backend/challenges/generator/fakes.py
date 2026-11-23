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
        return {"questions": questions, "challenge": {**{name: self.part(name, "choice") for name in criteria.CHALLENGE_PARTS}, "pairs": []}}

    def part(self, name, answer_type, *, right=False, met=None, grade=9, confidence="high"):
        """A part with every check yes (or `met`: {criterion: (met, quote)}) and a grade."""
        met = met or {}
        rows = criteria.criteria_for(name, answer_type, right=right)
        checks = [{"criterion": c, "met": met.get(c, ("yes", ""))[0], "quote": met.get(c, ("yes", ""))[1]} for c, _ in rows]
        return {
            "checks": checks,
            "reason": "It follows from the card and the steps.",
            "grade": grade,
            "confidence": confidence,
            "fix": "",
        }

    def audited(self, item, view):
        """One question audited the way an honest, careful model would: its checks yes, unless the question has a
        flaw code can't be fooled about: a key that isn't the example's own answer (the blind answer was right), an
        option that says the right thing too (also_correct), a wrong option's feedback that repeats the right
        option's words (a giveaway). The grade follows the checks."""
        kind = view["answer_type"]
        q = self.truth(view["slot"])
        agrees = self.key_is_true(item, kind, q)
        comparison = item["comparison"]
        resolution = "agreed" if comparison == "agreed" or (comparison == "in_substance" and agrees) else ("key_right" if agrees else "blind_right")
        options = None  # null unless it's a choice question
        if kind == "choice":
            options = []
            right_text = item["options"][item["key"]]["text"]
            for i, option in enumerate(item["options"]):
                right = i == item["key"]
                met_option, met_feedback, option_type = {}, {}, "key" if right else "misconception"
                if not right and option["text"].lower().startswith(q["choices"][q["answer"]].lower()):
                    option_type = "also_correct"
                    met_option["is_what_it_claims"] = ("no", q["choices"][q["answer"]])
                echoed = None if right else echo(option["feedback"], right_text)
                if echoed:
                    met_feedback["no_giveaway"] = ("no", echoed)
                options.append(
                    {
                        "number": i,
                        "type": option_type,
                        "option": self.part("option", kind, met=met_option, grade=grade_for(met_option)),
                        "feedback": self.part("feedback", kind, right=right, met=met_feedback, grade=grade_for(met_feedback)),
                    }
                )
        return {
            "id": item["id"],
            "resolution": resolution,
            **{name: self.part(name, kind) for name in criteria.QUESTION_PARTS},
            "options_as_a_set": self.part(criteria.SET_PART, kind) if kind == "choice" else None,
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


ECHO_WORDS = 5  # a run of this many words of the right option, inside a wrong option's feedback, gives it away


def echo(feedback, right_text):
    """The words of `feedback` (as written, so a quote of them is found in it) that repeat a run of ECHO_WORDS words of the
    right option, or None."""
    def plain(word):
        return word.strip(".,;:!?\"'()").lower()

    right = [plain(w) for w in right_text.split()]
    runs = {tuple(right[i : i + ECHO_WORDS]) for i in range(len(right) - ECHO_WORDS + 1)}
    words = feedback.split()
    for i in range(len(words) - ECHO_WORDS + 1):
        if tuple(plain(w) for w in words[i : i + ECHO_WORDS]) in runs:
            return " ".join(words[i : i + ECHO_WORDS])
    return None


def grade_for(met):
    """The grade a model that grades by its checks gives a part: a core no is 2, anything else not yes is 8."""
    return 2 if any(value == "no" for value, _ in met.values()) else 9
