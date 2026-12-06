"""Routes under /api/v1/office/ (evaluations). Every view declares required_permission (core.access)."""
from django.urls import path

from . import views

urlpatterns = [
    path("evaluations/summary", views.SummaryView.as_view()),
    path("evaluations/overview", views.OverviewView.as_view()),
    path("evaluations/forms", views.FormsView.as_view()),
    path("evaluations/people/<str:person_id>", views.PersonView.as_view()),
    path("evaluations/draft", views.DraftView.as_view()),
    path("evaluations/e/<str:eval_id>", views.EvaluationView.as_view()),
    path("evaluations/e/<str:eval_id>/act", views.ActView.as_view()),
    path("evaluations/e/<str:eval_id>/printed", views.PrintedView.as_view()),
]
