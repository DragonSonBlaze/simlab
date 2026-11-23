import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-secret-key")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "challenges",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "simlab.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "simlab.wsgi.application"

if os.environ.get("POSTGRES_HOST"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "HOST": os.environ["POSTGRES_HOST"],
            "PORT": os.environ.get("POSTGRES_PORT", "5432"),
            "NAME": os.environ.get("POSTGRES_DB", "simlab"),
            "USER": os.environ.get("POSTGRES_USER", "simlab"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "simlab"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("CORS_ALLOWED_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    # No throttling by default; the author views opt in with ScopedRateThrottle and scope "author".
    "DEFAULT_THROTTLE_CLASSES": [],
    "DEFAULT_THROTTLE_RATES": {"author": "120/min"},
}

# --- LLM (challenges/llm.py). The OpenAI SDK reads OPENAI_API_KEY from the environment (.env above).
LLM_DEADLINE_S = 10  # one deadline for a whole complete_json() call, retry included
LLM_MODEL_SETTINGS = {  # reasoning models reject temperature
    "gpt-4.1-mini": {"temperature": 0},
    "gpt-5.4-mini": {"reasoning": {"effort": "low"}},
    "gpt-5.5": {"reasoning": {"effort": "low"}},
}
LLM_STAGES = {
    "grade_text": {"model": "gpt-5.4-mini", "prompt": "prompts/grade_text_v1", "max_output_tokens": 2000},
    "judge_feedback": {"model": "gpt-5.5", "prompt": "evals/judges/feedback_v1.md", "max_output_tokens": 2000},
    # A prompt folder: its NN_*.md files are joined in order (llm.load_prompt). 25 s because the
    # model answers the question and writes text for every option, and the author is waiting, not a student.
    "metadata_choice": {
        "model": "gpt-5.4-mini",
        "prompt": "prompts/metadata_choice_v1",
        "max_output_tokens": 3000,
        "deadline_s": 25,
    },
}
# A written-answer question: grading notes and a hint per rubric point, and known misconceptions.
LLM_STAGES["metadata_text"] = {
    "model": "gpt-5.4-mini",
    "prompt": "prompts/metadata_text_v1",
    "max_output_tokens": 3000,
    "deadline_s": 25,
}
# An algebra question: a blind reference solution, likely wrong answers, and a key when the author gave none.
# gpt-5.4-mini at low effort, like every stage. gpt-5.5 (medium effort) was measured on the algebra evals
# (runs 12-16): no more accurate, and 17-37 s per call against about 4 s. A stage may still add its own
# "model_settings", merged over LLM_MODEL_SETTINGS for that stage only (llm.model_settings_for).
LLM_STAGES["metadata_algebra"] = {
    "model": "gpt-5.4-mini",
    "prompt": "prompts/metadata_algebra_v2",  # run 18: 10/10, both calls right 10/10 (v1 on mini: 10/10, 9/10)
    "max_output_tokens": 3000,
    "deadline_s": 25,
}
# Level (b), the evaluator (challenges/generator/solve.py and audit.py; level-b/EVALUATE_CALL.md): pass A solves every
# candidate question blind, pass B audits the chosen ones with the answer in front of it. Both gpt-5.4-mini at low
# effort (LLM_MODEL_SETTINGS), like every stage.
LLM_STAGES["evaluate_solve"] = {"model": "gpt-5.4-mini", "prompt": "prompts/solve_blind_v1", "max_output_tokens": 6000, "deadline_s": 60}
LLM_STAGES["evaluate_audit"] = {"model": "gpt-5.4-mini", "prompt": "prompts/audit_challenge_v1", "max_output_tokens": 10000, "deadline_s": 90}
# Level (b), call 1 (challenges/generator/generate.py): writes the activity. Reasoning off so that temperature 0.7 is
# accepted (it is rejected unless effort is none); the override applies to this stage only (llm.model_settings_for).
LLM_STAGES["generate_challenge"] = {
    "model": "gpt-5.4-mini",
    "prompt": "prompts/generate_challenge_v1",
    "max_output_tokens": 12000,
    "deadline_s": 120,
    "model_settings": {"reasoning": {"effort": "none"}, "temperature": 0.7},
}
# What code does with the evaluator's grades (EVALUATE_CALL §5-§6). Recorded with every run.
# Max, 2026-11-22: decided, not tuned (level-b/DECISIONS.md D.1)
GENERATOR_EVALUATOR = {
    "drop_below": 2.5,
    "strong_from": 7.5,
    "weak_cap": 6,
    "disagreed_key_right_cap": 6,
    "sided_with_blind_cap": 2,
    "couldnt_compare_cap": 5,
    "pair_caps_builds_at": 4,
    "max_empty_slot_share": 0.5,
}
# Feedback on a wrong algebra answer that no mistake module names (grading/algebra/explain.py). SymPy has
# already decided it's wrong; the model only words code's findings. LLM_ALGEBRA_FEEDBACK = False: no call.
LLM_STAGES["grade_algebra"] = {"model": "gpt-5.4-mini", "prompt": "prompts/grade_algebra_v1", "max_output_tokens": 800}
LLM_ALGEBRA_FEEDBACK = True
# Question metadata is made by the LLM when the author saves (challenges/metadata/). LLM_METADATA_ON_SAVE=0
# in the environment turns it off. Always off under `manage.py test`, so no test can reach OpenAI by accident.
RUNNING_TESTS = sys.argv[1:2] == ["test"]
LLM_METADATA_ON_SAVE = os.environ.get("LLM_METADATA_ON_SAVE", "1") == "1" and not RUNNING_TESTS
# USD per million tokens. OpenAI pricing page, standard tier, checked 2026-11-22 (developers.openai.com/api/docs/pricing)
LLM_PRICES_PER_1M = {
    "gpt-5.4-mini": {"input": 0.75, "output": 4.50},  # standard tier
    "gpt-4.1-mini": {"input": 0.40, "output": 1.60},  # standard tier; used in the model comparison
    "gpt-5.5": {"input": 5.00, "output": 30.00},  # standard tier, under 272K input tokens; the judge, and the algebra comparison runs
    "omni-moderation-latest": {"input": 0, "output": 0},  # the moderation check is free
}
# The moderation check (llm.moderate, used by guardrails/): one request per graded answer or per metadata call.
LLM_MODERATION_MODEL = "omni-moderation-latest"
LLM_MODERATION_DEADLINE_S = 5
