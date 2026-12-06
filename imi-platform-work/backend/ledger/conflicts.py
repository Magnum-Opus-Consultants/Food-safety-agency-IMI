"""Item 13: "first change wins" (design 5.2). First = first to ARRIVE at the server (Louis agreed, 12 Nov 2026).

A message names the ledger number its phone had seen (base_chain_seq). If the item/slot changed after that by ANOTHER
person, the message is stored as HELD (nothing is lost) and a conflict case opens. Only the regional manager settles it:
apply the held change, or keep the current value. Both ways write a history line. Decisions need no hold: R9 to R13
already refuse a decision made on out-of-date knowledge.
"""
import hashlib
import json
import uuid

from django.db import DatabaseError, connection, transaction
from django.db.models import OuterRef, Subquery
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from people.scope import abattoirs_in_scope, in_scope

from .models import ConflictCase, ConflictSettlement, Entry, HistoryEntry, LedgerEvent, MessageReceipt, Reading
from .state import STATE_HOOKS, entry_value
from .sync import AFTER_ENTRY_HOOKS, ENTRY_HOOKS, SA
from .views import person_of


def latest_applied(rec, item_key, slot):
    seq = LedgerEvent.objects.filter(record_id=rec.pk, event_type="entry", ref_id=OuterRef("entry_id")).values("chain_seq")[:1]
    return (Entry.objects.filter(record=rec, item_key=item_key, slot=slot, status="applied")
            .annotate(chain_seq=Subquery(seq)).order_by("-chain_seq").first())


def detect(ctx, rec, item, e):
    base = ctx.m.get("base_chain_seq")
    if base is None:
        return None
    cur = latest_applied(rec, item.item_key, e.slot)
    if cur is not None and cur.chain_seq > base and cur.author_id != ctx.person.pk:
        e.status = "held"
        ctx.conflict_with = cur
    return None


def open_case(ctx, rec, item, e):
    if e.status != "held":
        return None
    case = ConflictCase.objects.create(record=rec, held_entry=e, current_entry=ctx.conflict_with)
    return {"case_id": str(case.case_id)}


ENTRY_HOOKS.append(detect)
AFTER_ENTRY_HOOKS.append(open_case)


def held_count(rec, out):
    out["held_count"] = ConflictCase.objects.filter(record=rec, settlement__isnull=True).count()


STATE_HOOKS.append(held_count)


def _iso(t):
    return t.astimezone(SA).isoformat(timespec="seconds") if t else None


def _side(e, item=None):
    """value: the technical value (kept as it was); text: the same value in the inspector's words (ledger/words.py)."""
    from .words import answer_text
    v = entry_value(e)
    return {"entry_id": str(e.entry_id), "value": v, "by": e.author.display_name, "entered_at": _iso(e.entered_at),
            "text": answer_text(item, v)}


class ConflictListView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "conflict.settle"

    def get(self, request):
        person = person_of(request)
        abs_ = abattoirs_in_scope(person, "conflict.settle")
        out = []
        from .words import answer_name, items_of
        for c in (ConflictCase.objects.select_related("record__abattoir", "record__form_version", "held_entry__author")
                  .filter(settlement__isnull=True, record__abattoir__in=abs_).order_by("opened_at")):
            cur = latest_applied(c.record, c.held_entry.item_key, c.held_entry.slot) or c.current_entry
            item = items_of(c.record).get(c.held_entry.item_key)
            out.append({"case_id": str(c.case_id), "record_id": str(c.record_id), "abattoir_code": c.record.abattoir.code,
                        "shift": c.record.shift, "item_key": c.held_entry.item_key, "slot": c.held_entry.slot,
                        "held": _side(c.held_entry, item), "current": _side(cur, item), "opened_at": _iso(c.opened_at),
                        # which answer, in the inspector's words (ledger/words.py)
                        "record_date": c.record.record_date.isoformat(),
                        "what": answer_name(item, c.held_entry.slot, c.held_entry.item_key, entry_value(cur) or entry_value(c.held_entry))})
        return Response({"conflicts": out}, headers={"Cache-Control": "no-store"})


def manager_receipt(person, rec, kind, body):
    h = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    return MessageReceipt.objects.create(message_id=uuid.uuid4(), device=None, person=person, msg_type=f"manager.{kind}", record=rec,
                                         content_hash=h, outcome="accepted", result={"kind": kind})


def copy_entry(src, receipt, rec, author_note_person, via_correction=None, value=None):
    """A NEW applied entry carrying src's value (or `value`), with its reading judged again by the server."""
    e = Entry(entry_id=uuid.uuid4(), message=receipt, record=rec, part=src.part, item_key=src.item_key, slot=src.slot,
              answer=src.answer, value_text=src.value_text, value_num=src.value_num, value_json=src.value_json,
              author=src.author, entered_at=timezone.now(), status="applied", via_correction_id=via_correction)
    old_rd = Reading.objects.filter(entry=src).first()
    if old_rd is not None:
        Reading(entry_id=e.entry_id, form_item=old_rd.form_item, value_num=old_rd.value_num, direction=old_rd.direction,
                limit_num=old_rd.limit_num, unit=old_rd.unit, result=old_rd.result, rule_version=old_rd.rule_version).save(force_insert=True)
    e.save(force_insert=True)
    return e


class ConflictSettleView(APIView):
    http_method_names = ["post", "options"]
    required_permission = "conflict.settle"

    def post(self, request, case_id):
        person = person_of(request)
        try:
            case = ConflictCase.objects.select_related("record__abattoir", "held_entry").get(pk=uuid.UUID(str(case_id)))
        except (ConflictCase.DoesNotExist, ValueError):
            raise Http404
        if not in_scope(person, "conflict.settle", case.record.abattoir_id):    # scope FIRST: an outsider learns nothing more
            raise PermissionDenied("this conflict is not in your scope")
        d = request.data if isinstance(request.data, dict) else {}
        if set(d) - {"outcome", "note"} or d.get("outcome") not in ("apply_held", "keep_current"):
            return Response({"detail": "outcome must be apply_held or keep_current"}, status=422)
        note = str(d.get("note") or "").strip()[:2000] or "Settled by the regional manager"
        try:
            return self._settle(case, d, person, note)
        except DatabaseError:
            # e.g. the Morning was closed meanwhile: a closed Morning changes only through a correction
            return Response({"detail": "refused by the database (is the Morning closed?)"}, status=409)

    def _settle(self, case, d, person, note):
        with transaction.atomic():
            with connection.cursor() as cur:
                cur.execute("SET CONSTRAINTS ALL DEFERRED")
                cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [str(case.record_id)])
            if ConflictSettlement.objects.filter(case=case).exists():
                return Response({"detail": "already settled"}, status=409)
            held = case.held_entry
            current = latest_applied(case.record, held.item_key, held.slot) or case.current_entry
            if d["outcome"] == "apply_held":
                rcpt = manager_receipt(person, case.record, "conflict_settle", {"case": str(case.pk), "outcome": d["outcome"]})
                new = copy_entry(held, rcpt, case.record, person)
                HistoryEntry.objects.create(record=case.record, item_key=held.item_key, slot=held.slot, old_entry=current, new_entry=new,
                                            reason=note, route="conflict_settled", changed_by=person, inspector_notified_at=timezone.now())
            else:
                HistoryEntry.objects.create(record=case.record, item_key=held.item_key, slot=held.slot, old_entry=held, new_entry=current,
                                            reason=note, route="conflict_settled", changed_by=person, inspector_notified_at=timezone.now())
            ConflictSettlement.objects.create(case=case, record=case.record, outcome=d["outcome"], settled_by=person, note=note)
            for fn in SETTLE_HOOKS:
                fn(case, d["outcome"], person, note)
        return Response({"case_id": str(case.pk), "outcome": d["outcome"]})


SETTLE_HOOKS = []
