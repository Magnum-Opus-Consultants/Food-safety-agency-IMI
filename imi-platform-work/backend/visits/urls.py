"""Routes under /api/v1/office/ (visits). Every view declares required_permission (core.access)."""
from django.urls import path

from . import views

urlpatterns = [
    path("visits/plan", views.PlanView.as_view()),
    path("visits/plan/remove", views.PlanRemoveView.as_view()),
    path("visits/plan/restore", views.PlanRestoreView.as_view()),
    path("visits/duty", views.DutyView.as_view()),
    path("visits/start", views.StartView.as_view()),
    path("visits/staffing-finding", views.StaffingFindingView.as_view()),
    path("visits/<str:vid>", views.VisitView.as_view()),
    path("visits/<str:vid>/save", views.SaveView.as_view()),
    path("visits/<str:vid>/sign", views.SignView.as_view()),
    path("visits/<str:vid>/submit", views.SubmitView.as_view()),
    path("visits/<str:vid>/discard", views.DiscardView.as_view()),
    path("visits/<str:vid>/request-change", views.RequestChangeView.as_view()),
    path("visits/<str:vid>/approve-change", views.ApproveChangeView.as_view()),
]
