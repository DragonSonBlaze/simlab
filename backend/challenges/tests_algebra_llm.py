"""The algebra arm's LLM work, with every call faked: metadata on Save (metadata/algebra.py) and the
feedback call when code can't name the mistake (grading/algebra/explain.py). No test reaches OpenAI.

The rule these tests hold: SymPy makes every verdict and every score; the LLM only changes the words.
"""

import json
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings

from .grading import messages as grading_messages
from .grading.algebra import grade_algebra_detailed
from .grading.algebra.derivation import solves_to, steps_hold
from .grading.algebra.parse import read
from .llm import LLMError
from .metadata import algebra, messages
from .models import Question
from .tests_metadata import MetadataSaveBase, answer

G_KEY = r"\frac{4\pi^2 L}{T^2}"
G_STEPS = [r"T = 2\pi\sqrt{\frac{L}{g}}", r"T^2 = \frac{4\pi^2 L}{g}", r"g = \frac{4\pi^2 L}{T^2}"]
PHOTO = {"answer": r"\frac{hf-\phi}{e}", "symbols": ["h", "f", r"\phi", "e"]}
PHOTO_STEPS = [r"K_{max} = hf - \phi", r"eV = K_{max}", r"V = \frac{hf-\phi}{e}"]


def algebra_result(model_answer=G_KEY, steps=None, forms=None, why=None, unknown="g"):
    """What the model returns for the pendulum question."""
    return {
        "steps": G_STEPS if steps is None else steps,
        "model_answer": model_answer,
        "unknown": unknown,
        "why_correct": why or "A longer pendulum swings more slowly, and stronger gravity makes it swing faster.",
        "wrong_forms": forms if forms is not None else [
            {"latex": r"\frac{2\pi L}{T^2}", "idea": "squared only T", "hint": "Check what happens to every factor when you square both sides."},
            {"latex": r"2\pi\sqrt{\frac{L}{T}}", "idea": "kept the root", "hint": "Check whether you removed the square root before solving."},
        ],
        "concepts": ["pendulum period", "rearranging"],
    }


def algebra_payload(key=G_KEY, symbols=("L", "T")):
    from .tests_author import example_payload

    payload = example_payload()
    payload["questions"] = [{
        "order": 0, "kind": "explain", "answer_type": "algebra",
        "prompt": "Write g in terms of L and T.", "setup_instructions": "No new set-up.", "sim_setup": {},
        "answer": key, "symbols": list(symbols),
    }]
    return payload


def messages_of(response):
    return [w["message"] for w in response.data["warnings"]]


@override_settings(LLM_METADATA_ON_SAVE=True, LLM_CALLS_IN_TESTS=True)
class AlgebraMetadataTests(MetadataSaveBase):
    generators = {"algebra": algebra}

    def test_the_call_is_blind(self):
        response = self.save(answer(algebra_result()), payload=algebra_payload())
        self.assertEqual(response.status_code, 201, response.data)
        sent = json.loads(self.create_call.call_args.kwargs["input"])
        self.assertEqual(sent, {
            "question": "Write g in terms of L and T.", "setup": "No new set-up.",
            "symbols": [{"latex": "L", "shown": "L"}, {"latex": "T", "shown": "T"}],  # the stage's prompt is v2
        })
        self.assertNotIn("4\\pi", json.dumps(sent))

    def test_an_agreeing_answer_is_stored_and_used(self):
        response = self.save(answer(algebra_result()), payload=algebra_payload())
        meta = self.stored(response.data["id"])
        data = meta["data"]
        self.assertEqual((meta["status"], meta["schema"], data["agrees"], data["steps_valid"]), ("ok", "algebra_v1", True, True))
        self.assertTrue(data["steps_usable"])
        self.assertTrue(data["why_correct_usable"])
        self.assertEqual([f["hint_usable"] for f in data["wrong_forms"]], [True, True])
        self.assertEqual(messages_of(response), [])

    def test_a_disagreeing_answer_warns_and_nothing_reaches_students(self):
        result = algebra_result(model_answer=r"\frac{2\pi^2 L}{T^2}", steps=[r"g = \frac{2\pi^2 L}{T^2}"])
        response = self.save(answer(result), payload=algebra_payload())
        data = self.stored(response.data["id"])["data"]
        self.assertFalse(data["agrees"])
        self.assertIn(messages.ALGEBRA_KEY_DISAGREES, messages_of(response))
        self.assertFalse(data["steps_usable"] or data["why_correct_usable"] or any(f["hint_usable"] for f in data["wrong_forms"]))
        question = Question.objects.get(challenge_id=response.data["id"])
        self.assertEqual(question.answer, G_KEY)  # the key never changes

    def test_an_unreadable_answer_fails_the_metadata_with_a_warning(self):
        response = self.save(answer(algebra_result(model_answer=r"\frac{4\pi^2 L}{")), payload=algebra_payload())
        meta = self.stored(response.data["id"])
        self.assertEqual((meta["status"], meta["error"]), ("failed", "model_answer_unreadable"))
        self.assertEqual(messages_of(response), [messages.ALGEBRA_AI_ANSWER_UNREADABLE])

    def test_wrong_forms_are_checked_by_sympy_and_classed_by_code(self):
        forms = [
            {"latex": r"\frac{2\pi L}{T^2}", "idea": "a", "hint": "Check what happens to every factor when you square both sides."},
            {"latex": r"2\pi\sqrt{\frac{L}{T}}", "idea": "b", "hint": "Check whether you removed the square root before solving."},
            {"latex": r"\frac{L}{", "idea": "c", "hint": "Check the fraction."},
            {"latex": r"\frac{4\pi^2 L}{g}", "idea": "d", "hint": "Check which symbols you used."},
        ]
        data = self.stored(self.save(answer(algebra_result(forms=forms)), payload=algebra_payload()).data["id"])["data"]
        self.assertEqual([(f["latex"], f["mistake"], f["class"]) for f in data["wrong_forms"]], [
            (r"\frac{2\pi L}{T^2}", "constant_factor", "slip"),
            (r"2\pi\sqrt{\frac{L}{T}}", "", "conceptual"),
        ])
        self.assertEqual([d["reason"] for d in data["dropped_wrong_forms"]], ["unreadable", "unknown_symbols"])

    def test_equivalent_and_duplicate_forms_are_dropped(self):
        forms = [
            {"latex": r"4\pi^2 L T^{-2}", "idea": "a", "hint": "Check the powers of each symbol in your answer."},
            {"latex": r"2\pi\sqrt{\frac{L}{T}}", "idea": "b", "hint": "Check whether you removed the square root before solving."},
            {"latex": r"2\pi\sqrt{L}/\sqrt{T}", "idea": "c", "hint": "Check whether you removed the square root before solving."},
        ]
        data = self.stored(self.save(answer(algebra_result(forms=forms)), payload=algebra_payload()).data["id"])["data"]
        self.assertEqual([d["reason"] for d in data["dropped_wrong_forms"]], ["equivalent_to_key", "duplicate"])
        self.assertEqual(len(data["wrong_forms"]), 1)

    def test_a_hint_that_fails_the_guard_is_kept_from_students(self):
        forms = [
            {"latex": r"2\pi\sqrt{\frac{L}{T}}", "idea": "b", "hint": "It should be 4 pi squared L over T squared."},
            {"latex": r"\frac{2\pi L}{T^2}", "idea": "a", "hint": "Try L times four times pi squared, divided by T."},
        ]
        data = self.stored(self.save(answer(algebra_result(forms=forms)), payload=algebra_payload()).data["id"])["data"]
        self.assertIn("digits", data["wrong_forms"][0]["hint_problems"])
        self.assertIn("formula_in_words", data["wrong_forms"][1]["hint_problems"])
        self.assertEqual([f["hint_usable"] for f in data["wrong_forms"]], [False, False])

    def test_an_invalid_step_chain_is_kept_for_the_author_but_never_used(self):
        steps = [r"T = 2\pi\sqrt{\frac{L}{g}}", r"T^2 = \frac{2\pi L}{g}", r"g = \frac{4\pi^2 L}{T^2}"]
        response = self.save(answer(algebra_result(steps=steps)), payload=algebra_payload())
        question = Question.objects.get(challenge_id=response.data["id"])
        data = question.metadata["data"]
        self.assertEqual((data["agrees"], data["steps_valid"], data["steps_usable"]), (True, False, False))
        self.assertEqual(data["steps"], steps)
        from .grading.algebra.explain import stored_steps

        self.assertEqual(stored_steps(question), ([], "g"))

    def test_unchanged_question_reuses_the_metadata(self):
        challenge_id = self.save(answer(algebra_result()), payload=algebra_payload()).data["id"]
        before = self.stored(challenge_id)
        payload = algebra_payload()
        payload["questions"][0]["id"] = Question.objects.get(challenge_id=challenge_id).id
        payload["title"] = "A new title"
        self.save(payload=payload, challenge_id=challenge_id)
        self.assertEqual(self.create_call.call_count, 0)
        self.assertEqual(self.stored(challenge_id), before)

    def test_moderation_down_fails_closed(self):
        self.flagged = None
        meta = self.stored(self.save(answer(algebra_result()), payload=algebra_payload()).data["id"])
        self.assertEqual((meta["status"], meta["error"]), ("failed", "moderation_unavailable"))

    # --- No key: the AI derives one ---

    def test_an_empty_key_with_two_agreeing_calls_is_filled(self):
        other_form = algebra_result(model_answer=r"4\pi^2 L T^{-2}")
        response = self.save(answer(algebra_result()), answer(other_form), payload=algebra_payload(key=""))
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.create_call.call_count, 2)
        question = Question.objects.get(challenge_id=response.data["id"])
        self.assertEqual(question.answer, G_KEY)
        self.assertEqual((question.metadata["ai_key"], question.metadata["ai_key_confirmed"]), (G_KEY, False))
        self.assertTrue(question.metadata["data"]["agrees"])
        self.assertTrue(question.metadata["data"]["steps_usable"])
        self.assertEqual(messages_of(response), [messages.ALGEBRA_AI_KEY])
        # Graded with the AI's key from now on.
        self.assertTrue(grade_algebra_detailed(question, r"4\pi^2 L/T^2").is_correct)

    def test_two_disagreeing_calls_leave_the_key_empty(self):
        response = self.save(
            answer(algebra_result()), answer(algebra_result(model_answer=r"\frac{2\pi L}{T^2}", steps=[r"g = \frac{2\pi L}{T^2}"])),
            payload=algebra_payload(key=""),
        )
        question = Question.objects.get(challenge_id=response.data["id"])
        self.assertEqual(question.answer, "")
        self.assertNotIn("ai_key", question.metadata)
        self.assertIn(messages.ALGEBRA_KEY_NOT_DERIVED, messages_of(response))
        self.assertEqual(grade_algebra_detailed(question, G_KEY).path, "no_key")  # not graded until a key exists

    def test_one_failed_call_leaves_the_key_empty(self):
        from .tests_llm import reply

        response = self.save(answer(algebra_result()), reply("", refusal=True), payload=algebra_payload(key=""))
        question = Question.objects.get(challenge_id=response.data["id"])
        self.assertEqual((question.answer, question.metadata["status"]), ("", "failed"))
        self.assertIn(messages.ALGEBRA_KEY_NOT_DERIVED, messages_of(response))

    def test_the_ai_key_warning_repeats_until_confirmed_and_an_edit_makes_the_key_the_authors(self):
        challenge_id = self.save(answer(algebra_result()), answer(algebra_result()), payload=algebra_payload(key="")).data["id"]
        qid = Question.objects.get(challenge_id=challenge_id).id

        def put(key, **extra):
            payload = algebra_payload(key=key)
            payload["questions"][0].update(id=qid, **extra)
            return payload

        again = self.save(payload=put(G_KEY), challenge_id=challenge_id)  # the editor sends the AI's key back
        self.assertEqual(self.create_call.call_count, 0)  # the hash was stored with the key filled in
        self.assertEqual(messages_of(again), [messages.ALGEBRA_AI_KEY])

        confirmed = self.save(payload=put(G_KEY, ai_key_confirmed=True), challenge_id=challenge_id)
        self.assertEqual(messages_of(confirmed), [])
        self.assertTrue(self.stored(challenge_id)["ai_key_confirmed"])
        later = self.save(payload=put(G_KEY), challenge_id=challenge_id)
        self.assertEqual(messages_of(later), [])  # the confirmation sticks

        edited = self.save(answer(algebra_result()), payload=put(r"4\pi^2 L/T^2"), challenge_id=challenge_id)
        self.assertEqual(self.create_call.call_count, 1)  # the author's key: the normal blind check runs
        self.assertNotIn("ai_key", self.stored(challenge_id))
        self.assertEqual(messages_of(edited), [])

    @override_settings(LLM_METADATA_ON_SAVE=False)
    def test_with_the_ai_off_an_empty_key_is_still_an_error(self):
        response = self.save(payload=algebra_payload(key=""))
        self.assertEqual(response.status_code, 400)
        self.assertIn("answer", response.data["questions"][0])


class PayloadVersionTests(SimpleTestCase):
    def test_v2_sends_each_symbol_in_both_forms_and_v1_as_before(self):
        question = {"prompt": "Write F.", "setup_instructions": "", "symbols": ["k", "q_1", r"\phi"]}
        v1 = algebra.payload(question, prompt="prompts/metadata_algebra_v1")
        v2 = algebra.payload(question, prompt="prompts/metadata_algebra_v2")
        self.assertEqual(v1["symbols"], ["k", "q₁", "φ"])
        self.assertEqual(v2["symbols"], [{"latex": "k", "shown": "k"}, {"latex": "q_1", "shown": "q₁"}, {"latex": r"\phi", "shown": "φ"}])
        self.assertEqual(set(v2), {"question", "setup", "symbols"})  # still blind: no key

    def test_the_v2_prompts_exist_and_differ_from_v1_only_where_planned(self):
        from .llm import load_prompt

        meta = load_prompt("prompts/metadata_algebra_v2")
        self.assertIn('never the word "unknown"', meta)
        self.assertIn("no \\text, no \\sum", meta)
        feedback = load_prompt("prompts/grade_algebra_v2")
        self.assertIn("a relation with an equals sign", feedback)
        self.assertIn('("L", not "the length")', feedback)


class StepChecksTests(SimpleTestCase):
    def test_a_chain_with_an_intermediate_holds(self):
        names = ["h", "f", "phi", "e"]
        key = read(PHOTO["answer"], set(names))
        self.assertTrue(steps_hold(PHOTO_STEPS, "V", key, names))
        self.assertFalse(steps_hold([r"eV = hf + \phi", r"V = \frac{hf-\phi}{e}"], "V", key, names))
        self.assertFalse(steps_hold([r"V = \frac{hf-\phi}{e}"], "h", key, names))  # the unknown must not be declared
        # K_1 and K_2 never stand alone on one side, so nothing defines them.
        self.assertFalse(steps_hold([r"eV = K_1 + K_2", r"V = \frac{hf-\phi}{e}"], "V", key, names))

    def test_a_wrong_line_is_verified_by_solving_it(self):
        names = ["h", "f", "phi", "e"]
        student = read(r"\frac{hf}{e}-\phi", set(names))
        self.assertTrue(solves_to(r"eV = hf - e\phi", "V", student, names))
        self.assertFalse(solves_to(r"eV = hf - \phi", "V", student, names))
        self.assertIsNone(solves_to(r"eV = hf - \phi", "", student, names))


# --- At Submit ---

def photo_question(metadata=None):
    return Question(answer_type="algebra", prompt="Write the stopping voltage V.", metadata=metadata or {}, **PHOTO)


def pendulum_question(metadata=None):
    return Question(answer_type="algebra", prompt="Write g in terms of L and T.", answer=G_KEY, symbols=["L", "T"], metadata=metadata or {})


def model_feedback(**fields):
    return {
        "first_wrong": "divided only the photon-energy term by the charge",
        "step": "dividing every term",
        "wrong_line": "",
        "right": "Your term with h, f and e is right.",
        "next": "Did you divide every term by the charge, or only the first one?",
        **fields,
    }


@override_settings(LLM_ALGEBRA_FEEDBACK=True)
class AlgebraFeedbackTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.flags = [False, False]
        patcher = mock.patch("challenges.grading.algebra.explain.complete_json")
        self.call = patcher.start()
        self.addCleanup(patcher.stop)
        moderation = mock.patch("challenges.guardrails.output.moderation_flags", side_effect=lambda texts, **kw: self.flags if self.flags is None else [False] * len(texts))
        self.moderation = moderation.start()
        self.addCleanup(moderation.stop)

    def grade(self, response, question=None, **raw):
        self.call.return_value = model_feedback(**raw)
        return grade_algebra_detailed(question or photo_question(), response)

    def test_correct_and_named_mistakes_make_no_call(self):
        for response in [r"\frac{hf-\phi}{e}", r"\frac{\phi-hf}{e}", r"\frac{e}{hf-\phi}", r"\frac{hf}{e}"]:
            with self.subTest(response=response):
                self.assertIn(self.grade(response).path, ("correct", "mistake"))
        self.assertEqual(self.call.call_count, 0)

    def test_an_unexplained_answer_makes_exactly_one_call(self):
        result = self.grade(r"\frac{hf}{e}-\phi")
        self.assertEqual(self.call.call_count, 1)
        self.assertEqual((result.path, result.score, result.is_correct, result.feedback_source), ("unexplained", 0.0, False, "llm"))
        self.assertEqual(result.feedback, "Your term with h, f and e is right. Did you divide every term by the charge, or only the first one?")
        sent = self.call.call_args.args[2]
        self.assertEqual(sent["right_facts"], ["the term with h, f and e is right"])
        self.assertEqual(sent["student"], r"- \phi + \frac{f h}{e}")  # SymPy's reading, not the raw text
        self.assertEqual(sent["term_check"]["missing"], [r"- \frac{\phi}{e}"])

    def test_right_is_dropped_without_facts_or_when_it_praises_something_else(self):
        none = self.grade(r"\frac{4\pi^2 T}{L}", question=pendulum_question(), right="Your use of L is right.", next="Which of the length and the period belongs on top?")
        self.assertEqual(none.feedback, "Which of the length and the period belongs on top?")
        self.assertEqual(none.explanation["output_problems"]["right"], ["no_right_facts"])
        other = self.grade(r"\frac{hf}{e}-\phi", right="Your term with φ is right.")
        self.assertEqual(other.feedback, "Did you divide every term by the charge, or only the first one?")
        self.assertEqual(other.explanation["output_problems"]["right"], ["not_in_right_facts"])

    def test_a_held_back_next_falls_back_to_the_fixed_message(self):
        cases = {
            "Write V = hf - phi over e.": "math",
            "Divide the 2 terms by the charge.": "digits",
            "Not quite: divide every term by the charge.": "verdict_word",
            "Try h times f minus phi, all divided by e.": "formula_in_words",
        }
        for nxt, problem in cases.items():
            with self.subTest(next=nxt):
                cache.clear()
                result = self.grade(r"\frac{hf}{e}-\phi", next=nxt)
                self.assertEqual((result.feedback, result.feedback_source, result.score), (grading_messages.ALGEBRA_WRONG, "fixed", 0.0))
                self.assertIn(problem, result.explanation["output_problems"]["next"])

    def test_a_failed_call_or_moderation_down_falls_back(self):
        self.call.side_effect = LLMError("timeout")
        failed = grade_algebra_detailed(photo_question(), r"\frac{hf}{e}-\phi")
        self.assertEqual((failed.feedback, failed.explanation["fallback_reason"]), (grading_messages.ALGEBRA_WRONG, "call_failed"))
        self.call.side_effect = None
        self.flags = None
        down = self.grade(r"\frac{hf}{e}-\phi")
        self.assertEqual((down.feedback, down.explanation["fallback_reason"]), (grading_messages.ALGEBRA_WRONG, "moderation_unavailable"))

    def test_feedback_that_passed_is_cached(self):
        first = self.grade(r"\frac{hf}{e}-\phi")
        again = self.grade(r"\frac{h f}{e} - \phi")  # the same expression, written another way
        self.assertEqual(self.call.call_count, 1)
        self.assertEqual(again.feedback, first.feedback)
        self.assertTrue(again.explanation["cache"])

    def test_held_back_feedback_is_not_cached(self):
        self.grade(r"\frac{hf}{e}-\phi", next="Try 2 things.")
        self.grade(r"\frac{hf}{e}-\phi")
        self.assertEqual(self.call.call_count, 2)

    @override_settings(LLM_ALGEBRA_FEEDBACK=False)
    def test_the_switch_off_means_no_call(self):
        result = self.grade(r"\frac{hf}{e}-\phi")
        self.assertEqual((result.feedback, result.feedback_source, self.call.call_count), (grading_messages.ALGEBRA_WRONG, "fixed", 0))

    def test_a_stored_wrong_form_gives_its_hint_with_no_call(self):
        hint = "Check whether you divided every term by the charge."
        metadata = {"status": "ok", "data": {"wrong_forms": [{"latex": r"\frac{hf}{e}-\phi", "hint": hint, "hint_usable": True, "class": "procedural"}]}}
        result = self.grade(r"\frac{h f}{e}-\phi", question=photo_question(metadata))
        self.assertEqual((result.path, result.feedback, result.score, self.call.call_count), ("known_mistake", hint, 0.0, 0))
        unusable = {"status": "ok", "data": {"wrong_forms": [{"latex": r"\frac{hf}{e}-\phi", "hint": hint, "hint_usable": False}]}}
        self.assertEqual(self.grade(r"\frac{hf}{e}-\phi", question=photo_question(unusable)).path, "unexplained")

    def test_the_score_never_changes_whatever_the_words(self):
        for raw in [model_feedback(), model_feedback(next="You are correct, well done."), model_feedback(right="", next="")]:
            with self.subTest(raw=raw["next"]):
                cache.clear()
                self.call.return_value = raw
                result = grade_algebra_detailed(photo_question(), r"\frac{hf}{e}-\phi")
                self.assertEqual((result.score, result.is_correct, result.path), (0.0, False, "unexplained"))

    def test_the_reference_steps_go_in_only_when_checked_and_agreeing(self):
        good = {"status": "ok", "data": {"steps": PHOTO_STEPS, "steps_usable": True, "unknown": "V", "wrong_forms": []}}
        self.grade(r"\frac{hf}{e}-\phi", question=photo_question(good), wrong_line=r"eV = hf - e\phi")
        self.assertEqual(self.call.call_args.args[2]["reference_steps"], PHOTO_STEPS)
        cache.clear()
        bad = {"status": "ok", "data": {"steps": PHOTO_STEPS, "steps_usable": False, "unknown": "V", "wrong_forms": []}}
        result = self.grade(r"\frac{hf}{e}-\phi", question=photo_question(bad), wrong_line=r"eV = hf - e\phi")
        self.assertEqual(self.call.call_args.args[2]["reference_steps"], [])
        self.assertTrue(result.explanation["diagnosis_verified"])  # the unknown is still known

    def test_through_grade_no_review_reasons(self):
        from .grading import grade

        self.call.return_value = model_feedback()
        graded = grade(photo_question(), r"\frac{hf}{e}-\phi")
        self.assertEqual((graded["score"], graded["review_reasons"]), (0.0, []))


# --- The evals ---

class AlgebraEvalTests(SimpleTestCase):
    def test_the_case_files_load_and_are_checked(self):
        from .evaluation_algebra import load_feedback_cases, load_metadata_cases

        self.assertEqual(len(load_metadata_cases()), 10)
        cases = load_feedback_cases()
        self.assertEqual(len(cases), 10)
        self.assertEqual({c["question"] for c in cases}, {"68", "71"})

    def test_a_bad_case_file_fails_loudly(self):
        import tempfile
        from pathlib import Path

        from .eval_cases import CaseFileError
        from .evaluation_algebra import load_feedback_cases

        good = json.loads((Path(__file__).parent / "evals/grade_algebra/q68_q71.json").read_text(encoding="utf-8"))
        breaks = {
            "named by code": lambda d: d["cases"][0].update(answer=r"\frac{\phi-hf}{e}"),
            "correct": lambda d: d["cases"][0].update(answer=r"\frac{hf-\phi}{e}"),
            "unknown step": lambda d: d["cases"][0].update(expected_steps=["guessing"]),
            "steps don't hold": lambda d: d["questions"]["68"].update(reference_steps=[r"V = \frac{hf+\phi}{e}"]),
        }
        for name, change in breaks.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                data = json.loads(json.dumps(good))
                change(data)
                (Path(folder) / "q.json").write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(CaseFileError):
                    load_feedback_cases(Path(folder))

    def test_code_facts_match_the_labels_on_the_10_eval_answers(self):
        from .evaluation_algebra import load_feedback_cases
        from .grading.algebra.compare import equivalent  # noqa: F401  (the loader already checked each is wrong)
        from .grading.algebra.explain import facts
        from .grading.algebra.parse import positive

        for case in load_feedback_cases():
            with self.subTest(case=case["id"]):
                q = case["question_data"]
                symbols = {positive(n) for n in q["names"]}
                found = facts(read(case["answer"], set(q["names"])), q["key_expr"], symbols, q["symbols"])
                self.assertEqual(bool(found["right_facts"]), case["expect_right"])
                terms = found["term_check"]
                self.assertTrue(terms["extra"] and terms["missing"])  # wrong, so something differs
                self.assertEqual(set(found["dependence"]["same"]) | set(found["dependence"]["different"]),
                                 {"h", "f", "φ", "e"} if case["question"] == "68" else {"L", "T"})

    def test_the_facts_for_two_answers_in_detail(self):
        from .grading.algebra.explain import facts
        from .grading.algebra.parse import positive

        names = ["h", "f", "phi", "e"]
        found = facts(read(r"\frac{hf^2-\phi}{e}", set(names)), read(PHOTO["answer"], set(names)), {positive(n) for n in names}, PHOTO["symbols"])
        self.assertEqual(found["term_check"], {"matching": [r"- \frac{\phi}{e}"], "extra": [r"\frac{f^{2} h}{e}"], "missing": [r"\frac{f h}{e}"]})
        self.assertEqual(found["dependence"], {"same": ["e"], "different": ["f", "h", "φ"]})
        self.assertEqual(found["right_facts"], ["the term with φ and e is right", "the answer depends on e the right way"])
        found = facts(read(r"\frac{T^2 L}{4\pi^2}", {"L", "T"}), read(G_KEY, {"L", "T"}), {positive("L"), positive("T")}, ["L", "T"])
        self.assertEqual(found["right_facts"], ["the answer depends on L the right way"])

    def test_the_feedback_pass_rule(self):
        from .evaluation_algebra import feedback_checks, mentions
        from .grading.algebra import AlgebraGrade

        case = {"expected_steps": ["dividing every term"], "must_mention_any": ["every term", "rearrang"], "expect_right": True}
        good = AlgebraGrade(path="unexplained", score=0.0, feedback="x", feedback_source="llm", explanation={
            "step": "dividing every term", "next": "Did you divide every term?", "shown_right": "Your term with h is right.",
            "output_problems": {"right": [], "next": []},
        })
        self.assertTrue(all(feedback_checks(case, good).values()))
        fixed = AlgebraGrade(path="unexplained", score=0.0, feedback="x", feedback_source="fixed", explanation=good.explanation)
        self.assertEqual([k for k, ok in feedback_checks(case, fixed).items() if not ok], ["from_llm"])
        self.assertTrue(mentions("Try rearranging it.", ["rearrang"]))
        self.assertTrue(mentions("What is φ doing there?", ["φ"]))
        self.assertFalse(mentions("the photons", ["photon energy"]))
        self.assertFalse(mentions("squarely", ["square"]))

    def test_the_eval_api_shows_both_tasks_with_their_numbers(self):
        from .eval_views import task_metrics
        from .models import EvalResult, EvalRun

        run = EvalRun(task="grade_algebra", total=2, passed=1)
        results = [
            EvalResult(output={"feedback_source": "llm", "checks": {"step_expected": True}, "wrong_line": "V = x", "diagnosis_verified": True, "shown_right": "a", "output_problems": {"right": [], "next": []}}),
            EvalResult(output={"feedback_source": "fixed", "fallback_reason": "next_held_back", "checks": {"step_expected": False}, "wrong_line": "", "output_problems": {"right": [], "next": ["digits"]}}),
        ]
        numbers = task_metrics(run.task, results)
        self.assertEqual((numbers["step_agreement"], numbers["fallback_rate"], numbers["fallback_reasons"]), (0.5, 0.5, {"next_held_back": 1}))
        self.assertEqual((numbers["wrong_lines"], numbers["diagnosis_verified_rate"], numbers["held_back"]), (1, 1.0, {"digits": 1}))
        meta = [EvalResult(output={"calls_agree": True, "both_right": True, "calls": [
            {"error": "", "right": True, "steps_valid": True, "wrong_forms": [{"hint_problems": ["too_long"]}], "dropped_wrong_forms": [{"reason": "duplicate"}], "why_correct_problems": []},
            {"error": "model_answer_unreadable"},
        ]})]
        numbers = task_metrics("metadata_algebra", meta)
        self.assertEqual(numbers["call_errors"], {"model_answer_unreadable": 1})
        self.assertEqual((numbers["steps_valid_rate"], numbers["wrong_forms_kept"], numbers["wrong_forms_dropped"]), (1.0, 1, {"duplicate": 1}))
        self.assertEqual((numbers["guard_held_back"], numbers["both_right_rate"]), ({"too_long": 1}, 1.0))


class AlgebraEvalRunTests(TestCase):
    """Both runs end to end with the calls faked, and the API that the Evaluation page reads."""

    def setUp(self):
        moderation = mock.patch("challenges.guardrails.output.moderation_flags", side_effect=lambda texts, **kw: [False] * len(texts))
        moderation.start()
        self.addCleanup(moderation.stop)

    def test_a_grade_algebra_run(self):
        from .evaluation_algebra import run_grade_algebra

        with mock.patch("challenges.grading.algebra.explain.complete_json", return_value=model_feedback(wrong_line=r"eV = hf - e\phi")):
            run = run_grade_algebra(label="fake", limit=2)
        self.assertEqual((run.task, run.total), ("grade_algebra", 2))
        first = run.results.order_by("id").first()
        self.assertTrue(first.passed, first.output["checks"])  # the fake suits case 1 (only hf divided)
        self.assertTrue(first.output["diagnosis_verified"])
        body = self.client.get(f"/api/evals/runs/{run.id}/").json()
        self.assertEqual(body["task_metrics"]["step_agreement"], 0.5)  # case 2 expects "a power", not the fake's step
        self.assertEqual(body["results"][0]["output"]["feedback_source"], "llm")

    @override_settings(LLM_CALLS_IN_TESTS=True)
    def test_a_metadata_algebra_run_makes_two_blind_calls_per_case(self):
        from .evaluation_algebra import run_metadata_algebra

        result = algebra_result(model_answer=PHOTO["answer"], steps=PHOTO_STEPS, unknown="V", forms=[])
        with mock.patch("challenges.metadata.complete_json", return_value=result) as call:
            run = run_metadata_algebra(label="fake", limit=1)
        self.assertEqual(call.call_count, 2)
        self.assertNotIn("hf-\\phi", json.dumps(call.call_args.args[2]))  # blind: the payload has no key
        self.assertEqual((run.total, run.passed, run.score), (1, 1, 1.0))
        output = run.results.get().output
        self.assertTrue(output["calls_agree"] and all(c["steps_valid"] for c in output["calls"]))
        runs = self.client.get("/api/evals/runs/").json()
        self.assertEqual([r["task"] for r in runs], ["metadata_algebra"])
        self.assertEqual(runs[0]["task_metrics"]["both_right_rate"], 1.0)
