"""Routes under /api/v1/office/ (has). Every view declares required_permission (core.access)."""
from django.urls import path

from .views import AuditNewView, AuditWithdrawView, HistoryView, LatestView, OverviewView

urlpatterns = [
    path("has/latest", LatestView.as_view(), name="has-latest"),                     # the shared route of the office build contract
    path("has/overview", OverviewView.as_view(), name="has-overview"),
    path("has/abattoirs/<str:code>/audits", HistoryView.as_view(), name="has-history"),
    path("has/audits/new", AuditNewView.as_view(), name="has-audit-new"),
    path("has/audits/<str:audit_id>/withdraw", AuditWithdrawView.as_view(), name="has-audit-withdraw"),
]
