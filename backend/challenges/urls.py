from django.urls import include, path

from .add_challenge_views import AuthorChallengeDetailView, AuthorChallengeListView
from .eval_views import EvalRunDetailView, EvalRunListView, LlmUsageView
from .review_views import ReviewDetailView, ReviewListView
from .stats_views import ChallengeStatsView
from .views import (
    AttemptCreateView,
    ChallengeDetailView,
    ChallengeListView,
    SimulationDetailView,
    SimulationEventCreateView,
    SimulationListView,
)

urlpatterns = [
    path("simulations/", SimulationListView.as_view()),
    path("simulations/<int:pk>/", SimulationDetailView.as_view()),
    path("challenges/", ChallengeListView.as_view()),
    path("challenges/<int:pk>/", ChallengeDetailView.as_view()),
    path("questions/<int:pk>/attempts/", AttemptCreateView.as_view()),
    path("simulations/<int:pk>/events/", SimulationEventCreateView.as_view()),
    # Author API (answer keys included): see add_challenge_views.py
    path("author/challenges/", AuthorChallengeListView.as_view()),
    path("author/challenges/<int:pk>/", AuthorChallengeDetailView.as_view()),
    path("author/challenges/<int:pk>/stats/", ChallengeStatsView.as_view()),  # per-question results
    # The teacher's review list: attempts the guardrails marked (see review_views.py)
    path("author/review/", ReviewListView.as_view()),
    path("author/review/<int:pk>/", ReviewDetailView.as_view()),
    # Read-only eval API for the Evaluation page: see eval_views.py
    path("evals/runs/", EvalRunListView.as_view()),
    path("evals/runs/<int:pk>/", EvalRunDetailView.as_view()),
    path("llm-usage/", LlmUsageView.as_view()),
    path("author/", include("challenges.generator.urls")),  # level (b): POST author/generate/
]
