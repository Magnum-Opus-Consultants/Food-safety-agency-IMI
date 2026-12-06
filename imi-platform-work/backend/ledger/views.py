"""The ledger routes: POST /api/v1/sync and GET /api/v1/records/<id>/state."""
import datetime
import logging
import uuid

from django.db import OperationalError

from django.http import Http404
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from people.models import Device
from people.scope import abattoirs_in_scope, in_scope, permissions_of

from .models import DailyRecord
from .state import record_state
from .sync import SA, CallError, process_call, validate_call


def person_of(request):
    p = getattr(request.user, "person", None)
    if p is None or not p.active:
        raise PermissionDenied("no active person for this sign-in")
    return p


class SyncView(APIView):
    http_method_names = ["post", "options"]
    required_permission = "sync.morning"

    def post(self, request):
        person = person_of(request)
        if "sync.morning" not in permissions_of(person):
            raise PermissionDenied("not permitted")
        data = request.data
        try:
            validate_call(data)          # the shape first: a malformed call is 422 whoever sends it
        except CallError as e:
            return Response({"detail": e.text}, status=e.status)
        dev_id = data.get("device_id") if isinstance(data, dict) else None
        session_device = getattr(request, "imi_device", None)
        try:
            device = Device.objects.get(pk=uuid.UUID(str(dev_id)), person=person, revoked_at__isnull=True)
        except (Device.DoesNotExist, ValueError, TypeError):
            raise PermissionDenied("this phone is not registered to you, or it was cut off")
        if session_device is not None and session_device.pk != device.pk:
            raise PermissionDenied("this sign-in belongs to another phone")
        try:
            return Response(process_call(person, device, data), headers={"Cache-Control": "no-store"})
        except CallError as e:
            return Response({"detail": e.text}, status=e.status)
        except OperationalError:
            logging.getLogger("imi.sync").warning("database not reachable during a sync call")
            return Response({"detail": "The server cannot reach its database. Nothing is lost: the phone keeps its outbox."},
                            status=503, headers={"Retry-After": "30"})


def record_in_scope(request, record_id, permissions):
    person = person_of(request)
    try:
        rec = DailyRecord.objects.select_related("abattoir", "form_version").get(pk=uuid.UUID(str(record_id)))
    except (DailyRecord.DoesNotExist, ValueError):
        raise Http404
    if not any(in_scope(person, perm, rec.abattoir_id) for perm in permissions):
        raise PermissionDenied("this record is not in your scope")
    return person, rec


class RecordStateView(APIView):
    http_method_names = ["get", "options"]
    required_permission = ("record.read", "record.read.own")

    def get(self, request, record_id):
        _, rec = record_in_scope(request, record_id, self.required_permission)
        return Response(record_state(rec), headers={"Cache-Control": "no-store"})


class MorningReportView(APIView):
    """The one-page Morning report data. Withheld (409) while the decision is out of date (R12) or missing."""
    http_method_names = ["get", "options"]
    required_permission = ("record.read", "record.read.own")

    def get(self, request, record_id):
        from .decisions import history
        _, rec = record_in_scope(request, record_id, self.required_permission)
        st = record_state(rec)
        if st["decision"] is None:
            return Response({"reason_code": "no_decision", "detail": "No Morning decision is recorded yet."}, status=409)
        if st["out_of_date"]:
            return Response({"reason_code": "decision_out_of_date",
                             "detail": "The inspection was changed after the decision. The decision must be recorded again."}, status=409)
        return Response({"record_id": st["record_id"], "abattoir_code": st["abattoir_code"], "record_date": st["record_date"],
                         "shift": st["shift"], "placeholder_form": rec.form_version.placeholder, "form_version": rec.form_version.version_no,
                         "decision": st["decision"], "history": history(rec), "values": st["values"], "fails": st["fails"],
                         "am_problems": st["am_problems"], "findings": st["findings"], "hints": st["hints"], "redecision_used": st.get("redecision_used", False),
                         "signed_again": st.get("resigned_at") is not None, "non_conformances": st["non_conformances"], "open_holds": st["open_holds"],
                         # Fable P2-5 (14 Nov 2026): a stop is accepted on an incomplete Morning, so the report says what is missing.
                         "complete": st["complete"], "missing": st["missing"], "am_missing": st["am_missing"],
                         "completeness_note": completeness_note(st),
                         # batch A, A5 (addendum 11 2.7, P2-11): its own block, NOT part of the signed Morning, outside its fingerprint
                         "follow_up_box": st.get("follow_up"),
                         "sent_to_nobody": True}, headers={"Cache-Control": "no-store"})


def completeness_note(st):
    n = len(st["missing"]) + len(st["am_missing"])
    if st["complete"] and n == 0:
        return "Every answer of the Morning is recorded."
    return f"The Morning is NOT complete: {n} answer(s) missing (listed). A blank is NOT a check."


class OpenDaysView(APIView):
    """D8 (13 Nov 2026): the open days (today's and yesterday's records whose Morning is not closed, newest opened first) at the
    abattoirs the caller works at, so a second inspector who comes in after midnight JOINS the shift's record instead of making a second one."""
    http_method_names = ["get", "options"]
    required_permission = "sync.morning"

    def get(self, request):
        person = person_of(request)
        today = datetime.datetime.now(SA).date()
        abs_ = abattoirs_in_scope(person, "sync.morning")
        raw = request.query_params.get("abattoir_id")
        if raw:
            try:
                abs_ = abs_.filter(pk=uuid.UUID(str(raw)))
            except ValueError:
                return Response({"detail": "abattoir_id must be a UUID"}, status=400)
        qs = (DailyRecord.objects.select_related("abattoir", "opened_by", "form_version")
              .filter(abattoir__in=abs_, record_date__gte=today - datetime.timedelta(days=1), record_date__lte=today, morning_close__isnull=True)
              .order_by("-opened_at", "abattoir__code", "shift"))
        days = []
        for rec in qs[:50]:
            days.append({"record_id": str(rec.pk), "abattoir_id": str(rec.abattoir_id), "abattoir_code": rec.abattoir.code,
                         "abattoir_name": rec.abattoir.name, "record_date": rec.record_date.isoformat(), "shift": rec.shift,
                         "form_version_id": str(rec.form_version_id), "form_version_no": rec.form_version.version_no,
                         "settings_snapshot": rec.settings_snapshot, "opened_by": rec.opened_by.display_name,
                         "opened_at": rec.opened_at.astimezone(SA).isoformat(timespec="seconds"),
                         "morning_state": record_state(rec, for_list=True)["morning_state"]})
        return Response({"open_days": days}, headers={"Cache-Control": "no-store"})
