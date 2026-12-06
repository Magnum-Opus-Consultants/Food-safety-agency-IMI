from django.urls import path

from .conflicts import ConflictListView, ConflictSettleView
from .corrections import CorrectionApproveView, CorrectionListView, CorrectionRejectView, MyNotificationsView
from .manager import AlertAckView, ManagerAlertsView, ManagerTodayView, RecordLedgerView
from .vet import VetConfirmView, VetDecideView, VetDetentionsView
from .carviews import CarDueChangeView, CarPrintView, CarRegisterView, CarReviewView, CarWithdrawView
from .carcorrect import CarCorrectView
from .c015 import C015PrintView
from .vetcheck import VetCarsView, VetNcCheckView
from .views import MorningReportView, OpenDaysView, RecordStateView, SyncView
from .proddef import ProductionDefinitionView
from . import readmodel  # noqa: F401  (registers the read-model marks: late messages)

urlpatterns = [
    path("sync", SyncView.as_view(), name="sync"),
    path("open-days", OpenDaysView.as_view(), name="open-days"),
    # Production (spec 29 Nov 2026): the Production definition as data (form.read; phone pass or office session)
    path("production/definition", ProductionDefinitionView.as_view(), name="production-definition"),
    path("records/<str:record_id>/state", RecordStateView.as_view(), name="record-state"),
    path("records/<str:record_id>/morning-report", MorningReportView.as_view(), name="morning-report"),
    path("records/<str:record_id>/ledger", RecordLedgerView.as_view(), name="record-ledger"),
    path("manager/today", ManagerTodayView.as_view(), name="manager-today"),
    path("manager/alerts", ManagerAlertsView.as_view(), name="manager-alerts"),
    path("manager/conflicts", ConflictListView.as_view(), name="manager-conflicts"),
    path("manager/corrections", CorrectionListView.as_view(), name="manager-corrections"),
    path("manager/corrections/<str:request_id>/approve", CorrectionApproveView.as_view(), name="correction-approve"),
    path("manager/corrections/<str:request_id>/reject", CorrectionRejectView.as_view(), name="correction-reject"),
    path("me/notifications", MyNotificationsView.as_view(), name="my-notifications"),
    path("manager/conflicts/<str:case_id>/settle", ConflictSettleView.as_view(), name="conflict-settle"),
    path("manager/alerts/<str:alert_id>/ack", AlertAckView.as_view(), name="alert-ack"),
    # vet slice 2 (addendum 08 4.3, 4.4; R29): a signed-in vet of the abattoir, deny by default (permissions named in each view)
    path("vet/detentions", VetDetentionsView.as_view(), name="vet-detentions"),
    path("vet/records/<str:record_id>/decide", VetDecideView.as_view(), name="vet-decide"),
    path("vet/records/<str:record_id>/confirm", VetConfirmView.as_view(), name="vet-confirm"),
    # batch A part 1 (addendum 11 2.7): the CAR print and the register print (current wording only)
    path("records/<str:record_id>/cars/<str:nc_id>/print", CarPrintView.as_view(), name="car-print"),
    path("cars/register", CarRegisterView.as_view(), name="car-register"),
    # A6: withdrawal (RM or IMI manager) and due date change (ARM or RM) on the website
    path("records/<str:record_id>/cars/<str:nc_id>/withdraw", CarWithdrawView.as_view(), name="car-withdraw"),
    path("records/<str:record_id>/cars/<str:nc_id>/due-change", CarDueChangeView.as_view(), name="car-due-change"),
    # A8: the office review (accepted, returned) and close without reply
    path("records/<str:record_id>/cars/<str:nc_id>/review", CarReviewView.as_view(), name="car-review"),
    # batch A part 2, A9: the regional manager's 24-hour correction of the wording and the level
    path("records/<str:record_id>/cars/<str:nc_id>/correct", CarCorrectView.as_view(), name="car-correct"),
    # batch A part 2, A3b: the C015 Notifiable Disease Report print (managers in scope and the inspector of the abattoir)
    path("records/<str:record_id>/c015", C015PrintView.as_view(), name="c015-print"),
    # batch A part 2, A14: the vet's check on site on the vet's page (vet.nc_check, own abattoirs, signed in)
    path("vet/cars", VetCarsView.as_view(), name="vet-cars"),
    path("vet/records/<str:record_id>/cars/<str:nc_id>/check", VetNcCheckView.as_view(), name="vet-nc-check"),
]
