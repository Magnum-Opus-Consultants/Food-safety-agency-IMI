from django.urls import path

from .views import FormCurrentView, FormVersionView

urlpatterns = [
    path("forms/<str:form_code>/versions/<int:version_no>", FormVersionView.as_view(), name="form-version"),
    path("forms/<str:form_code>/current", FormCurrentView.as_view(), name="form-current"),
]
