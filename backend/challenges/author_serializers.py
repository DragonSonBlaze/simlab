"""Serializers for the author API.

Write serializers only validate: authoring.save_challenge does the writing. Every field is listed
explicitly, so a client can never set status, error, source_* or a question's challenge.
Error wording follows frontend/src/authoring/validate.js where the same rule exists there.
"""

import math

from django.conf import settings
from rest_framework import serializers

from .models import Challenge, Question, Simulation

MAX_QUESTIONS = 50
MAX_GOALS = 20
MAX_SETUP_KEYS = 20
MAX_CHOICES = 10
MAX_REFERENCES = 10
MAX_WRONG_ANSWERS = 10


def is_number(value):
    # bool is a subclass of int in Python, so True would otherwise pass as 1.
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def is_blank(value):
    return not isinstance(value, str) or not value.strip()


def error(field, message):
    # Keyed by field so DRF nests it under the right question: {"questions": [{}, {"answer": [...]}]}.
    return serializers.ValidationError({field: [message]})


# --- One function per answer type. Each returns ALL key fields: the active ones cleaned,
# --- the inactive ones empty, so switching a question's type never leaves a stale key behind.

EMPTY_KEY = {
    "answer": None,
    "tolerance": None,
    "unit": "",
    "choices": [],
    "choice_feedback": [],
    "rubric": "",
    "wrong_answers": [],
    "symbols": [],
}


def numeric_key(attrs):
    answer, tolerance, unit = attrs.get("answer"), attrs.get("tolerance"), attrs.get("unit") or ""
    if answer is None:
        raise error("answer", "Enter the correct value.")
    if not is_number(answer):
        raise error("answer", "The correct value must be a number.")
    if tolerance is None:
        raise error("tolerance", "Enter a tolerance.")
    if not is_number(tolerance):
        raise error("tolerance", "The tolerance must be a number.")
    if tolerance <= 0:
        raise error("tolerance", "The tolerance must be greater than 0.")
    if not isinstance(unit, str):
        raise error("unit", "The unit must be text, e.g. s, m or V.")
    if len(unit.strip()) > 50:
        raise error("unit", "The unit is too long (max 50 characters).")
    return {
        **EMPTY_KEY,
        "answer": answer,
        "tolerance": float(tolerance),
        "unit": unit.strip(),
        "wrong_answers": wrong_answer_rows(attrs.get("wrong_answers")),
    }


def wrong_answer_rows(rows):
    """Common wrong answers: [{"value": number, "feedback": hint}], optional, at most 10."""
    if rows is None:
        return []
    if not isinstance(rows, list):
        raise error("wrong_answers", "Common wrong answers must be a list.")
    if len(rows) > MAX_WRONG_ANSWERS:
        raise error("wrong_answers", f"At most {MAX_WRONG_ANSWERS} common wrong answers.")
    cleaned = []
    for row in rows:
        row = row if isinstance(row, dict) else {}
        value, feedback = row.get("value"), row.get("feedback")
        if not is_number(value):
            raise error("wrong_answers", "Each common wrong answer needs a number.")
        if is_blank(feedback):
            raise error("wrong_answers", "Write a hint for each common wrong answer.")
        if len(feedback.strip()) > 1000:
            raise error("wrong_answers", "A hint is too long (max 1,000 characters).")
        # Only the two known keys are kept, so nothing else the client sends gets stored.
        cleaned.append({"value": value, "feedback": feedback.strip()})
    return cleaned


def choice_key(attrs):
    choices, answer, feedback = attrs.get("choices"), attrs.get("answer"), attrs.get("choice_feedback")
    if not isinstance(choices, list) or len(choices) < 2:
        raise error("choices", "Add at least 2 options.")
    if len(choices) > MAX_CHOICES:
        raise error("choices", f"At most {MAX_CHOICES} options.")
    seen = set()
    for text in choices:
        if is_blank(text):
            raise error("choices", "Write every option's text, or remove the option.")
        if len(text.strip()) > 1000:
            raise error("choices", "An option is too long (max 1,000 characters).")
        if text.strip().lower() in seen:
            raise error("choices", "Two options have the same text (ignoring case).")
        seen.add(text.strip().lower())
    if not isinstance(answer, int) or isinstance(answer, bool) or not 0 <= answer < len(choices):
        raise error("answer", "Mark the correct option.")
    if not isinstance(feedback, list) or len(feedback) != len(choices):
        raise error("choice_feedback", "Give one feedback text per option (blank is allowed).")
    if any(not isinstance(text, str) or len(text.strip()) > 1000 for text in feedback):
        raise error("choice_feedback", "Feedback must be text of at most 1,000 characters.")
    return {
        **EMPTY_KEY,
        "answer": answer,
        "choices": [text.strip() for text in choices],
        "choice_feedback": [text.strip() for text in feedback],
    }


def text_key(attrs):
    references, rubric = attrs.get("answer"), attrs.get("rubric")
    if not isinstance(references, list) or not references or is_blank(references[0]):
        raise error("answer", "Write the model answer (the first reference answer).")
    if len(references) > MAX_REFERENCES:
        raise error("answer", f"At most {MAX_REFERENCES} reference answers.")
    if any(not isinstance(text, str) or len(text) > 5000 for text in references):
        raise error("answer", "Each reference answer must be text of at most 5,000 characters.")
    if not isinstance(rubric, str) or len(rubric) > 5000:
        raise error("rubric", "The rubric must be text of at most 5,000 characters.")
    # One criterion per line; blank lines carry nothing, so they are dropped.
    criteria = [line.strip() for line in rubric.splitlines() if line.strip()]
    if not criteria:
        raise error("rubric", "Add at least one rubric criterion.")
    return {
        **EMPTY_KEY,
        "answer": [text.strip() for text in references if text.strip()],
        "rubric": "\n".join(criteria),
    }


MAX_SYMBOLS = 10


def algebra_key(attrs):
    """A LaTeX reference expression and the symbols an answer may use; the key must read with them."""
    from .grading.algebra.parse import Unreadable, read, symbol_name

    latex, symbols = attrs.get("answer"), attrs.get("symbols")
    if symbols is None:
        symbols = []
    if not isinstance(symbols, list) or len(symbols) > MAX_SYMBOLS:
        raise error("symbols", f"List the symbols as a list of at most {MAX_SYMBOLS}.")
    symbols = [s.strip() if isinstance(s, str) else s for s in symbols]
    names = [symbol_name(s) if isinstance(s, str) else None for s in symbols]
    if any(name is None for name in names):
        raise error("symbols", "Each symbol must be one LaTeX symbol, like L, g, \\theta or m_1.")
    if len(set(names)) != len(names):
        raise error("symbols", "A symbol is listed twice.")
    if latex is None or (isinstance(latex, str) and not latex.strip()):
        # Empty: the AI derives the key on Save (metadata/algebra.py), from two blind calls that must agree.
        # Only when the AI check is on, and the symbols say what the answer may use.
        if settings.LLM_METADATA_ON_SAVE and symbols:
            return {**EMPTY_KEY, "answer": "", "symbols": symbols}
        raise error("answer", "Write the reference answer in LaTeX.")
    if not isinstance(latex, str):
        raise error("answer", "Write the reference answer in LaTeX.")
    try:
        read(latex, set(names))
    except Unreadable as problem:
        if problem.code == "unknown_symbols":
            raise error("answer", f"The reference answer uses {', '.join(problem.detail['unknown'])}: add it to the symbols.")
        raise error("answer", "The reference answer couldn't be read as LaTeX, or is too long to check.")
    return {**EMPTY_KEY, "answer": latex.strip(), "symbols": symbols}


ANSWER_KEYS = {"numeric": numeric_key, "choice": choice_key, "text": text_key, "algebra": algebra_key}


class QuestionWriteSerializer(serializers.Serializer):
    # `order` is not a field: it comes from the question's position in the list.
    id = serializers.IntegerField(required=False, min_value=1)
    kind = serializers.ChoiceField(choices=Question.Kind.choices, allow_blank=True, required=False, default="")
    answer_type = serializers.ChoiceField(choices=Question.AnswerType.choices)
    prompt = serializers.CharField(
        max_length=5000, error_messages={"blank": "Write the question's prompt.", "required": "Write the question's prompt."}
    )
    setup_instructions = serializers.CharField(
        max_length=5000,
        error_messages={
            "blank": "Write the set-up steps. PhET students can only follow the written steps.",
            "required": "Write the set-up steps. PhET students can only follow the written steps.",
        },
    )
    sim_setup = serializers.JSONField(required=False, default=dict)
    measured_with = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")
    # The answer-key fields arrive raw: only the active answer type's ones are checked, in validate().
    answer = serializers.JSONField(required=False, allow_null=True)
    tolerance = serializers.JSONField(required=False, allow_null=True)
    unit = serializers.JSONField(required=False, allow_null=True)
    choices = serializers.JSONField(required=False, allow_null=True)
    choice_feedback = serializers.JSONField(required=False, allow_null=True)
    rubric = serializers.JSONField(required=False, allow_null=True)
    wrong_answers = serializers.JSONField(required=False, allow_null=True)
    symbols = serializers.JSONField(required=False, allow_null=True)
    # Write-only: the author ticked "I've checked this AI-written key". Stored in the metadata, not a column.
    ai_key_confirmed = serializers.BooleanField(required=False, default=False)

    def validate_sim_setup(self, setup):
        # Flat {control name: number or text}: it's sent straight to a generated sim's set_params.
        if not isinstance(setup, dict):
            raise serializers.ValidationError("The set-up must be an object of control: value pairs.")
        if len(setup) > MAX_SETUP_KEYS:
            raise serializers.ValidationError(f"At most {MAX_SETUP_KEYS} set-up values.")
        cleaned = {}
        for key, value in setup.items():
            if not key.strip() or len(key) > 50:
                raise serializers.ValidationError("Each control name must be 1 to 50 characters.")
            if is_number(value):
                cleaned[key] = value
            elif isinstance(value, str) and value.strip() and len(value.strip()) <= 200:
                cleaned[key] = value.strip()
            else:
                raise serializers.ValidationError(f"{key} needs a number or a text value of at most 200 characters.")
        return cleaned

    def validate(self, attrs):
        key = ANSWER_KEYS[attrs["answer_type"]](attrs)
        return {**attrs, **key}


class ChallengeWriteSerializer(serializers.Serializer):
    """POST and PUT payload. Pass context={"challenge": challenge} on PUT so question ids are checked."""

    simulation = serializers.PrimaryKeyRelatedField(
        queryset=Simulation.objects.all(),
        error_messages={
            "required": "Pick a simulation.",
            "null": "Pick a simulation.",
            "does_not_exist": "That simulation doesn't exist.",
        },
    )
    title = serializers.CharField(
        max_length=255,
        error_messages={
            "blank": "Give the challenge a title.",
            "required": "Give the challenge a title.",
            "max_length": "The title is too long (max 255 characters).",
        },
    )
    statement = serializers.CharField(
        max_length=10000,
        error_messages={"blank": "Write the challenge statement.", "required": "Write the challenge statement."},
    )
    learning_goals = serializers.ListField(
        child=serializers.CharField(max_length=1000, allow_blank=True), max_length=MAX_GOALS
    )
    questions = QuestionWriteSerializer(many=True)

    def validate_learning_goals(self, goals):
        goals = [goal for goal in goals if goal.strip()]
        if not goals:
            raise serializers.ValidationError("Add at least one learning goal.")
        return goals

    def validate_questions(self, questions):
        if not questions:
            raise serializers.ValidationError("Add at least one question.")
        if len(questions) > MAX_QUESTIONS:
            raise serializers.ValidationError(f"At most {MAX_QUESTIONS} questions.")
        self.check_question_ids(questions)
        return questions

    def check_question_ids(self, questions):
        # Ownership: an id may only point at a question of THIS challenge (none on create),
        # so one challenge can never overwrite another's questions.
        challenge = self.context.get("challenge")
        own_ids = set(challenge.questions.values_list("id", flat=True)) if challenge else set()
        errors, seen, failed = [], set(), False
        for q in questions:
            qid = q.get("id")
            message = None
            if qid is not None and qid not in own_ids:
                message = f"Question {qid} doesn't belong to this challenge."
            elif qid is not None and qid in seen:
                message = f"Question {qid} appears twice."
            seen.add(qid)
            errors.append({"id": [message]} if message else {})
            failed = failed or bool(message)
        if failed:
            # A list lined up with the questions, like DRF's own nested errors.
            raise serializers.ValidationError(errors)


# --- Read serializers (author only: these include the answer keys) ---


class AuthorQuestionSerializer(serializers.ModelSerializer):
    attempt_count = serializers.IntegerField(read_only=True)  # from annotate() in the view
    metadata = serializers.JSONField(read_only=True)

    class Meta:
        model = Question
        fields = [
            "id",
            "order",
            "kind",
            "prompt",
            "setup_instructions",
            "sim_setup",
            "answer_type",
            "answer",
            "tolerance",
            "unit",
            "choices",
            "choice_feedback",
            "rubric",
            "measured_with",
            "wrong_answers",
            "symbols",
            "metadata",  # read-only: made by the server on Save. The write serializer has no such field.
            "attempt_count",
        ]


class AuthorChallengeSerializer(serializers.ModelSerializer):
    questions = AuthorQuestionSerializer(many=True, read_only=True)

    class Meta:
        model = Challenge
        fields = ["id", "simulation", "title", "statement", "learning_goals", "status", "questions"]


class AuthorChallengeSummarySerializer(serializers.ModelSerializer):
    simulation_title = serializers.CharField(source="simulation.title", default=None, read_only=True)
    question_count = serializers.IntegerField(read_only=True)  # from annotate() in the view
    attempt_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Challenge
        fields = [
            "id",
            "title",
            "status",
            "simulation",
            "simulation_title",
            "question_count",
            "attempt_count",
            "created_at",
            "updated_at",
        ]
