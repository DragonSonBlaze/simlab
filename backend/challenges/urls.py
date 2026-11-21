from django.urls import path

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
]
