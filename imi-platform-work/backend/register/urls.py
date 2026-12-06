"""Routes under /api/v1/office/ (register). Every view declares required_permission (core.access)."""
from django.urls import path

from .views import (CarDetailView, IndustryAnswerView, MorningCardView, RegisterAbattoirsView, RegisterAbattoirView, RegisterListView,
                    ReportExportView)

urlpatterns = [
    # the shared summary other tabs read (OFFICE-BUILD-CONTRACT.md: exactly this shape)
    path("register/abattoirs", RegisterAbattoirsView.as_view(), name="register-abattoirs"),
    # the Abattoirs tab: the list and one abattoir's page
    path("register/list", RegisterListView.as_view(), name="register-list"),
    path("register/abattoirs/<str:code>", RegisterAbattoirView.as_view(), name="register-abattoir"),
    # the Non-compliances detail (one CAR of the ledger) and the abattoir's own answer to its CAR (role industry)
    path("register/cars/<str:nc_id>", CarDetailView.as_view(), name="register-car"),
    path("register/records/<str:record_id>/cars/<str:nc_id>/answer", IndustryAnswerView.as_view(), name="register-car-answer"),
    # the Reports tab: the morning card and the staffing-gap, non-compliance and morning files
    path("register/reports/morning", MorningCardView.as_view(), name="register-morning"),
    path("register/reports/export", ReportExportView.as_view(), name="register-export"),
]
