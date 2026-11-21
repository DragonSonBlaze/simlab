from django.contrib import admin

from .models import Attempt, Challenge, EvalResult, EvalRun, LLMCall, Question, Simulation, SimulationEvent


class QuestionInline(admin.TabularInline):
    model = Question
    extra = 0


@admin.register(Challenge)
class ChallengeAdmin(admin.ModelAdmin):
    list_display = ["id", "title", "status", "created_at"]
    list_filter = ["status"]
    inlines = [QuestionInline]


@admin.register(Simulation)
class SimulationAdmin(admin.ModelAdmin):
    list_display = ["id", "kind", "title", "updated_at"]
    list_filter = ["kind"]


@admin.register(Attempt)
class AttemptAdmin(admin.ModelAdmin):
    list_display = ["id", "question", "is_correct", "score", "created_at"]


@admin.register(SimulationEvent)
class SimulationEventAdmin(admin.ModelAdmin):
    list_display = ["id", "simulation", "question", "kind", "created_at"]
    list_filter = ["kind"]


@admin.register(LLMCall)
class LLMCallAdmin(admin.ModelAdmin):
    list_display = ["id", "challenge", "stage", "model", "input_tokens", "output_tokens", "latency_ms", "ok", "created_at"]
    list_filter = ["stage", "model", "ok"]


class EvalResultInline(admin.TabularInline):
    model = EvalResult
    extra = 0


@admin.register(EvalRun)
class EvalRunAdmin(admin.ModelAdmin):
    list_display = ["id", "task", "label", "passed", "total", "score", "created_at"]
    list_filter = ["task"]
    inlines = [EvalResultInline]
