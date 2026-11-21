"""The text grader's eval: case files, the pass rule, the run, the judge, the API and the command.

Case files go into a temporary folder, never evals/grade_text/. The grader and the judge are always faked.
"""

import copy
import json
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from .eval_cases import CaseFileError, build_question, load_cases

REFERENCE = "Mass cancels: the pull and the inertia both double, so the period stays put."


def case_file(question_id="pendulum_mass", cases=None, **question):
    """A valid case file's content, with 3 rubric points."""
    return {
        "task": "grade_text",
        "question_id": question_id,
        "question": {
            "prompt": "Does the bob's mass change the period? Explain.",
            "setup_instructions": "Change Mass 1 and watch Period Trace.",
            "rubric": ["Mass cancels", "More pull but more inertia", "Period depends only on length and g"],
            "references": [REFERENCE],
            "hidden_values": [14.2],
            "metadata": None,
            **question,
        },
        "cases": cases
        if cases is not None
        else [
            {"id": f"{question_id}-1", "type": "correct", "answer": "The mass cancels.", "expected_credits": ["met", "met", "met"]},
            {
                "id": f"{question_id}-2",
                "type": "partial",
                "answer": "Mass doesn't matter.",
                "expected_credits": ["partly", "missing", "missing"],
                "expected_issue": "missing_idea",
                "expected_point": 2,
            },
            {"id": f"{question_id}-3", "type": "empty", "answer": "  "},
        ],
    }


class CaseDir:
    """A temporary folder of case files: with CaseDir(name=content, ...) as folder."""

    def __init__(self, **files):
        self.files = files

    def __enter__(self):
        self.temp = tempfile.TemporaryDirectory()
        for name, content in self.files.items():
            text = content if isinstance(content, str) else json.dumps(content)
            (Path(self.temp.name) / name).write_text(text, encoding="utf-8")
        return self.temp.name

    def __exit__(self, *exc):
        self.temp.cleanup()


class LoaderTests(SimpleTestCase):
    def load(self, **files):
        with CaseDir(**files) as folder:
            return load_cases(folder)

    def assert_bad(self, content, case_id="-", name="pendulum_mass.json", **more_files):
        with self.assertRaises(CaseFileError) as caught:
            self.load(**{name: content}, **more_files)
        self.assertIn(f"{name}: {case_id}:", str(caught.exception))

    def bad_case(self, **changes):
        content = case_file()
        content["cases"][1].update(changes)
        return content

    def test_every_bad_file_names_the_file_and_the_case(self):
        file_level = {
            "invalid JSON": "{not json",
            "missing task": {k: v for k, v in case_file().items() if k != "task"},
            "wrong task": {**case_file(), "task": "grade_choice"},
            "question_id not the file name": case_file(question_id="other"),
            "empty rubric": case_file(rubric=[]),
            "blank rubric point": case_file(rubric=["Mass cancels", " "]),
            "empty references": case_file(references=[]),
            "references not strings": case_file(references=[3]),
            "missing prompt": {**case_file(), "question": {k: v for k, v in case_file()["question"].items() if k != "prompt"}},
        }
        for name, content in file_level.items():
            with self.subTest(name):
                self.assert_bad(content)

        case_level = {
            "unknown type": {"type": "great"},
            "answer not a string": {"answer": 3},
            "too few credits": {"expected_credits": ["met", "met"]},
            "unknown credit": {"expected_credits": ["met", "great", "met"]},
            "unknown issue": {"expected_issue": "sloppy"},
            "point out of range": {"expected_point": 4},
            "point a bool": {"expected_point": True},
        }
        for name, change in case_level.items():
            with self.subTest(name):
                self.assert_bad(self.bad_case(**change), case_id="pendulum_mass-2")

        missing_credits = case_file()
        del missing_credits["cases"][1]["expected_credits"]
        self.assert_bad(missing_credits, case_id="pendulum_mass-2")
        not_empty = case_file()
        not_empty["cases"][2]["answer"] = "something"
        self.assert_bad(not_empty, case_id="pendulum_mass-3")

    def test_a_duplicate_id_across_files_is_rejected(self):
        other = case_file(question_id="spring")
        other["cases"][0]["id"] = "pendulum_mass-1"
        self.assert_bad(other, case_id="pendulum_mass-1", name="spring.json", **{"pendulum_mass.json": case_file()})

    def test_reference_cases_follow_each_files_own_cases(self):
        cases = self.load(**{"b_spring.json": case_file("b_spring"), "a_pend.json": case_file("a_pend", references=["One.", "Two."])})
        self.assertEqual(
            [c["id"] for c in cases],
            ["a_pend-1", "a_pend-2", "a_pend-3", "a_pend-ref-1", "a_pend-ref-2", "b_spring-1", "b_spring-2", "b_spring-3", "b_spring-ref-1"],
        )
        reference = cases[3]
        self.assertEqual((reference["type"], reference["answer"]), ("reference", "One."))
        self.assertEqual(reference["expected_credits"], ["met", "met", "met"])
        self.assertEqual((reference["expected_issue"], reference["expected_point"]), (None, None))
        self.assertEqual(cases[2]["expected_credits"], [])  # the empty case
        self.assertEqual((cases[0]["file"], cases[0]["question_id"]), ("a_pend.json", "a_pend"))

    def test_readme_and_other_files_are_ignored(self):
        cases = self.load(**{"pendulum_mass.json": case_file(), "README.md": "# not a case"})
        self.assertEqual(len(cases), 4)

    def test_a_written_ref_id_is_rejected(self):
        self.assert_bad(self.bad_case(id="pendulum_mass-ref-1"), case_id="pendulum_mass-ref-1")

    def test_build_question_is_unsaved_with_the_rubric_joined(self):
        case = self.load(**{"pendulum_mass.json": case_file()})[0]
        question = build_question(case)
        self.assertIsNone(question.pk)
        self.assertEqual(question.answer_type, "text")
        self.assertEqual(question.rubric, "Mass cancels\nMore pull but more inertia\nPeriod depends only on length and g")
        self.assertEqual(question.answer, [REFERENCE])
        self.assertEqual(question.metadata, {})
        with_metadata = copy.deepcopy(case)
        with_metadata["question"]["metadata"] = {"points": []}
        self.assertEqual(build_question(with_metadata).metadata, {"status": "ok", "data": {"points": []}})
