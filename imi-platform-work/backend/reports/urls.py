from django.urls import path

from .views import ReportExportView, ReportJobFileView, ReportJobView, ReportOptionsView, ReportRunView

urlpatterns = [
    path("manager/reports/options", ReportOptionsView.as_view(), name="report-options"),
    path("manager/reports/run", ReportRunView.as_view(), name="report-run"),
    path("manager/reports/export", ReportExportView.as_view(), name="report-export"),
    path("manager/reports/jobs/<str:job_id>", ReportJobView.as_view(), name="report-job"),
    path("manager/reports/jobs/<str:job_id>/file", ReportJobFileView.as_view(), name="report-job-file"),
]
