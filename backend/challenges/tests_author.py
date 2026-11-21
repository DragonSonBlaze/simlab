from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Attempt, Challenge, Question

AUTHOR_URL = "/api/author/challenges/"
KEY_FIELDS = ["answer", "tolerance", "rubric", "choice_feedback", "measured_with", "wrong_answers"]


def example_payload():
    """The payload from the brief (section 3), on the pendulum sim (id 1 in the fixture)."""
    return {
        "simulation": 1,
        "title": "Gravity on Planet X",
        "statement": "Your probe has landed on Planet X. Use the pendulum to work out its gravity.",
        "learning_goals": ["Mass does not change a pendulum's period", "Measure a period with Period Trace"],
        "questions": [
            {
                "order": 0,
                "kind": "predict",
                "answer_type": "choice",
                "prompt": "You double the mass of the bob. What happens to the period?",
                "setup_instructions": "Earth gravity. Set Length 1 to 0.5 m.",
                "sim_setup": {"length": 0.5, "gravity": "Earth"},
                "choices": ["It gets shorter", "It stays the same", "It gets longer"],
                "answer": 1,
                "choice_feedback": ["Compare the two effects.", "Right: mass cancels.", "Time 10 swings at each mass."],
            },
            {
                "order": 1,
                "kind": "measure",
                "answer_type": "numeric",
                "prompt": "Switch to Planet X. Measure the period of the pendulum.",
                "setup_instructions": "Gravity menu: Planet X. Set Length 1 to 0.5 m. Turn on Period Trace.",
                "sim_setup": {"length": 0.5, "gravity": "Planet X"},
                "answer": 1.179,
                "tolerance": 0.05,
                "unit": "s",
                "measured_with": "period_trace",
                "wrong_answers": [
                    {
                        "value": 1.419,
                        "feedback": "That's the period with Earth's gravity. Check that the Gravity menu is set to Planet X.",
                    },
                    {
                        "value": 0.59,
                        "feedback": "Period Trace shows a full swing, there and back. Check you didn't time only half of it.",
                    },
                ],
            },
            {
                "order": 2,
                "kind": "explain",
                "answer_type": "text",
                "prompt": "Explain why changing the mass doesn't change the period.",
                "setup_instructions": "No new set-up. You can change Mass 1 and watch Period Trace.",
                "sim_setup": {},
                "answer": ["Mass cancels, so the period depends only on length and g.", "The mass cancels out."],
                "rubric": "Bigger force but more inertia\nPeriod depends only on length and g\nCites the sim",
            },
        ],
    }


class AuthorApiTestCase(TestCase):
    fixtures = ["examples"]

    def setUp(self):
        self.client = APIClient()
        cache.clear()  # the throttle counts requests in the cache; start every test from zero

    def create(self, payload=None):
        response = self.client.post(AUTHOR_URL, payload or example_payload(), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def put(self, challenge_id, payload):
        return self.client.put(f"{AUTHOR_URL}{challenge_id}/", payload, format="json")

    def payload_with_ids(self, created):
        payload = example_payload()
        for q, qid in zip(payload["questions"], created["question_ids"]):
            q["id"] = qid
        return payload


class CreateTests(AuthorApiTestCase):
    def test_create_saves_rows_in_order(self):
        created = self.create()
        challenge = Challenge.objects.get(id=created["id"])
        self.assertEqual(challenge.status, "ready")
        self.assertEqual(challenge.title, "Gravity on Planet X")
        questions = list(challenge.questions.order_by("order"))
        self.assertEqual(created["question_ids"], [q.id for q in questions])
        self.assertEqual([q.order for q in questions], [0, 1, 2])
        self.assertEqual([q.answer_type for q in questions], ["choice", "numeric", "text"])
        self.assertEqual(questions[1].answer, 1.179)
        self.assertEqual(questions[1].measured_with, "period_trace")
        self.assertEqual(questions[2].answer[0], "Mass cancels, so the period depends only on length and g.")
        self.assertIsInstance(created["warnings"], list)

    def test_inactive_answer_fields_are_stored_empty(self):
        payload = example_payload()
        payload["questions"][0]["rubric"] = "left over from text mode"
        payload["questions"][0]["tolerance"] = 3
        payload["questions"][0]["wrong_answers"] = [{"value": 2, "feedback": "Only numeric questions use these."}]
        created = self.create(payload)
        question = Question.objects.get(id=created["question_ids"][0])
        self.assertEqual(question.rubric, "")
        self.assertIsNone(question.tolerance)
        self.assertEqual(question.wrong_answers, [])

    def test_wrong_answers_are_saved_trimmed_and_optional(self):
        payload = example_payload()
        payload["questions"][1]["wrong_answers"][0]["feedback"] += "  "
        payload["questions"][1]["wrong_answers"][0]["extra"] = "dropped"
        created = self.create(payload)
        saved = Question.objects.get(id=created["question_ids"][1]).wrong_answers
        self.assertEqual(saved, example_payload()["questions"][1]["wrong_answers"])

        del payload["questions"][1]["wrong_answers"]
        created = self.create(payload)
        self.assertEqual(Question.objects.get(id=created["question_ids"][1]).wrong_answers, [])

    def test_client_cannot_set_status(self):
        payload = example_payload()
        payload["status"] = "failed"
        payload["error"] = "injected"
        created = self.create(payload)
        challenge = Challenge.objects.get(id=created["id"])
        self.assertEqual(challenge.status, "ready")
        self.assertEqual(challenge.error, "")

    def test_order_comes_from_position(self):
        payload = example_payload()
        payload["questions"][0]["order"] = 7
        created = self.create(payload)
        self.assertEqual(Question.objects.get(id=created["question_ids"][0]).order, 0)


class ValidationTests(AuthorApiTestCase):
    def assert_question_error(self, payload, index, field):
        before = Challenge.objects.count()
        response = self.client.post(AUTHOR_URL, payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn(field, response.data["questions"][index], response.data)
        self.assertEqual(Challenge.objects.count(), before)  # nothing written

    def test_choice_index_out_of_range(self):
        payload = example_payload()
        payload["questions"][0]["answer"] = 3
        self.assert_question_error(payload, 0, "answer")

    def test_numeric_answer_must_be_a_number(self):
        payload = example_payload()
        payload["questions"][1]["answer"] = "abc"
        self.assert_question_error(payload, 1, "answer")

    def test_tolerance_must_be_positive(self):
        payload = example_payload()
        payload["questions"][1]["tolerance"] = 0
        self.assert_question_error(payload, 1, "tolerance")

    def test_text_needs_a_rubric(self):
        payload = example_payload()
        payload["questions"][2]["rubric"] = "  \n "
        self.assert_question_error(payload, 2, "rubric")

    def test_one_choice_is_not_enough(self):
        payload = example_payload()
        payload["questions"][0]["choices"] = ["Only one"]
        payload["questions"][0]["answer"] = 0
        payload["questions"][0]["choice_feedback"] = [""]
        self.assert_question_error(payload, 0, "choices")

    def test_setup_instructions_required(self):
        payload = example_payload()
        payload["questions"][1]["setup_instructions"] = "   "
        self.assert_question_error(payload, 1, "setup_instructions")

    def test_unknown_simulation(self):
        payload = example_payload()
        payload["simulation"] = 9999
        response = self.client.post(AUTHOR_URL, payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("simulation", response.data)

    def test_bool_is_not_a_choice_index(self):
        payload = example_payload()
        payload["questions"][0]["answer"] = True
        self.assert_question_error(payload, 0, "answer")

    def test_nested_sim_setup_rejected(self):
        payload = example_payload()
        payload["questions"][0]["sim_setup"] = {"length": {"value": 0.5}}
        self.assert_question_error(payload, 0, "sim_setup")

    def test_bad_wrong_answers(self):
        row = {"value": 1.419, "feedback": "Check the Gravity menu."}
        bad = [
            "not a list",
            [{"value": "1.419", "feedback": "A string is not a number."}],
            [{"value": True, "feedback": "A bool is not a number."}],
            [{"feedback": "No value."}],
            [{"value": 1.419, "feedback": "   "}],
            [{"value": 1.419}],
            [{"value": 1.419, "feedback": "x" * 1001}],
            ["1.419"],
            [row] * 11,
        ]
        for rows in bad:
            with self.subTest(rows=str(rows)[:60]):
                payload = example_payload()
                payload["questions"][1]["wrong_answers"] = rows
                self.assert_question_error(payload, 1, "wrong_answers")

    def test_unknown_question_id_on_create(self):
        payload = example_payload()
        payload["questions"][0]["id"] = Question.objects.get(challenge_id=1).id
        self.assert_question_error(payload, 0, "id")


class UpdateTests(AuthorApiTestCase):
    def test_edit_keeps_attempts_and_ids(self):
        created = self.create()
        question_id = created["question_ids"][1]
        Attempt.objects.create(question_id=question_id, response="1.2")
        payload = self.payload_with_ids(created)
        payload["questions"][1]["prompt"] = "Measure the period on Planet X, again."
        response = self.put(created["id"], payload)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["question_ids"], created["question_ids"])
        self.assertEqual(Question.objects.get(id=question_id).prompt, "Measure the period on Planet X, again.")
        self.assertEqual(Attempt.objects.filter(question_id=question_id).count(), 1)
        self.assertEqual(Challenge.objects.filter(title="Gravity on Planet X").count(), 1)

    def test_removed_question_is_deleted_and_new_one_created(self):
        created = self.create()
        payload = self.payload_with_ids(created)
        removed = payload["questions"].pop(0)
        new = dict(payload["questions"][0], prompt="A brand new question.")
        del new["id"]
        payload["questions"].append(new)
        response = self.put(created["id"], payload)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(Question.objects.filter(id=removed["id"]).exists())
        ids = response.data["question_ids"]
        self.assertEqual(ids[:2], created["question_ids"][1:])
        self.assertNotIn(ids[2], created["question_ids"])
        self.assertEqual(list(Question.objects.filter(challenge_id=created["id"]).values_list("order", flat=True)), [0, 1, 2])

    def test_question_from_another_challenge_rejected(self):
        created = self.create()
        other = Question.objects.get(challenge_id=1)
        other_prompt = other.prompt
        payload = self.payload_with_ids(created)
        payload["questions"][0]["id"] = other.id
        response = self.put(created["id"], payload)
        self.assertEqual(response.status_code, 400)
        self.assertIn("doesn't belong to this challenge", str(response.data["questions"][0]["id"]))
        other.refresh_from_db()
        self.assertEqual(other.prompt, other_prompt)
        self.assertEqual(other.challenge_id, 1)

    def test_duplicate_question_ids_rejected(self):
        created = self.create()
        payload = self.payload_with_ids(created)
        payload["questions"][1]["id"] = payload["questions"][0]["id"]
        response = self.put(created["id"], payload)
        self.assertEqual(response.status_code, 400)
        self.assertIn("id", response.data["questions"][1])

    def test_put_cannot_set_status(self):
        created = self.create()
        payload = self.payload_with_ids(created)
        payload["status"] = "failed"
        self.assertEqual(self.put(created["id"], payload).status_code, 200)
        self.assertEqual(Challenge.objects.get(id=created["id"]).status, "ready")

    def test_put_unknown_challenge(self):
        self.assertEqual(self.put(9999, example_payload()).status_code, 404)


class ReadTests(AuthorApiTestCase):
    def test_author_get_has_keys_and_student_get_has_none(self):
        created = self.create()
        Attempt.objects.create(question_id=created["question_ids"][1], response="1.2")
        author = self.client.get(f"{AUTHOR_URL}{created['id']}/")
        self.assertEqual(author.status_code, 200)
        questions = author.data["questions"]
        self.assertEqual([q["id"] for q in questions], created["question_ids"])
        for field in ["answer", "rubric", "choice_feedback", "measured_with", "wrong_answers", "attempt_count"]:
            self.assertIn(field, questions[0])
        self.assertEqual(questions[1]["wrong_answers"], example_payload()["questions"][1]["wrong_answers"])
        self.assertEqual([q["attempt_count"] for q in questions], [0, 1, 0])

        student = self.client.get(f"/api/challenges/{created['id']}/")
        self.assertEqual(student.status_code, 200)
        for question in student.data["questions"]:
            for field in KEY_FIELDS:
                self.assertNotIn(field, question)

    def test_list_counts(self):
        created = self.create()
        first, second = created["question_ids"][:2]
        Attempt.objects.create(question_id=first, response=1)
        Attempt.objects.create(question_id=first, response=0)
        Attempt.objects.create(question_id=second, response=1.2)
        response = self.client.get(AUTHOR_URL)
        self.assertEqual(response.status_code, 200)
        rows = {row["id"]: row for row in response.data}
        self.assertEqual(response.data[0]["id"], created["id"])  # newest first
        self.assertEqual(rows[created["id"]]["question_count"], 3)
        self.assertEqual(rows[created["id"]]["attempt_count"], 3)
        self.assertEqual(rows[created["id"]]["simulation_title"], "Pendulum Lab: Energy")
        self.assertEqual(rows[1]["question_count"], 1)
        self.assertEqual(rows[1]["attempt_count"], 0)


class DeleteTests(AuthorApiTestCase):
    def test_delete_cascades(self):
        created = self.create()
        Attempt.objects.create(question_id=created["question_ids"][0], response=1)
        response = self.client.delete(f"{AUTHOR_URL}{created['id']}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Challenge.objects.filter(id=created["id"]).exists())
        self.assertFalse(Question.objects.filter(id__in=created["question_ids"]).exists())
        self.assertFalse(Attempt.objects.filter(question_id__in=created["question_ids"]).exists())

    def test_delete_unknown(self):
        self.assertEqual(self.client.delete(f"{AUTHOR_URL}9999/").status_code, 404)


class WarningTests(AuthorApiTestCase):
    def messages(self, payload, field=None):
        warnings = self.create(payload)["warnings"]
        return [w["message"] for w in warnings if field is None or w["field"] == field]

    def test_clean_payload_has_no_warnings(self):
        self.assertEqual(self.create()["warnings"], [])

    def test_friction_has_no_numbers(self):
        payload = example_payload()
        payload["questions"][0]["sim_setup"]["friction"] = 0.2
        payload["questions"][0]["setup_instructions"] += " Set Friction to 0.2."
        self.assertEqual(
            self.messages(payload, "sim_setup.friction"),
            ["Friction has no numbers, so it can't be given a numeric value."],
        )

    def test_length_above_max(self):
        payload = example_payload()
        payload["questions"][1]["sim_setup"]["length"] = 2
        payload["questions"][1]["setup_instructions"] = "Gravity menu: Planet X. Set Length 1 to 2 m."
        self.assertEqual(self.messages(payload, "sim_setup.length"), ["Length 1 2 m is above the max of 1 m."])

    def test_unknown_control_and_tool(self):
        payload = example_payload()
        payload["questions"][1]["sim_setup"]["mass_2"] = 0.5
        payload["questions"][1]["measured_with"] = "laser"
        messages = self.messages(payload)
        self.assertIn("mass_2 isn't a control on Pendulum Lab: Energy.", messages)
        self.assertIn("laser isn't a tool or readout on this sim.", messages)

    def test_setup_steps_must_mention_rows(self):
        payload = example_payload()
        payload["questions"][1]["setup_instructions"] = "Set Length 1 to 0.50 m."  # 0.50 still matches 0.5
        self.assertEqual(
            self.messages(payload, "setup_instructions"), ["The set-up steps don't mention Gravity = Planet X."]
        )

    def test_answer_leak_matches_without_trailing_zeros(self):
        payload = example_payload()
        payload["questions"][2]["prompt"] = "The period was 1.1790 s. Explain why mass doesn't matter."
        payload["statement"] += " Not 11.179 though."  # a different number token: no warning
        self.assertEqual(
            self.messages(payload, "prompt"), ["Question 2's answer 1.179 appears in Question 3's prompt."]
        )
        self.assertEqual(self.messages(payload, "statement"), [])

    def test_tolerance_too_loose_and_too_tight(self):
        payload = example_payload()
        payload["questions"][1]["tolerance"] = 0.5
        self.assertEqual(
            self.messages(payload, "tolerance"), ["±0.5 s is 42% of 1.179 s, so almost any answer passes."]
        )
        payload["questions"][1]["tolerance"] = 0.001
        self.assertEqual(len(self.messages(payload, "tolerance")), 1)

    def test_rubric_and_feedback(self):
        payload = example_payload()
        payload["questions"][2]["rubric"] = "Mass cancels"
        payload["questions"][0]["choice_feedback"] = ["", "", "Time 10 swings."]
        self.assertEqual(self.messages(payload, "rubric"), ["Only one rubric criterion: partial credit isn't possible."])
        # Option 2 is the correct one, so only option 1's blank feedback is a problem.
        self.assertEqual(
            self.messages(payload, "choice_feedback"), ["Option 1 has no feedback for students who pick it."]
        )

    def test_numeric_question_without_wrong_answers(self):
        payload = example_payload()
        payload["questions"][1]["wrong_answers"] = []
        messages = self.messages(payload, "wrong_answers")
        self.assertEqual(len(messages), 1)
        self.assertTrue(messages[0].startswith("Question 2 has no common wrong answers."))

    def test_wrong_answer_inside_the_tolerance_of_the_key(self):
        payload = example_payload()
        payload["questions"][1]["wrong_answers"][0]["value"] = 1.2
        self.assertEqual(
            self.messages(payload, "wrong_answers"),
            [
                "Common wrong answer 1.2 is within the tolerance of the correct answer, "
                "so students who give it are marked correct and never see its hint."
            ],
        )

    def test_wrong_answers_too_close_to_each_other(self):
        payload = example_payload()
        payload["questions"][1]["wrong_answers"][1]["value"] = 1.44
        self.assertEqual(
            self.messages(payload, "wrong_answers"),
            ["Common wrong answers 1.419 and 1.44 are too close to tell apart: an answer between them only gets the first hint."],
        )

    def test_wrong_answers_whose_ranges_overlap(self):
        # 0.08 apart with tolerance 0.05: neither is within the other's tolerance, but the ±0.05
        # ranges overlap between 1.449 and 1.469, so an answer there only gets the first hint.
        payload = example_payload()
        payload["questions"][1]["wrong_answers"][1]["value"] = 1.499
        self.assertEqual(len(self.messages(payload, "wrong_answers")), 1)

    def test_wrong_answers_just_far_enough_apart(self):
        payload = example_payload()
        payload["questions"][1]["wrong_answers"][1]["value"] = 1.53  # 0.111 apart: more than 2 × 0.05
        self.assertEqual(self.messages(payload, "wrong_answers"), [])

    def test_answer_leak_in_a_wrong_answer_hint(self):
        payload = example_payload()
        payload["questions"][1]["wrong_answers"][0]["feedback"] = "On Planet X it should be 1.179 s."
        self.assertEqual(
            self.messages(payload, "wrong_answers"),
            ["Question 2's answer 1.179 appears in Question 2's hint for common wrong answer 1."],
        )

    def test_put_returns_warnings_too(self):
        created = self.create()
        payload = self.payload_with_ids(created)
        payload["questions"][1]["tolerance"] = 0.5
        response = self.put(created["id"], payload)
        self.assertEqual(response.data["warnings"][0]["question"], 1)
