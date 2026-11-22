from django.core.validators import FileExtensionValidator
from django.db import models


class Simulation(models.Model):
    class Kind(models.TextChoices):
        PHET = "phet"
        GENERATED = "generated"

    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.GENERATED)
    title = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    embed_path = models.CharField(max_length=500, blank=True)
    html = models.TextField(blank=True)
    parameters = models.JSONField(default=list, blank=True)
    readouts = models.JSONField(default=list, blank=True)
    tools = models.JSONField(default=list, blank=True)
    physics_model = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title or f"Simulation {self.pk}"


class Challenge(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending"
        GENERATING = "generating"
        READY = "ready"
        FAILED = "failed"

    title = models.CharField(max_length=255, blank=True)
    simulation = models.ForeignKey(
        Simulation, related_name="challenges", null=True, blank=True, on_delete=models.SET_NULL
    )
    source_pdf = models.FileField(
        upload_to="challenge_pdfs/",
        blank=True,
        validators=[FileExtensionValidator(["pdf"])],
    )
    source_text = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    error = models.TextField(blank=True)
    statement = models.TextField(blank=True)
    learning_goals = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title or f"Challenge {self.pk}"


class Question(models.Model):
    class Kind(models.TextChoices):
        PREDICT = "predict"
        EXPERIMENT = "experiment"
        MEASURE = "measure"
        EXPLAIN = "explain"

    class AnswerType(models.TextChoices):
        NUMERIC = "numeric"  # frozen: works and is tested, but new questions use algebra instead
        CHOICE = "choice"
        TEXT = "text"
        ALGEBRA = "algebra"  # a LaTeX expression, checked by SymPy (grading/algebra/)

    challenge = models.ForeignKey(Challenge, related_name="questions", on_delete=models.CASCADE)
    order = models.PositiveIntegerField(default=0)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.EXPLAIN)
    prompt = models.TextField()
    setup_instructions = models.TextField(blank=True)
    sim_setup = models.JSONField(default=dict, blank=True)
    answer_type = models.CharField(max_length=20, choices=AnswerType.choices, default=AnswerType.TEXT)
    choices = models.JSONField(default=list, blank=True)
    answer = models.JSONField(null=True, blank=True)
    tolerance = models.FloatField(null=True, blank=True)
    unit = models.CharField(max_length=50, blank=True)
    rubric = models.TextField(blank=True)
    # Same length as choices: the feedback a student sees after picking each option.
    choice_feedback = models.JSONField(default=list, blank=True)
    # Optional: the `name` of the tool or readout on the sim card used to measure the answer.
    measured_with = models.CharField(max_length=50, blank=True)
    # Numeric only: wrong answers the author expects, [{"value": number, "feedback": hint}],
    # e.g. using g = 10 instead of 9.8. A student who gives one of these values sees its hint.
    wrong_answers = models.JSONField(default=list, blank=True)
    # Algebra only: the symbols an answer may use, in LaTeX (["L", "T"]). Students see them; [] otherwise.
    symbols = models.JSONField(default=list, blank=True)
    # Made by the LLM on Save (challenges/metadata/); the author sees it, students never do. {} = none.
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.challenge_id} Q{self.order}"


class Attempt(models.Model):
    question = models.ForeignKey(Question, related_name="attempts", on_delete=models.CASCADE)
    response = models.JSONField(null=True)
    sim_state = models.JSONField(default=dict, blank=True)
    is_correct = models.BooleanField(default=False)
    # Why a teacher should look at this attempt (guardrails.REVIEW_LABELS); [] = nothing to review.
    # Never sent to students. reviewed_at is set when the teacher marks it reviewed.
    review_reasons = models.JSONField(default=list, blank=True)
    # The injection screen's phrases found in the response (guardrails/injection.py), for the teacher.
    injection_signals = models.JSONField(default=list, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    # None = not graded (no usable key, not an answer, or grading not built yet); 0 = graded wrong.
    score = models.FloatField(null=True, blank=True, default=None)
    feedback = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class SimulationEvent(models.Model):
    class Kind(models.TextChoices):
        PARAMS_CHANGED = "params_changed"
        SETUP_APPLIED = "setup_applied"

    simulation = models.ForeignKey(Simulation, related_name="events", on_delete=models.CASCADE)
    question = models.ForeignKey(Question, related_name="sim_events", null=True, blank=True, on_delete=models.SET_NULL)
    kind = models.CharField(max_length=30, choices=Kind.choices)
    params = models.JSONField(default=dict, blank=True)
    readouts = models.JSONField(default=dict, blank=True)
    sim_time = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class EvalRun(models.Model):
    task = models.CharField(max_length=100)
    label = models.CharField(max_length=255, blank=True)
    config = models.JSONField(default=dict, blank=True)
    total = models.IntegerField(default=0)
    passed = models.IntegerField(default=0)
    score = models.FloatField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class EvalResult(models.Model):
    run = models.ForeignKey(EvalRun, related_name="results", on_delete=models.CASCADE)
    case = models.CharField(max_length=255)
    input = models.JSONField(default=dict, blank=True)
    expected = models.JSONField(null=True, blank=True)
    output = models.JSONField(null=True, blank=True)
    passed = models.BooleanField(default=False)
    score = models.FloatField(null=True, blank=True)
    feedback = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class LLMCall(models.Model):
    challenge = models.ForeignKey(
        Challenge, related_name="llm_calls", null=True, blank=True, on_delete=models.SET_NULL
    )
    eval_run = models.ForeignKey(
        EvalRun, related_name="llm_calls", null=True, blank=True, on_delete=models.SET_NULL
    )
    stage = models.CharField(max_length=100)
    model = models.CharField(max_length=100)
    input_tokens = models.IntegerField(default=0)
    output_tokens = models.IntegerField(default=0)
    latency_ms = models.IntegerField(default=0)
    ok = models.BooleanField(default=False)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
