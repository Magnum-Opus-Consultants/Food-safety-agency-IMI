"""Item 14 (R18): close the Morning, request a correction, approve or reject it, the history, the inspector's notification.

A closed Morning cannot be changed directly (program AND database). A correction is typed ONCE by the inspector with a
reason; the assistant regional manager OR the regional manager approves or rejects it, never the requester. An approval
writes a NEW entry (via the correction), a history line with the old and the new value, and a notification line for the
inspector. Nothing is overwritten.
"""
import base64
import binascii
import uuid

from django.db import DatabaseError, connection, transaction
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from formdefs.models import FormItem
from people.scope import abattoirs_in_scope, in_scope

from .conflicts import latest_applied, manager_receipt
from .decisions import latest_decision
from .deviation import record_if_short
from .manager import LEDGER_VIEW_HOOKS
from . import redecision
from . import words as W
from .models import CorrectionOutcome, CorrectionRequest, Entry, HistoryEntry, MorningClose, MorningResign, Notification
from .state import STATE_HOOKS, entry_value, morning_evaluation
from .sync import SA, Reject, _record_for, _slot_ok, build_entry, handler, text
from .views import person_of
from rules import morning as R

MAX_SIGNATURE = 300_000


def _iso(t):
    return t.astimezone(SA).isoformat(timespec="seconds") if t else None


def is_closed(rec):
    return MorningClose.objects.filter(record=rec).exists()


def show(v):
    if not v:
        return "(empty)"
    if "value" in v:
        return (f"{v['number']} " if v.get("number") else "") + str(v["value"])
    if "answer" in v:
        return str(v["answer"])
    return ", ".join(f"{k} {x}" for k, x in v.items())


def _signature(sig):
    """The finger signature as PNG bytes, or Reject('signature_required')."""
    prefix = "data:image/png;base64,"
    if not isinstance(sig, str) or not sig.startswith(prefix) or len(sig) > MAX_SIGNATURE:
        raise Reject("signature_required")
    try:
        png = base64.b64decode(sig[len(prefix):], validate=True)
    except (binascii.Error, ValueError):
        raise Reject("signature_required")
    if not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png) < 60:
        raise Reject("signature_required")
    return png


# ---------------- morning.close ----------------
@handler("morning.close")
def morning_close(ctx, permission):
    p = ctx.m["payload"]
    if set(p) - {"signature_png", "facts_hash"}:
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    if is_closed(rec):
        raise Reject("record_closed")
    d = latest_decision(rec)
    if d is None:
        raise Reject("no_decision")
    form, values, ev = morning_evaluation(rec)
    if not ev["complete"]:
        # Codex r2 D: a stop may now be recorded on an incomplete Morning; the close still signs a COMPLETE Morning (before, every
        # decision needed one, so this held by itself). The database holds it too (ledger/0016).
        raise Reject("decision_incomplete", missing=ev["missing"] + ev["am_missing"])
    fh = R.facts_hash(form, rec.abattoir.chiller_count, values)
    if d.facts_hash != fh or p.get("facts_hash") != fh:
        raise Reject("decision_out_of_date")          # what was shown when signing must be what the server holds
    png = _signature(p.get("signature_png"))
    MorningClose.objects.create(record=rec, message_id=ctx.mid, closed_by=ctx.person, signature_png=png, content_hash=fh)
    # Louis, 14 Nov 2026: a close with fewer complete readings than the site's number is a deviation (same transaction). The close
    # needs a complete Morning today (above and ledger/0016), so this finds nothing unless that rule ever changes.
    record_if_short(rec, ev, "ledger_morningclose", rec.pk)
    return {"closed": True}


# ---------------- morning.resign (Louis, 13 Nov 2026: the ONE second signature after the ONE more decision) ----------------
@handler("morning.resign")
def morning_resign(ctx, permission):
    p = ctx.m["payload"]
    if set(p) - {"signature_png", "facts_hash"}:
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    if not is_closed(rec):
        raise Reject("record_not_closed")
    form, values, _ = morning_evaluation(rec)
    fh = R.facts_hash(form, rec.abattoir.chiller_count, values)
    info = redecision.info(rec, fh)
    if info["resigned"] is not None:
        raise Reject("already_signed_again")
    if not info["resign_due"]:
        raise Reject("resign_not_due")                # nothing was decided again after the close, or the decision is out of date again
    if p.get("facts_hash") != fh:
        raise Reject("decision_out_of_date")          # what was shown when signing must be what the server holds
    png = _signature(p.get("signature_png"))
    MorningResign.objects.create(record=rec, message_id=ctx.mid, decision=info["decision"], signed_by=ctx.person, signature_png=png, content_hash=fh)
    return {"signed_again": True}


# ---------------- correction.request ----------------
@handler("correction.request")
def correction_request(ctx, permission):
    p = ctx.m["payload"]
    if set(p) - {"item_key", "slot", "proposed", "reason"} or not isinstance(p.get("proposed"), dict) or not isinstance(p.get("item_key"), str):
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    if not is_closed(rec):
        raise Reject("record_not_closed")             # before the close the inspector simply changes the answer
    item = FormItem.objects.filter(form_version_id=rec.form_version_id, item_key=p["item_key"]).first()
    if item is None:
        raise Reject("unknown_item")
    slot = p.get("slot", 1)
    if not _slot_ok(item, slot, rec):
        raise Reject("bad_slot")
    reason = text(p.get("reason") or "", 4000)
    if not reason.strip():
        raise Reject("reasons_required")
    if set(p["proposed"]) & {"clear", "item_key", "slot"}:
        raise Reject("malformed")
    build_entry(rec, item, p["proposed"], slot, ctx.person, ctx.entered, ctx.mid)       # the proposed value is checked like an answer
    if latest_applied(rec, item.item_key, slot) is None:
        raise Reject("nothing_to_correct")
    q = CorrectionRequest.objects.create(message_id=ctx.mid, record=rec, item_key=item.item_key, slot=slot, proposed=p["proposed"],
                                         reason=reason.strip(), requested_by=ctx.person)
    return {"request_id": str(q.request_id)}


# ---------------- the record's picture ----------------
def closed_state(rec, out):
    c = MorningClose.objects.filter(record=rec).first()
    out["closed"] = c is not None
    out["closed_at"] = _iso(c.closed_at) if c else None
    out["corrections_open"] = CorrectionRequest.objects.filter(record=rec, outcome__isnull=True).count()
    ri = redecision.info(rec, out["facts_hash"])          # Louis, 13 Nov 2026: ONE more decision and a second signature
    out["redecision_allowed"], out["redecision_used"], out["resign_due"] = ri["allowed"], ri["used"], ri["resign_due"]
    out["resigned_at"] = _iso(ri["resigned"])


STATE_HOOKS.append(closed_state)


def history_view(rec, out):
    """old/new: the technical values (kept as they were); what/old_text/new_text/route_text: the same change in the inspector's words."""
    items = W.items_of(rec)
    out["history"] = []
    for h in HistoryEntry.objects.filter(record=rec).select_related("old_entry", "new_entry", "changed_by").order_by("changed_at"):
        old, new = entry_value(h.old_entry), entry_value(h.new_entry)
        item = items.get(h.item_key)
        out["history"].append({"item_key": h.item_key, "slot": h.slot, "old": show(old), "new": show(new),
                               "route": h.route, "changed_by": h.changed_by.display_name, "changed_at": _iso(h.changed_at), "reason": h.reason,
                               "what": W.answer_name(item, h.slot, h.item_key, new or old), "old_text": W.answer_text(item, old),
                               "new_text": W.answer_text(item, new), "route_text": W.ROUTE_TEXT.get(h.route, h.route)})


LEDGER_VIEW_HOOKS.append(history_view)


# ---------------- the manager's routes ----------------
class CorrectionListView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "correction.decide"

    def get(self, request):
        me = person_of(request)
        abs_ = abattoirs_in_scope(me, "correction.decide")
        out = []
        for q in (CorrectionRequest.objects.select_related("record__abattoir", "record__form_version", "requested_by")
                  .filter(outcome__isnull=True, record__abattoir__in=abs_).order_by("requested_at")):
            cur = latest_applied(q.record, q.item_key, q.slot)
            now = entry_value(cur) if cur else None
            item = W.items_of(q.record).get(q.item_key)
            out.append({"request_id": str(q.request_id), "record_id": str(q.record_id), "abattoir_code": q.record.abattoir.code,
                        "shift": q.record.shift, "item_key": q.item_key, "slot": q.slot, "current": now,
                        "proposed": q.proposed, "reason": q.reason, "requested_by": q.requested_by.display_name,
                        "requested_at": _iso(q.requested_at), "can_decide": q.requested_by_id != me.pk,
                        # the same answer in the inspector's words (ledger/words.py)
                        "record_date": q.record.record_date.isoformat(), "what": W.answer_name(item, q.slot, q.item_key, now or q.proposed),
                        "current_text": W.answer_text(item, now) if cur else "(none)", "proposed_text": W.answer_text(item, q.proposed)})
        return Response({"corrections": out}, headers={"Cache-Control": "no-store"})


class CorrectionDecideView(APIView):
    http_method_names = ["post", "options"]
    required_permission = "correction.decide"
    verb = None

    def post(self, request, request_id):
        me = person_of(request)
        try:
            q = CorrectionRequest.objects.select_related("record__abattoir", "record__form_version").get(pk=uuid.UUID(str(request_id)))
        except (CorrectionRequest.DoesNotExist, ValueError):
            raise Http404
        if q.requested_by_id == me.pk:
            raise PermissionDenied("you cannot decide your own correction")
        if not in_scope(me, "correction.decide", q.record.abattoir_id):     # scope FIRST: an outsider learns nothing more
            raise PermissionDenied("this record is not in your scope")
        d = request.data if isinstance(request.data, dict) else {}
        if set(d) - {"note"}:
            return Response({"detail": "only a note may be sent"}, status=422)
        note = str(d.get("note") or "").strip()[:2000]
        rec = q.record
        try:
            with transaction.atomic():
                with connection.cursor() as cur:
                    cur.execute("SET CONSTRAINTS ALL DEFERRED")
                    cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [str(rec.pk)])
                if CorrectionOutcome.objects.filter(request=q).exists():
                    return Response({"detail": "already decided"}, status=409)
                CorrectionOutcome.objects.create(request=q, record=rec, outcome=self.verb, note=note, decided_by=me)
                when = f"{rec.record_date.isoformat()} {rec.shift}"
                w_item = W.items_of(rec).get(q.item_key)          # the inspector's notification names the answer in words too
                if self.verb == "approved":
                    item = FormItem.objects.get(form_version_id=rec.form_version_id, item_key=q.item_key)
                    old = latest_applied(rec, q.item_key, q.slot)
                    rcpt = manager_receipt(me, rec, "correction_approve", {"request": str(q.pk)})
                    new, reading = build_entry(rec, item, q.proposed, q.slot, q.requested_by, timezone.now(), rcpt.message_id, via=q.request_id)
                    if reading is not None:
                        reading.save(force_insert=True)
                    new.save(force_insert=True)
                    HistoryEntry.objects.create(record=rec, item_key=q.item_key, slot=q.slot, old_entry=old, new_entry=new,
                                                reason=q.reason + (f" (approved: {note})" if note else ""), route="correction_approved",
                                                changed_by=me, inspector_notified_at=timezone.now())
                    old_v = entry_value(old)
                    msg = (f"Your correction of {W.answer_name(w_item, q.slot, q.item_key, old_v or q.proposed)} ({when}) was approved by "
                           f"{me.display_name}: {W.answer_text(w_item, old_v)} became {W.answer_text(w_item, q.proposed)}.")
                else:
                    now_e = latest_applied(rec, q.item_key, q.slot)
                    msg = (f"Your correction of {W.answer_name(w_item, q.slot, q.item_key, entry_value(now_e) if now_e else q.proposed)} ({when}) "
                           f"was rejected by {me.display_name}" + (f": {note}" if note else "."))
                Notification.objects.create(person=q.requested_by, record=rec, text=msg)
        except Reject as r:
            return Response({"detail": r.code}, status=409)
        except DatabaseError:
            return Response({"detail": "refused by the database"}, status=409)
        return Response({"request_id": str(q.pk), "outcome": self.verb})


class CorrectionApproveView(CorrectionDecideView):
    verb = "approved"


class CorrectionRejectView(CorrectionDecideView):
    verb = "rejected"


class MyNotificationsView(APIView):
    http_method_names = ["get", "options"]
    required_permission = ("sync.morning", "record.read", "setup.read")

    def get(self, request):
        me = person_of(request)
        return Response({"notifications": [{"text": n.text, "at": _iso(n.created_at), "record_id": str(n.record_id) if n.record_id else None}
                                           for n in Notification.objects.filter(person=me).order_by("-created_at")[:50]]},
                        headers={"Cache-Control": "no-store"})
