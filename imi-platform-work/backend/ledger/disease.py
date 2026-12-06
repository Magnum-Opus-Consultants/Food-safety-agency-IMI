"""Form v2, design addendum 08 section 3.5 (McAuley's Notifiable Disease Report C015 V1): who was told (R25) and the case numbers (R26).

Message types `disease.notify` and `disease.report` (the inspector's permission, the record's abattoir only). Both need a suspected or
confirmed notifiable disease on the record. Neither is part of the Morning's facts (R12), neither is Production capture (R13), both are
allowed after the close (R18), neither makes an alert (R16). The system never e-mails the State vet: that is outside FSA (rulebook 9).
"""
from django.db.models import OuterRef, Subquery

from alerts.models import Alert

from .models import DiseaseNotification, DiseaseReport, LedgerEvent
from .state import STATE_HOOKS, current_values
from .sync import CLOCK_TOLERANCE, SA, Reject, _parse_time, _record_for, handler, text

HOW = ("phone", "email", "in_person")
NUMS = ("batch_size", "cases", "deaths", "destroyed", "slaughtered")


def _iso(t):
    return t.astimezone(SA).isoformat(timespec="seconds") if t else None


def _disease_raised(rec):
    v = current_values(rec).get("am.notifiable#1") or {}
    return v.get("status") in ("suspected", "confirmed")


@handler("disease.notify")
def disease_notify(ctx, permission):
    p = ctx.m["payload"]
    if set(p) - {"step", "notified", "notified_at", "how"} or p.get("step") not in ("rm_phoned", "state_vet"):
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    if not _disease_raised(rec):
        raise Reject("no_disease_reported")
    notified = True if p["step"] == "rm_phoned" else p.get("notified")
    if not isinstance(notified, bool):
        raise Reject("malformed")
    how = p.get("how") or ""
    if not isinstance(how, str) or (how and how not in HOW):
        raise Reject("bad_answer")
    at = None
    if p.get("notified_at") is not None:
        try:
            at = _parse_time(p["notified_at"])
        except (ValueError, TypeError):
            raise Reject("malformed")
    if notified and at is None:
        raise Reject("notified_time_required")
    if at is not None and at > ctx.received + CLOCK_TOLERANCE:
        raise Reject("notified_time_in_future")           # R25 (the database refuses it too, migration ledger/0018)
    before = at is not None and at < rec.opened_at
    n = DiseaseNotification.objects.create(message_id=ctx.mid, record=rec, step=p["step"], notified=notified, notified_at=at, how=how,
                                           before_day_opened=before, recorded_by=ctx.person)
    return {"notification_id": str(n.notification_id), "before_day_opened": before}


def _whole(v):
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int) or v < 0 or v > 10_000_000:
        raise Reject("bad_number")
    return v


@handler("disease.report")
def disease_report(ctx, permission):
    p = ctx.m["payload"]
    if set(p) - {"species", "lot", "clinical_signs", "action_taken", *NUMS}:
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    if not _disease_raised(rec):
        raise Reject("no_disease_reported")
    n = {k: _whole(p.get(k)) for k in NUMS}
    if n["cases"] is not None and n["batch_size"] is not None and n["cases"] > n["batch_size"]:
        raise Reject("cases_exceed_batch")                # R26 (the database refuses it too)
    r = DiseaseReport.objects.create(message_id=ctx.mid, record=rec, species=(text(p.get("species"), 40) or "").strip(),
                                     lot=(text(p.get("lot"), 40) or "").strip(), clinical_signs=(text(p.get("clinical_signs"), 2000) or "").strip(),
                                     action_taken=(text(p.get("action_taken"), 2000) or "").strip(), recorded_by=ctx.person, **n)
    return {"report_id": str(r.report_id)}


def _note(r):
    parts = [r.deaths, r.destroyed, r.slaughtered]
    if r.cases is None or all(x is None for x in parts):
        return ""
    s = sum(x or 0 for x in parts)
    if s == r.cases:
        return ""
    return f"Check: deaths {r.deaths or 0} + destroyed {r.destroyed or 0} + slaughtered {r.slaughtered or 0} = {s}, cases {r.cases}."


def _step_view(n):
    if n is None:
        return None
    return {"notified": n.notified, "notified_at": _iso(n.notified_at), "how": n.how, "before_day_opened": n.before_day_opened,
            "by": n.recorded_by.display_name, "recorded_at": _iso(n.recorded_at)}


def _in_ledger_order(qs, rec, etype, pk):
    """Ordered by the ledger's own gap-free numbers (never by clocks)."""
    seq = LedgerEvent.objects.filter(record_id=rec.pk, event_type=etype, ref_id=OuterRef(pk)).values("chain_seq")[:1]
    return qs.annotate(chain_seq=Subquery(seq)).order_by("chain_seq")


def disease_state(rec, out):
    status = ((out.get("values") or {}).get("am.notifiable#1") or {}).get("status")
    raised = status in ("suspected", "confirmed")
    steps = list(_in_ledger_order(DiseaseNotification.objects.filter(record=rec).select_related("recorded_by"), rec, "disease_notification", "notification_id"))
    rm = [s for s in steps if s.step == "rm_phoned"]
    sv = [s for s in steps if s.step == "state_vet"]
    first = Alert.objects.filter(record_id=rec.pk, alert_type="notifiable_disease").order_by("created_at").first()
    out["disease_steps"] = {"raised": raised, "alert_queued_at": _iso(first.created_at) if first else None,
                            "rm_phoned": _step_view(rm[-1] if rm else None), "state_vet": _step_view(sv[-1] if sv else None),
                            "state_vet_pending": raised and not (sv and sv[-1].notified)}
    out["disease_reports"] = [{"species": r.species, "lot": r.lot, **{k: getattr(r, k) for k in NUMS}, "clinical_signs": r.clinical_signs,
                               "action_taken": r.action_taken, "note": _note(r), "by": r.recorded_by.display_name, "recorded_at": _iso(r.recorded_at)}
                              for r in _in_ledger_order(DiseaseReport.objects.filter(record=rec).select_related("recorded_by"), rec, "disease_report", "report_id")]


STATE_HOOKS.append(disease_state)
