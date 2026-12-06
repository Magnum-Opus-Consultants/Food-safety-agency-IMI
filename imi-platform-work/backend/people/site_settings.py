"""Form v2 (design addendum 08 3.2; R19, R20; Louis Q2, 14 Nov 2026): the number of sterilizer and hand-wash readings an abattoir needs.

Default: the form's own minimum (v2: 5). Only a person whose role carries `site.settings.write` (regional manager, head office) may set
another number, from 1 to the form's maximum, with a reason AND its source, the facility's own document reference (Louis, 14 Nov 2026:
the number follows the facility's own internal controls; FSA is the regulatory control and conforms to them); the inspector never can
(program and database). The app NEVER changes the inspection frequency itself. A line is never
overwritten: a newer line counts from its own date on. Of the lines whose start date has come, the one SET LAST counts, even when an
older line has a later start date (B7, Louis, 16 Nov 2026: "All agree"). When a day is opened the numbers are COPIED into the day record (the settings
snapshot); the day is judged by that snapshot all day.
"""
import datetime
import hashlib
import json
import uuid

from django.db.models import Q
from django.http import Http404
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from formdefs.loader import current_version

from .models import Abattoir, SiteItemSetting
from .scope import abattoirs_in_scope, in_scope, permissions_of

FORM_CODE = "RM-MORNING"
SA = datetime.timezone(datetime.timedelta(hours=2))


def _today():
    return datetime.datetime.now(SA).date()


def adjustable_items(form_version):
    return [i for i in form_version.items.all() if i.kind == "reading" and (i.details or {}).get("site_adjustable")]


def numbers_for(abattoir, form_version, on=None, set_before=None):
    """{item_key: required readings} for this abattoir under this form version, or None when the version has no adjustable item (v1).
    set_before (a time): only lines SET at or before it count. A day opened with no signal is pinned with the lines that existed when it
    was opened, not when it first reaches the server (Fable QA P2-3, 16 Nov 2026: "Days already open keep their number")."""
    items = adjustable_items(form_version)
    if not items:
        return None
    on = on or _today()
    out = {}
    for it in items:
        qs = SiteItemSetting.objects.filter(abattoir=abattoir, form_code=form_version.form_id, item_key=it.item_key, valid_from__lte=on)
        if set_before is not None:
            qs = qs.filter(set_at__lte=set_before)
        row = (qs
               .order_by("-set_at", "-valid_from").first())   # B7 (Louis, 16 Nov 2026): the line SET LAST counts
        n = row.required_readings if row else it.repeat_min
        out[it.item_key] = max(1, min(int(n), int(it.repeat_max)))
    return out


def sources_for(abattoir, form_version, on=None):
    """{item_key: the facility's own document reference of the line that counts, or None when the form's default counts}."""
    on = on or _today()
    out = {}
    for it in adjustable_items(form_version):
        row = (SiteItemSetting.objects.filter(abattoir=abattoir, form_code=form_version.form_id, item_key=it.item_key, valid_from__lte=on)
               .order_by("-set_at", "-valid_from").first())   # B7 (Louis, 16 Nov 2026): the line SET LAST counts
        out[it.item_key] = (row.source_document or None) if row else None
    return out


def snapshot_hash(snap):
    return hashlib.sha256(json.dumps(snap, sort_keys=True, separators=(",", ":")).encode()).hexdigest() if snap is not None else None


def _person(request):
    p = getattr(request.user, "person", None)
    if p is None or not p.active:
        raise PermissionDenied("no active person for this sign-in")
    return p


def _refuse(code, detail):
    return Response({"reason_code": code, "detail": detail}, status=422)


class SiteSettingsListView(APIView):
    """The current numbers and their history for the abattoirs in the caller's scope (managers and vets read it)."""
    http_method_names = ["get", "options"]
    required_permission = "record.read"

    def get(self, request):
        person = _person(request)
        fv = current_version(FORM_CODE)
        rows = []
        for ab in abattoirs_in_scope(person, "record.read").filter(active=True).order_by("code"):
            cur = numbers_for(ab, fv) if fv else None
            src = sources_for(ab, fv) if cur else {}
            hist = SiteItemSetting.objects.filter(abattoir=ab).select_related("set_by").order_by("set_at")
            rows.append({"abattoir_id": str(ab.abattoir_id), "abattoir_code": ab.code, "abattoir_name": ab.name,
                         "current": {k: {"required_readings": n, "source_document": src.get(k)} for k, n in (cur or {}).items()},
                         "history": [{"item_key": h.item_key, "required_readings": h.required_readings, "reason": h.reason,
                                      "source_document": h.source_document or None,
                                      "valid_from": h.valid_from.isoformat(), "set_by": h.set_by.display_name,
                                      "set_at": h.set_at.astimezone(SA).isoformat(timespec="seconds")} for h in hist]})
        return Response({"form_version_no": fv.version_no if fv else None, "abattoirs": rows,
                         "can_set": "site.settings.write" in permissions_of(person)}, headers={"Cache-Control": "no-store"})


class SiteSettingSetView(APIView):
    http_method_names = ["post", "options"]
    required_permission = "site.settings.write"

    def post(self, request):
        person = _person(request)
        d = request.data
        if not isinstance(d, dict) or set(d) - {"abattoir_id", "item_key", "required_readings", "reason", "valid_from", "source_document"}:
            return _refuse("malformed", "the request does not have the agreed shape")
        try:
            ab = Abattoir.objects.get(pk=uuid.UUID(str(d.get("abattoir_id"))), active=True)
        except (Abattoir.DoesNotExist, ValueError, TypeError):
            raise Http404
        if not in_scope(person, "site.settings.write", ab.pk):          # scope first (as the other manager writes)
            raise PermissionDenied("this abattoir is not in your scope")
        fv = current_version(FORM_CODE)
        item = next((i for i in adjustable_items(fv) if i.item_key == d.get("item_key")), None) if fv else None
        if item is None:
            return _refuse("not_adjustable", "Only the sterilizer and hand-wash readings can be set per abattoir.")
        n = d.get("required_readings")
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= item.repeat_max:
            return _refuse("out_of_range", f"The number must be a whole number from 1 to {item.repeat_max}.")
        reason = d.get("reason")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
            return _refuse("reasons_required", "Write why the number changes.")
        source = d.get("source_document")
        if not isinstance(source, str) or not source.strip():
            return _refuse("source_required", "Name the facility's own document this number comes from (for example its quality management "
                                              "system procedure number and version).")
        if len(source.strip()) > 300:
            return _refuse("source_too_long", "The document reference may have at most 300 characters.")
        try:
            vf = datetime.date.fromisoformat(d["valid_from"]) if d.get("valid_from") else _today()
        except (TypeError, ValueError):
            return _refuse("malformed", "valid_from must be YYYY-MM-DD")
        if vf < _today():
            return _refuse("no_backdating", "A number counts from today or a later date, never from a past date.")
        row = SiteItemSetting.objects.create(abattoir=ab, form_code=FORM_CODE, item_key=item.item_key, required_readings=n, set_by=person,
                                             reason=reason.strip(), source_document=source.strip(), valid_from=vf)
        return Response({"setting_id": str(row.setting_id), "abattoir_code": ab.code, "item_key": item.item_key, "required_readings": n,
                         "source_document": row.source_document, "valid_from": vf.isoformat()})


__all__ = ["numbers_for", "snapshot_hash", "Q"]
