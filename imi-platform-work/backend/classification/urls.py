"""Routes under /api/v1/office/ (classification). Every view declares required_permission (core.access)."""
from django.urls import path

from .views import ApsNewView, ClassificationNewView, OverviewView

urlpatterns = [
    path("classification/overview", OverviewView.as_view(), name="classification-overview"),
    path("classification/returns/new", ClassificationNewView.as_view(), name="classification-return-new"),
    path("classification/aps/new", ApsNewView.as_view(), name="classification-aps-new"),
]
