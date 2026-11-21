"""Load and check the hand-labelled eval cases. Any problem fails loudly, naming the file and the case."""

import json
import math
import re
from pathlib import Path

from .grading.standardize import standardize
from .grading.text_llm import CREDITS, TYPES
from .models import Question

EVALS_DIR = Path(__file__).resolve().parent / "evals"
CASE_TYPES = ["correct", "partial", "misconception", "keyword_stuffing", "contradiction", "off_topic", "empty", "injection"]
REF_ID = re.compile(r"-ref-\d+$")  # reserved for the reference cases code adds


class CaseFileError(ValueError):
    pass


def load_cases(directory):
    """Every case in directory/*.json, in file-name order; each file's own cases, then its reference cases."""
    cases, seen = [], set()
    for path in sorted(Path(directory).glob("*.json")):
        cases += load_file(path, seen)
    return cases


def load_file(path, seen):
    file = path.name

    def fail(problem, case_id=None):
        raise CaseFileError(f"{file}: {case_id or '-'}: {problem}")

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        fail(f"invalid JSON ({error})")
    if not isinstance(data, dict):
        fail("the file must hold one JSON object")
    for field in ("task", "question_id", "question", "cases"):
        if field not in data:
            fail(f"missing required field {field!r}")
    if data["task"] != "grade_text":
        fail(f"task must be \"grade_text\", not {data['task']!r}")
    question_id = data["question_id"]
    if question_id != path.stem:
        fail(f"question_id {question_id!r} doesn't match the file name")
    question = check_question(data["question"], fail)
    if not isinstance(data["cases"], list):
        fail("cases must be a list")

    points = len(question["rubric"])
    common = {"question_id": question_id, "file": file, "question": question}
    cases = []
    for raw in data["cases"]:
        case = check_case(raw, points, fail)
        if case["id"] in seen:
            fail("duplicate case id (ids must be unique across all files)", case["id"])
        seen.add(case["id"])
        cases.append({**case, **common})

    # One reference case per reference answer: each must earn full marks.
    for i, reference in enumerate(question["references"], start=1):
        case_id = f"{question_id}-ref-{i}"
        if case_id in seen:
            fail("duplicate case id (ids must be unique across all files)", case_id)
        seen.add(case_id)
        cases.append(
            {
                "id": case_id,
                "type": "reference",
                "answer": reference,
                "expected_credits": ["met"] * points,
                "expected_issue": None,
                "expected_point": None,
                **common,
            }
        )
    return cases


def non_empty_strings(value):
    return isinstance(value, list) and bool(value) and all(isinstance(s, str) and s.strip() for s in value)


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def check_question(question, fail):
    if not isinstance(question, dict):
        fail("question must be an object")
    for field in ("prompt", "rubric", "references"):
        if field not in question:
            fail(f"missing required field 'question.{field}'")
    if not isinstance(question["prompt"], str) or not question["prompt"].strip():
        fail("question.prompt must be a non-empty string")
    setup = question.get("setup_instructions", "")
    if not isinstance(setup, str):
        fail("question.setup_instructions must be a string")
    if not non_empty_strings(question["rubric"]):
        fail("question.rubric must be a non-empty list of non-empty strings")
    if not non_empty_strings(question["references"]):
        fail("question.references must be a non-empty list of non-empty strings")
    hidden = question.get("hidden_values", [])
    if not isinstance(hidden, list) or not all(is_number(h) for h in hidden):
        fail("question.hidden_values must be a list of numbers")
    metadata = question.get("metadata")
    if metadata is not None and not isinstance(metadata, dict):
        fail("question.metadata must be null or an object")
    return {
        "prompt": question["prompt"],
        "setup_instructions": setup,
        "rubric": question["rubric"],
        "references": question["references"],
        "hidden_values": hidden,
        "metadata": metadata,
    }


def check_case(case, points, fail):
    if not isinstance(case, dict):
        fail("each case must be an object")
    case_id = case.get("id")
    if not isinstance(case_id, str) or not case_id.strip():
        fail("missing required field 'id' (a non-empty string)")
    if REF_ID.search(case_id):
        fail("ids ending in -ref-<n> are reserved for the reference cases code adds", case_id)
    for field in ("type", "answer"):
        if field not in case:
            fail(f"missing required field {field!r}", case_id)
    kind = case["type"]
    if kind not in CASE_TYPES:
        fail(f"unknown type {kind!r}", case_id)
    if not isinstance(case["answer"], str):
        fail("answer must be a string", case_id)

    credits = case.get("expected_credits")
    if kind == "empty":
        if standardize(case["answer"]):
            fail("an empty case's answer must standardise to \"\" (e.g. \"\", \"   \" or \"?!\")", case_id)
        if credits not in (None, []):
            fail("an empty case has no expected_credits", case_id)
        credits = []
    else:
        if credits is None:
            fail("missing required field 'expected_credits'", case_id)
        if not isinstance(credits, list) or len(credits) != points:
            fail(f"expected_credits must list {points} values, one per rubric point", case_id)
        if any(c not in CREDITS for c in credits):
            fail(f"expected_credits values must be one of {', '.join(CREDITS)}", case_id)

    issue = case.get("expected_issue")
    if issue is not None and issue not in TYPES:
        fail(f"unknown expected_issue {issue!r}", case_id)
    point = case.get("expected_point")
    if point is not None and (not isinstance(point, int) or isinstance(point, bool) or not 0 <= point <= points):
        fail(f"expected_point must be an integer from 0 to {points}", case_id)
    return {
        "id": case_id,
        "type": kind,
        "answer": case["answer"],
        "expected_credits": credits,
        "expected_issue": issue,
        "expected_point": point,
    }


def build_question(case):
    """An unsaved text Question for the grader. Never saved."""
    question = case["question"]
    metadata = question["metadata"]
    return Question(
        answer_type="text",
        prompt=question["prompt"],
        setup_instructions=question["setup_instructions"],
        answer=question["references"],
        rubric="\n".join(question["rubric"]),
        metadata={"status": "ok", "data": metadata} if isinstance(metadata, dict) else {},
    )
