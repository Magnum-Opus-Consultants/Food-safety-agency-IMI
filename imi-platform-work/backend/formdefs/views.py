"""GET /api/v1/forms/<code>/versions/<n> and /current: the form as data. Published (or retired) versions only."""
from django.http import Http404
from rest_framework.response import Response
from rest_framework.views import APIView

from .loader import current_version, version_as_data
from .models import FormVersion


class FormVersionView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "form.read"

    def get(self, request, form_code, version_no):
        v = FormVersion.objects.filter(form_id=form_code, version_no=version_no, state__in=["published", "retired"]).first()
        if v is None:
            raise Http404
        # A published version never changes (the database refuses), so the phone may keep it.
        return Response(version_as_data(v), headers={"Cache-Control": "private, max-age=31536000, immutable"})


class FormCurrentView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "form.read"

    def get(self, request, form_code):
        v = current_version(form_code)
        if v is None:
            raise Http404
        return Response(version_as_data(v), headers={"Cache-Control": "no-store"})
