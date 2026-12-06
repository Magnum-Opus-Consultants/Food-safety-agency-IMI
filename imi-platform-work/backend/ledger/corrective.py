"""Form v2, design addendum 08 section 3.3 (McAuley's Steriliser Checklist OPS-MSA-RM-B002 V3): corrective action on a failed reading
(R21) and the inspector's sign-off after it is done (R22). The same applies to hand-wash basins (addendum item E, TO BE CONFIRMED).

Only for a form item that says so (`corrective_action`), and only on a reading the SERVER judged OUT. The failure stays in the record as
found; the corrective action and the re-check sit beside it and never change the decision (not in the fingerprint, R12). Allowed after
the close (R18) and under "may NOT commence" (not Production capture, R13). The database holds the same walls (migration ledger/0020).
"""
from django.db.models import OuterRef, Subquery

from formdefs.models import FormItem
from rules import morning as R

from .models import CaSignoff, CorrectiveAction, LedgerEvent, Reading
from .state import STATE_HOOKS, entries_in_order
from .sync import SA, Reject, _record_for, handler, text


def _iso(t):
    return t.astimezone(SA).isoformat(timespec="seconds") if t else None


def _num(d):
    return None if d is None else format(d, "f")


def current_reading_entry(rec, item_key, slot):
    """The entry that holds the answer to item#slot NOW (the latest applied one), or None."""
    last = None
    for e in entries_in_order(rec, part="morning"):
        if e.item_key == item_key and e.slot == slot:
            last = e
    return last


@handler("ca.record")
def ca_record(ctx, permission):
    p = ctx.m["payload"]
    if set(p) - {"item_key", "slot", "action", "person_responsible"} or not isinstance(p.get("item_key"), str) \
            or not isinstance(p.get("slot"), int) or isinstance(p.get("slot"), bool):
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    item = FormItem.objects.filter(form_version_id=rec.form_version_id, item_key=p["item_key"]).first()
    if item is None or item.kind != "reading" or not (item.details or {}).get("corrective_action"):
        raise Reject("ca_not_applicable")
    e = current_reading_entry(rec, item.item_key, p["slot"])
    rd = Reading.objects.filter(entry_id=e.entry_id).first() if e is not None else None
    if rd is None or rd.result != "out":
        raise Reject("ca_not_applicable")               # R21: only on a reading the SERVER judged OUT
    action, person = text(p.get("action") or "", 2000).strip(), text(p.get("person_responsible") or "", 120).strip()
    if not action or not person:
        raise Reject("ca_missing")
    ca = CorrectiveAction.objects.create(message_id=ctx.mid, record=rec, entry=e, item_key=item.item_key, slot=p["slot"], action=action,
                                         person_responsible=person, recorded_by=ctx.person)
    return {"ca_id": str(ca.ca_id)}


@handler("ca.signoff")
def ca_signoff(ctx, permission):
    p = ctx.m["payload"]
    if set(p) - {"ca_id", "ca_message_id", "recheck_value"} or not (isinstance(p.get("ca_id"), str) or isinstance(p.get("ca_message_id"), str)):
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    try:
        qs = CorrectiveAction.objects.filter(record=rec)
        # an offline phone names its own ca.record message (it cannot know the server's number)
        ca = qs.filter(pk=p["ca_id"]).first() if isinstance(p.get("ca_id"), str) else qs.filter(message_id=p["ca_message_id"]).first()
    except Exception:
        ca = None
    if ca is None:
        raise Reject("ca_missing")                      # R22: a sign-off needs its corrective action
    if CaSignoff.objects.filter(ca=ca).exists():
        raise Reject("signoff_done")                    # once per corrective action
    extra = {}
    raw = p.get("recheck_value")
    if raw is not None and str(raw).strip() != "":
        canon, err = R.parse_reading(text(str(raw), 40), R.MAX_DECIMALS)      # a NEW reading: the capture cap (D7) applies
        if err:
            raise Reject(err)
        rd = Reading.objects.get(entry_id=ca.entry_id)
        extra = {"recheck_value": canon, "recheck_limit": rd.limit_num, "recheck_direction": rd.direction,
                 "recheck_result": R.judge(canon, rd.direction, rd.limit_num)}
    s = CaSignoff.objects.create(ca=ca, record=rec, message_id=ctx.mid, signed_by=ctx.person, **extra)
    s.refresh_from_db()
    return {"ca_id": str(ca.ca_id), "signed_at": _iso(s.signed_at), "recheck_result": s.recheck_result or None}


def ca_state(rec, out):
    """Per reading: the latest corrective action and its sign-off; ca_open = OUT readings (of items with corrective action) whose latest
    corrective action is not signed off, or that have none (shown to the manager; no deadline, no block)."""
    seq = LedgerEvent.objects.filter(record_id=rec.pk, event_type="corrective_action", ref_id=OuterRef("ca_id")).values("chain_seq")[:1]
    latest = {}
    for c in (CorrectiveAction.objects.filter(record=rec).select_related("recorded_by").annotate(chain_seq=Subquery(seq)).order_by("chain_seq")):
        latest[f"{c.item_key}#{c.slot}"] = c
    view = {}
    for k, c in latest.items():
        s = CaSignoff.objects.filter(ca=c).select_related("signed_by").first()
        view[k] = {"ca_id": str(c.ca_id), "message_id": str(c.message_id), "action": c.action, "person_responsible": c.person_responsible,
                   "by": c.recorded_by.display_name, "at": _iso(c.recorded_at),
                   "signed": {"by": s.signed_by.display_name, "at": _iso(s.signed_at), "recheck_value": _num(s.recheck_value),
                              "recheck_result": s.recheck_result or None} if s else None}
    ca_items = {i.item_key for i in FormItem.objects.filter(form_version_id=rec.form_version_id, kind="reading") if (i.details or {}).get("corrective_action")}
    open_n = 0
    if ca_items:
        cur = {}
        for e in entries_in_order(rec, part="morning"):
            if e.item_key in ca_items:
                cur[f"{e.item_key}#{e.slot}"] = e
        for k, e in cur.items():
            rd = Reading.objects.filter(entry_id=e.entry_id).first()
            if rd is not None and rd.result == "out":
                c = latest.get(k)
                if c is None or c.entry_id != e.entry_id or k not in view or view[k]["signed"] is None:
                    open_n += 1
    out["corrective_actions"] = view
    out["ca_open"] = open_n


STATE_HOOKS.append(ca_state)
