from django.urls import include, path

urlpatterns = [
    path("api/", include("core.urls")),
    path("api/v1/", include("people.urls")),
    path("api/v1/", include("formdefs.urls")),
    path("api/v1/", include("ledger.urls")),
    path("api/v1/", include("reports.urls")),
    path("api/v1/office/", include("register.urls")),
    path("api/v1/office/", include("designations.urls")),
    path("api/v1/office/", include("visits.urls")),
    path("api/v1/office/", include("evaluations.urls")),
    path("api/v1/office/", include("has.urls")),
    path("api/v1/office/", include("classification.urls")),
    path("api/v1/office/", include("officecontent.urls")),
    path("api/v1/office/", include("officeviews.urls")),
]
