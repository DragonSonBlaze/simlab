"""All writes for the author API. The data comes from ChallengeWriteSerializer, already validated."""

from django.db import transaction

from .models import Challenge, Question

# Question columns copied from the validated payload. The serializer has already emptied
# the inactive answer type's fields, so copying all of them also clears stale keys.
QUESTION_FIELDS = [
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
]


def save_challenge(data, challenge=None, metadata=None):
    """Create (challenge=None) or update a challenge and its questions in one transaction.

    metadata: one dict per question, in payload order (from metadata.build_metadata), made before
    this transaction opens. None leaves each question's stored metadata as it is.
    Returns (challenge, question_ids) with the ids in payload order.
    """
    with transaction.atomic():  # any failure rolls back every write below
        if challenge is None:
            challenge = Challenge()
        challenge.simulation = data["simulation"]
        challenge.title = data["title"]
        challenge.statement = data["statement"]
        challenge.learning_goals = data["learning_goals"]
        challenge.status = Challenge.Status.READY  # set by the server, never by the client
        challenge.error = ""  # a hand-saved challenge has no generation error
        challenge.save()

        kept = []
        for order, q in enumerate(data["questions"]):
            # Update in place when the question already exists, so its students' attempts survive.
            # The lookup is scoped to this challenge: it can never reach another challenge's question.
            question = challenge.questions.get(id=q["id"]) if q.get("id") else Question(challenge=challenge)
            for field in QUESTION_FIELDS:
                setattr(question, field, q[field])
            question.order = order  # from list position, not from the client
            if metadata is not None:
                question.metadata = metadata[order]
            question.save()
            kept.append(question.id)

        # Questions removed in the editor. Their attempts go with them (CASCADE); the frontend asks first.
        challenge.questions.exclude(id__in=kept).delete()
        return challenge, kept
