"""Item 1 serves one thing: GET /api/healthz."""
import datetime

from django.db import connection
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .version import VERSION


def database_is_up(conn=None):
    """True only if the database answers a trivial question (connect timeout is 2 seconds)."""
    own = conn is not None            # a connection handed in for the check is closed afterwards; Django's shared one is NOT
    conn = conn or connection           # (item 15 sweep: closing the shared one broke whatever else was using it)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        return True
    except Exception:  # never let a database error text reach the caller
        return False
    finally:
        if own:
            try:
                conn.close()
            except Exception:
                pass


class Healthz(APIView):
    permission_classes = [AllowAny]  # the one open door; every other view is signed-in only by default
    authentication_classes = []
    http_method_names = ["get", "options"]

    def get(self, request):
        up = database_is_up()
        body = {"ok": up, "db": up, "version": VERSION,
                "time": timezone.now().astimezone(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")}
        return Response(body, status=200 if up else 503, headers={"Cache-Control": "no-store"})


class Readyz(APIView):
    """For the outside monitor: the database answers AND the mail helper's last heartbeat is under 2 minutes old.
    No data in the answer."""
    permission_classes = [AllowAny]   # an open door: listed in core.access.OPEN_ROUTES
    authentication_classes = []
    http_method_names = ["get", "options"]

    def get(self, request):
        ok = False
        try:
            from alerts.models import MailerHeartbeat
            hb = MailerHeartbeat.objects.filter(id=1).first()
            ok = hb is not None and (timezone.now() - hb.beat_at) < datetime.timedelta(minutes=2)
        except Exception:
            ok = False
        return Response({"ready": ok}, status=200 if ok else 503, headers={"Cache-Control": "no-store"})
