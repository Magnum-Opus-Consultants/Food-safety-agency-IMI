"""Routes under /api/v1/office/ (officeviews). Every view declares required_permission (core.access)."""
from django.urls import path

from .views import DailyView, MorningView, SchedulesView, StaffActionView

urlpatterns = [
    path("views/morning", MorningView.as_view(), name="officeviews-morning"),
    path("views/daily", DailyView.as_view(), name="officeviews-daily"),
    path("views/schedules", SchedulesView.as_view(), name="officeviews-schedules"),
    path("views/staff-action", StaffActionView.as_view(), name="officeviews-staff-action"),
]
