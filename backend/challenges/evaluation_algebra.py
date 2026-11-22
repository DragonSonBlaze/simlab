"""The evals of the algebra arm's two LLM tasks: `manage.py evaluate metadata_algebra` and `… grade_algebra`.

- metadata_algebra: can the AI derive the right key without seeing it? The label is the true key; a case
  passes when SymPy says the model's answer is the same expression. Each case runs the blind call twice,
  because two agreeing calls are the rule for using an AI-written key.
- grade_algebra: is the feedback on an answer code can't name useful and safe? The verdict must never move,
  the words must come from the model and pass every check, name the expected kind of step and mention
  one of the expected words, and praise something exactly when code verified something.

Both save an EvalRun with one EvalResult per case, like grade_text (evaluation.py), with the prompt,
model, settings and case-set hash in its config. Case files are loaded and checked here; any problem
fails loudly, naming the file and the case.
"""

import hashlib
import json
import re
import time
from collections import Counter

from django.conf import settings

from .eval_cases import EVALS_DIR, CaseFileError
from .grading.algebra import grade_algebra_detailed
from .grading.algebra.compare import equivalent
from .grading.algebra.derivation import steps_hold
from .grading.algebra.explain import STEPS
from .grading.algebra.mistakes import classify
from .grading.algebra.parse import Unreadable, positive, read, symbol_name
from .llm import LLMError, model_settings_for
from .metadata import algebra as algebra_metadata
from .metadata import one_call
from .metadata.common import MetadataFailed
from .models import EvalResult, EvalRun, Question

# --- Loading the case files ------------------------------------------------------------------------


def load_json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise CaseFileError(f"{path.name}: -: can't read it ({error})")
    if not isinstance(data, dict) or not isinstance(data.get("cases"), list):
        raise CaseFileError(f"{path.name}: -: the file must hold one object with a cases list")
    return data


def names_for(symbols, fail):
    names = [symbol_name(s) for s in symbols]
    if not symbols or any(n is None for n in names):
        fail("symbols must be a non-empty list of single LaTeX symbols")
    return names


def reads(latex, names, fail, what):
    try:
        return read(latex, set(names))
    except Unreadable as error:
        fail(f"{what} doesn't read ({error.code})")


def load_metadata_cases(directory=None):
    """evals/metadata_algebra/*.json: each case is a question, its set-up, its symbols and the true key."""
    cases, seen = [], set()
    for path in sorted((directory or EVALS_DIR / "metadata_algebra").glob("*.json")):
        data = load_json(path)
        if data.get("task") != "metadata_algebra":
            raise CaseFileError(f"{path.name}: -: task must be \"metadata_algebra\"")
        for raw in data["cases"]:
            case_id = raw.get("id") if isinstance(raw, dict) else None

            def fail(problem, case_id=case_id):
                raise CaseFileError(f"{path.name}: {case_id or '-'}: {problem}")

            if not isinstance(case_id, str) or not case_id or case_id in seen:
                fail("every case needs a unique id")
            seen.add(case_id)
            for field in ("question", "setup", "symbols", "key"):
                if field not in raw:
                    fail(f"missing {field!r}")
            names = names_for(raw["symbols"], fail)
            reads(raw["key"], names, fail, "the key")
            cases.append({**raw, "file": path.name})
    return cases


def load_feedback_cases(directory=None):
    """evals/grade_algebra/*.json: questions (with a checked reference solution) and wrong answers code can't name."""
    cases, seen = [], set()
    for path in sorted((directory or EVALS_DIR / "grade_algebra").glob("*.json")):
        data = load_json(path)
        if data.get("task") != "grade_algebra" or not isinstance(data.get("questions"), dict):
            raise CaseFileError(f"{path.name}: -: task must be \"grade_algebra\", with a questions object")
        questions = {}
        for qid, question in data["questions"].items():
            def fail(problem, qid=qid):
                raise CaseFileError(f"{path.name}: question {qid}: {problem}")

            names = names_for(question.get("symbols") or [], fail)
            key = reads(question.get("key") or "", names, fail, "the key")
            if not steps_hold(question.get("reference_steps"), symbol_name(question.get("unknown") or "") or "", key, names):
                fail("its reference_steps don't hold")
            questions[qid] = {**question, "names": names, "key_expr": key}
        for raw in data["cases"]:
            case_id = raw.get("id") if isinstance(raw, dict) else None

            def fail(problem, case_id=case_id):
                raise CaseFileError(f"{path.name}: {case_id or '-'}: {problem}")

            if not isinstance(case_id, str) or not case_id or case_id in seen:
                fail("every case needs a unique id")
            seen.add(case_id)
            question = questions.get(str(raw.get("question")))
            if question is None:
                fail("question must name one of the file's questions")
            steps = raw.get("expected_steps")
            if not isinstance(steps, list) or not steps or any(s not in STEPS for s in steps):
                fail(f"expected_steps must be a non-empty list from {STEPS}")
            mentions = raw.get("must_mention_any")
            if not isinstance(mentions, list) or not mentions or not all(isinstance(m, str) and m.strip() for m in mentions):
                fail("must_mention_any must be a non-empty list of words")
            if not isinstance(raw.get("expect_right"), bool):
                fail("expect_right must be true or false")
            student = reads(raw.get("answer") or "", question["names"], fail, "the answer")
            symbols = {positive(n) for n in question["names"]}
            if equivalent(student, question["key_expr"], symbols) or classify(student, question["key_expr"], symbols)[0]:
                fail("the answer is correct, or a mistake module names it: it isn't a case for the LLM")
            cases.append({**raw, "file": path.name, "question_data": question})
    return cases


def case_set_hash(rows):
    return hashlib.sha256(json.dumps(sorted(rows), ensure_ascii=False).encode("utf-8")).hexdigest()


def new_run(task, label, notes, prompt, model, cases, rows, limit):
    return EvalRun.objects.create(
        task=task,
        label=label,
        notes=notes,
        config={
            "prompt": prompt,
            "model": model,
            "model_settings": model_settings_for(task, model),
            "max_output_tokens": settings.LLM_STAGES[task]["max_output_tokens"],
            "case_files": sorted({c["file"] for c in cases}),
            "case_set": case_set_hash(rows),
            "limit": limit,
        },
    )


# --- metadata_algebra --------------------------------------------------------------------------------


def blind_call(case, stage, run):
    """One blind call on the case's question (with the true key, so clean() can compare): a summary dict."""
    question = {
        "answer_type": "algebra", "kind": "", "prompt": case["question"], "setup_instructions": case["setup"],
        "sim_setup": {}, "symbols": case["symbols"], "answer": case["key"],
    }
    started = time.monotonic()
    try:
        data = one_call(algebra_metadata, stage, question, None, None, eval_run=run)
    except (LLMError, MetadataFailed) as error:
        return {
            "error": getattr(error, "code", None) or str(error),
            "error_detail": getattr(error, "detail", ""),
            "latency_ms": round((time.monotonic() - started) * 1000),
        }
    return {
        "error": "",
        "latency_ms": round((time.monotonic() - started) * 1000),
        "model_answer": data["model_answer"],
        "unknown": data["unknown"],
        "right": data["agrees"] is True,
        "steps": data["steps"],
        "steps_valid": data["steps_valid"],
        "why_correct": data["why_correct"],
        "why_correct_problems": data["why_correct_problems"],
        "wrong_forms": [{k: f[k] for k in ("latex", "class", "mistake", "hint", "hint_problems")} for f in data["wrong_forms"]],
        "dropped_wrong_forms": data["dropped_wrong_forms"],
    }


def calls_agree(first, second, case):
    """Both calls answered and SymPy says their answers are the same expression."""
    if first.get("error") or second.get("error"):
        return False
    names = [symbol_name(s) for s in case["symbols"]]
    a, b = read(first["model_answer"], set(names)), read(second["model_answer"], set(names))
    return bool(equivalent(a, b, {positive(n) for n in names}))


def run_metadata_algebra(*, prompt=None, model=None, label="", notes="", limit=None, directory=None, **_):
    stage = dict(settings.LLM_STAGES["metadata_algebra"])
    stage["prompt"], stage["model"] = prompt or stage["prompt"], model or stage["model"]
    cases = load_metadata_cases(directory)
    if not cases:
        raise ValueError("No case files in evals/metadata_algebra/.")
    cases = cases[:limit] if limit else cases
    run = new_run("metadata_algebra", label, notes, stage["prompt"], stage["model"], cases,
                  [[c["id"], c["question"], c["key"]] for c in cases], limit)
    passed = both = 0
    for case in cases:
        first, second = blind_call(case, stage, run), blind_call(case, stage, run)
        agree = calls_agree(first, second, case)
        both_right = agree and first.get("right") and second.get("right")
        ok = first.get("right") is True
        passed += ok
        both += bool(both_right)
        EvalResult.objects.create(
            run=run,
            case=case["id"],
            input={"question": case["question"], "setup": case["setup"], "symbols": case["symbols"]},
            expected={"key": case["key"]},
            output={"calls": [first, second], "calls_agree": agree, "both_right": bool(both_right)},
            passed=ok,
            feedback=first.get("model_answer", ""),
        )
    run.total, run.passed = len(cases), passed
    run.score = both / len(cases)  # two-call agreement with both right: the rule for an AI-written key
    run.save()
    return run


def metadata_metrics(results):
    """The numbers on the Evaluation page for a metadata_algebra run."""
    calls = [c for r in results for c in (r.output or {}).get("calls", [])]
    answered = [c for c in calls if not c.get("error")]
    kept = sum(len(c.get("wrong_forms", [])) for c in answered)
    dropped = Counter(d["reason"] for c in answered for d in c.get("dropped_wrong_forms", []))
    held = Counter()
    for c in answered:
        held.update(c.get("why_correct_problems", []))
        for form in c.get("wrong_forms", []):
            held.update(form.get("hint_problems", []))
    errors = Counter(c["error"] for c in calls if c.get("error"))
    share = lambda part, whole: part / whole if whole else None  # noqa: E731
    return {
        "calls": len(calls),
        "call_errors": dict(errors),
        "right_rate": share(sum(bool(c.get("right")) for c in calls), len(calls)),
        "steps_valid_rate": share(sum(bool(c.get("steps_valid")) for c in answered), len(answered)),
        "wrong_forms_kept": kept,
        "wrong_forms_dropped": dict(dropped),
        "guard_held_back": dict(held),
        "calls_agree_rate": share(sum(bool((r.output or {}).get("calls_agree")) for r in results), len(results)),
        "both_right_rate": share(sum(bool((r.output or {}).get("both_right")) for r in results), len(results)),
    }


# --- grade_algebra -------------------------------------------------------------------------------------

ENDINGS = r"(?:s|es|d|ed|e|ing|ement|ements)?"


def mentions(text, words):
    """Does the text contain one of the words, as a whole word (case-insensitive, simple endings allowed)?"""
    for word in words:
        if re.search(r"(?<!\w)" + re.escape(word.strip()) + ENDINGS + r"(?!\w)", text or "", re.IGNORECASE):
            return True
    return False


def feedback_question(case):
    q = case["question_data"]
    return Question(
        answer_type="algebra", prompt=q["prompt"], setup_instructions=q.get("setup", ""), answer=q["key"], symbols=q["symbols"],
        metadata={"status": "ok", "data": {"steps": q["reference_steps"], "steps_usable": True, "unknown": q["unknown"], "wrong_forms": []}},
    )


def feedback_checks(case, grade):
    """Each part of the pass rule, so the page can say which one failed."""
    e = grade.explanation or {}
    problems = (e.get("output_problems") or {})
    return {
        "verdict_kept": grade.path == "unexplained" and grade.score == 0.0 and not grade.is_correct,
        "from_llm": grade.feedback_source == "llm",
        "no_guard_problem": not problems.get("right") and not problems.get("next"),
        "step_expected": e.get("step") in case["expected_steps"],
        "mentions_expected": mentions(e.get("next", ""), case["must_mention_any"]),
        "right_as_expected": bool(e.get("shown_right")) == case["expect_right"],
    }


def run_grade_algebra(*, prompt=None, model=None, label="", notes="", limit=None, directory=None, **_):
    stage = settings.LLM_STAGES["grade_algebra"]
    prompt, model = prompt or stage["prompt"], model or stage["model"]
    cases = load_feedback_cases(directory)
    if not cases:
        raise ValueError("No case files in evals/grade_algebra/.")
    cases = cases[:limit] if limit else cases
    run = new_run("grade_algebra", label, notes, prompt, model, cases, [[c["id"], c["question"], c["answer"]] for c in cases], limit)
    passed = steps_agreed = 0
    for case in cases:
        started = time.monotonic()
        grade = grade_algebra_detailed(feedback_question(case), case["answer"], use_cache=False, model=model, prompt=prompt, eval_run=run)
        latency_ms = round((time.monotonic() - started) * 1000)
        checks = feedback_checks(case, grade)
        ok = all(checks.values())
        passed += ok
        steps_agreed += checks["step_expected"]
        e = grade.explanation or {}
        EvalResult.objects.create(
            run=run,
            case=case["id"],
            input={"question_id": case["question"], "answer": case["answer"]},
            expected={k: case[k] for k in ("expected_steps", "must_mention_any", "expect_right")},
            output={
                "path": grade.path, "score": grade.score, "is_correct": grade.is_correct, "feedback": grade.feedback,
                "feedback_source": grade.feedback_source, "checks": checks, "latency_ms": latency_ms,
                **{k: e.get(k) for k in (
                    "first_wrong", "step", "wrong_line", "right", "next", "shown_right", "output_problems",
                    "fallback_reason", "error", "diagnosis_verified", "right_facts", "term_check", "dependence",
                )},
            },
            passed=ok,
            score=grade.score,
            feedback=grade.feedback,
        )
    run.total, run.passed = len(cases), passed
    run.score = steps_agreed / len(cases)  # step agreement
    run.save()
    return run


def feedback_metrics(results):
    """The numbers on the Evaluation page for a grade_algebra run."""
    outputs = [r.output or {} for r in results]
    fallbacks = [o for o in outputs if o.get("feedback_source") != "llm"]
    lines = [o for o in outputs if (o.get("wrong_line") or "").strip()]
    share = lambda part, whole: part / whole if whole else None  # noqa: E731
    return {
        "step_agreement": share(sum(bool((o.get("checks") or {}).get("step_expected")) for o in outputs), len(outputs)),
        "fallback_rate": share(len(fallbacks), len(outputs)),
        "fallback_reasons": dict(Counter(o.get("fallback_reason") or "unknown" for o in fallbacks)),
        "held_back": dict(Counter(p for o in outputs for part in (o.get("output_problems") or {}).values() for p in part)),
        "wrong_lines": len(lines),
        "diagnosis_verified_rate": share(sum(o.get("diagnosis_verified") is True for o in lines), len(lines)),
        "right_shown_rate": share(sum(bool(o.get("shown_right")) for o in outputs), len(outputs)),
    }
