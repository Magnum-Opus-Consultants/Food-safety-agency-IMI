"""Routes under /api/v1/office/ (designations). Every view declares required_permission (core.access)."""
from django.urls import path

from . import views

urlpatterns = [
    path("designations/staffing", views.StaffingView.as_view()),
    path("designations/people", views.PeopleView.as_view()),
    path("designations/access", views.AccessView.as_view()),
    path("designations/contacts", views.ContactView.as_view()),
    path("designations/<str:designation_id>", views.FileView.as_view()),
    path("designations/<str:designation_id>/documents", views.DocumentView.as_view()),
    path("designations/<str:designation_id>/documents/remove", views.DocumentRemoveView.as_view()),
    path("designations/<str:designation_id>/submit", views.SubmitView.as_view()),
    path("designations/<str:designation_id>/received", views.ReceivedView.as_view()),
    path("designations/<str:designation_id>/remind", views.RemindView.as_view()),
    path("designations/<str:designation_id>/copy", views.CopyView.as_view()),
]
