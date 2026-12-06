"""Batch A part 2, item A9 (design addendum 11 v2.6, 2.3 step 8, 2.5, N2; D4, D5; Louis Q2): the regional manager's correction (72 hours since Louis, 19 Nov 2026)
of a CAR's wording AND level.

- Only the regional manager in scope (permission 'nc.correct_24h'), never the raiser, never the FSA-staff recipient; the database refuses
  the rest on its own (ledger/0061).
- Only within CORRECTION_WINDOW_HOURS (72; Louis 19 Nov 2026, it was 24) of the non-conformance REACHING THE SERVER, by SERVER time (the
  database's clock, the same one its guard reads, ledger/0150): 71 h 59 min accepted, 72 h 00 min refused. After that the screen offers
  "withdraw and raise a new CAR" (Louis, Q2). The permission keeps its old name 'nc.correct_24h' (a name only; never renamed).
- The built non-conformance row is never changed (R-N8): each correction is a new chained row holding the whole new wording; the wording
  it replaced is kept by the database (`previous`), shown to managers on the ledger view only, NEVER on a print, the register or the report.
- The corrected wording and level count everywhere (2.5): the prints, the register, the phone, the Morning report, the check-on-site rule.
- "Critical open" is worked out (N2) from the built hold, the built release and the `nc_critical_state` rows, in chain order.
- A Critical gates nothing (Louis, 13 Nov 2026): nothing here refuses or holds any recording.
- The inspector who raised (and the one who issued) gets an in-app line; no e-mail; no person's name in it.
"""
import copy

from django.db import connection
from rest_framework.views import APIView

from . import car
from .carviews import CAR_STATE_HOOKS, PRINT_HOOKS, REGISTER_HOOKS, _manager_car_action
from .sync import SA, SQLSTATE_REASONS

SQLSTATE_REASONS.update({"IMI9A": "correction_window_closed", "IMI9B": "nothing_changed"})

CORRECTABLE = ("area", "category", "level", "description", "immediate_action", "clause")
MAX_LEN = {"area": 40, "category": 60, "description": 4000, "immediate_action": 4000, "clause": 120}
OFFER = "withdraw_and_raise_new"          # what the screen offers once the correction window is over (Louis, Q2)
# Louis 19 Nov 2026: correction window 72 hours ("can be longer, inspector or vet determines this"; asked to confirm: "72 hours"). ONE
# number for every CAR, counted from when FSA received the CAR. The database guard holds the same number (ledger/0150; a test checks the
# two agree at the boundary). A per-CAR choice by the issuing inspector or vet is NOT built (a possible later change).
CORRECTION_WINDOW_HOURS = 72


# ---------------- the CAR's wording now ----------------
def corrections(nc):
    from .models import NcWordingCorrection
    b = car._bulk(nc)
    if b is not None and hasattr(b, "corrections"):
        return b.corrections.get(nc.pk, [])
    return list(NcWordingCorrection.objects.filter(nc_id=nc.pk).order_by("correction_no"))


def _row_wording(x):
    return {"area": x.area, "category": x.category, "level": x.level, "description": x.description,
            "immediate_action": x.immediate_action, "clause": x.clause}


def raised_wording(nc):
    raised = getattr(nc, "_a9_raised", None)
    if raised is not None:
        return dict(raised)
    det = car._detail_of(nc)
    return {"area": nc.area, "category": nc.category, "level": nc.level, "description": nc.description,
            "immediate_action": nc.immediate_action, "clause": det.clause if det else ""}


def wording(nc):
    """The CURRENT wording (2.5: the corrected level counts everywhere): the latest correction, else the raise."""
    w = getattr(nc, "_a9_wording", None)
    if w is not None:
        return dict(w)
    cs = corrections(nc)
    return _row_wording(cs[-1]) if cs else raised_wording(nc)


def current(nc):
    """A read-only copy of the non-conformance carrying the CURRENT wording, so every print, list and rule reads one picture. Never saved
    (the built row is append-only and refuses a change anyway)."""
    if getattr(nc, "_a9_wording", None) is not None:
        return nc
    raised = raised_wording(nc)
    w = wording(nc)
    p = copy.copy(nc)
    for k in ("area", "category", "level", "description", "immediate_action"):
        setattr(p, k, w[k])
    p._a9_wording, p._a9_raised = w, raised
    return p


def level_of(nc):
    return wording(nc)["level"]


# ---------------- "Critical open", worked out (N2) ----------------
def critical_open(nc):
    """The latest, in chain order, of: the built hold (open, at a Critical raise), the built release (closed by the inspector), the
    level corrections' `nc_critical_state` rows, and (Fable part 2 P3-2, Louis 18 Nov 2026) the `nc_critical_end` row the database writes
    when the CAR is closed or withdrawn while its Critical is open by a correction. A built release on a CAR already closed by a correction
    is stored and changes nothing. The same rule as the database's `imi_car_critical_open_by_correction` (ledger/0121)."""
    from .models import LedgerEvent, LineHold, LineRelease, NcCriticalEnd, NcCriticalState
    b = car._bulk(nc)
    if b is not None:                                   # fix batch 4 (register speed): the same rule on rows read in bulk
        k = _critical_bulk(b)
        hold, states = k["hold"].get(nc.pk), k["states"].get(nc.pk, [])
        if hold is None and not states:
            return False
        released = hold is not None and hold.pk in k["released"]
        ends = k["ends"].get(nc.pk, [])

        def seq(et, ref):
            return k["seq"].get((et, ref), 0)
    else:
        hold = LineHold.objects.filter(nc_id=nc.pk).first()
        states = list(NcCriticalState.objects.filter(nc_id=nc.pk))
        if hold is None and not states:
            return False

        def seq(et, ref):
            return LedgerEvent.objects.filter(event_type=et, ref_id=ref).values_list("chain_seq", flat=True).first() or 0
        released = hold is not None and LineRelease.objects.filter(hold=hold).exists()
        ends = list(NcCriticalEnd.objects.filter(nc_id=nc.pk)) if states else []   # an end row exists only after a state row
    events = []
    if hold is not None:
        events.append((seq("non_conformance", nc.pk), True))
        if released:
            events.append((seq("line_release", hold.pk), False))
    events += [(seq("nc_critical_state", s.state_id), s.state == "open") for s in states]
    if states:
        events += [(seq("nc_critical_end", e.end_id), False) for e in ends]
    return max(events)[1]


def _critical_bulk(b):
    """The rows `critical_open` reads, for every CAR of a bulk read, in five queries (made once per bulk read)."""
    k = getattr(b, "critical", None)
    if k is not None:
        return k
    from .models import LedgerEvent, LineHold, LineRelease, NcCriticalEnd, NcCriticalState
    ids = list(b.ids)
    k = {"hold": {}, "states": {}, "ends": {}, "seq": {}}
    for h in LineHold.objects.filter(nc_id__in=ids).order_by("pk"):
        k["hold"].setdefault(h.nc_id, h)
    k["released"] = set(LineRelease.objects.filter(hold_id__in=[h.pk for h in k["hold"].values()]).values_list("hold_id", flat=True))
    for s in NcCriticalState.objects.filter(nc_id__in=ids):
        k["states"].setdefault(s.nc_id, []).append(s)
    for e in NcCriticalEnd.objects.filter(nc_id__in=list(k["states"])):
        k["ends"].setdefault(e.nc_id, []).append(e)
    refs = (list(k["hold"]) + [h.pk for h in k["hold"].values()] + [s.state_id for v in k["states"].values() for s in v]
            + [e.end_id for v in k["ends"].values() for e in v])
    if refs:
        for et, ref, sq in (LedgerEvent.objects.filter(event_type__in=["non_conformance", "line_release", "nc_critical_state", "nc_critical_end"],
                                                       ref_id__in=refs).order_by("pk").values_list("event_type", "ref_id", "chain_seq")):
            k["seq"].setdefault((et, ref), sq)
    b.critical = k
    return k


def corrected_critical_open(rec):
    """The Criticals of this day that are open BECAUSE of a level correction and not in the built open-hold list (no hold: raised below
    Critical; or the hold was released before the level went down and up again). No hold, so nothing for the phone to release."""
    from .models import LineHold, LineRelease, NcCriticalState, NonConformance
    ids = set(NcCriticalState.objects.filter(record=rec).values_list("nc_id", flat=True))
    out = []
    for nc in NonConformance.objects.filter(pk__in=ids).order_by("raised_at"):
        hold = LineHold.objects.filter(nc=nc).first()
        if hold is not None and not LineRelease.objects.filter(hold=hold).exists():
            continue                                    # already in the built list (worked out there)
        if critical_open(nc):
            w = wording(nc)
            out.append({"hold_id": None, "nc_message_id": str(nc.message_id), "car_number": nc.car_number, "area": w["area"],
                        "description": w["description"], "opened_at": None, "opened_by_correction": True})
    return out


# ---------------- what the prints, the register and the phone show ----------------
def _date(t):
    return t.astimezone(SA).date().isoformat()


def revision(nc):
    """D5, P1-7, N6c: a correction made AFTER the issue re-prints the CAR with the same number, "Revision n"."""
    after = [c for c in corrections(nc) if c.after_issue]
    if not after:
        return None
    iss = car.issue_of(nc)                              # fix batch 4: from the bulk rows inside the register
    n, on = len(after), _date(after[-1].recorded_at)
    issued = _date(iss.issued_at) if iss else "-"
    return {"n": n, "revised_on": on, "issued_on": issued,
            "text": f"Revision {n}. Revised on {on}, by the regional manager. Issued and signed by the inspector on {issued}."}


def level_change(nc):
    """D4: a level change is shown on the register ("level changed by the regional manager on (date)")."""
    changed = [c for c in corrections(nc) if c.level != (c.previous or {}).get("level")]
    if not changed:
        return None
    on = _date(changed[-1].recorded_at)
    return {"on": on, "raised_as": raised_wording(nc)["level"], "text": f"level changed by the regional manager on {on}"}


def _print_correction(nc, out, viewer, external):
    r = revision(nc)
    out["revision"] = r
    if r:
        out["marks"].insert(0, r["text"])


def _register_correction(nc, row, viewer, external):
    cs = corrections(nc)
    lc = level_change(nc)
    row["N5_note"] = lc["text"] if lc else ""
    row["wording"] = wording(nc)                        # the CURRENT wording only (the correction form starts from it)
    row["critical_open"] = critical_open(nc)
    row["corrections"] = len(cs)
    if cs:                                              # 2.4: "wording corrected" is a flag for the managers (the register is theirs)
        r = revision(nc)
        row["flags"] = list(row["flags"]) + ["wording_corrected"]
        row["flag_texts"] = list(row["flag_texts"]) + [f"corrected by the regional manager on {_date(cs[-1].recorded_at)}"
                                                       + (f" (Revision {r['n']})" if r else "")]


def _state_correction(nc, c):
    """The phone's minimum: "corrected by the regional manager" with the NEW wording (the card already shows the current wording)."""
    cs = corrections(nc)
    r = revision(nc) if cs else None
    c["corrected"] = ({"text": f"Corrected by the regional manager on {_date(cs[-1].recorded_at)}" + (f" (Revision {r['n']})" if r else "") + ".",
                       "revision": r["n"] if r else None} if cs else None)
    c["critical_open"] = critical_open(nc)


PRINT_HOOKS.append(_print_correction)
REGISTER_HOOKS.append(_register_correction)
CAR_STATE_HOOKS.append(_state_correction)


def ledger_line(event_type, ref):
    """The ledger view (managers, 'ledger.read'): the hidden history (2.7: "the ledger view shows hidden wording history to managers").
    Wording only; never a recipient's name."""
    from .models import NcCriticalEnd, NcCriticalState, NcWordingCorrection
    if event_type == "nc_critical_end":                 # P3-2: the CAR's close or withdrawal ended a Critical made by a correction
        e = NcCriticalEnd.objects.filter(pk=ref).select_related("nc").first()
        return f"CAR {e.nc.car_number}: Critical open ended ({e.reason})" if e else "Critical open ended (row missing)"
    if event_type == "nc_critical_state":
        s = NcCriticalState.objects.filter(pk=ref).select_related("nc").first()
        return (f"CAR {s.nc.car_number}: Critical {'open' if s.state == 'open' else 'closed'} ({s.reason})" if s
                else "Critical state (row missing)")
    c = NcWordingCorrection.objects.filter(pk=ref).select_related("nc").first()
    if c is None:
        return "CAR correction (row missing)"
    was = c.previous or {}
    now = _row_wording(c)
    diff = [f"{k.replace('_', ' ')}: '{was.get(k) or ''}' -> '{now[k] or ''}'" for k in CORRECTABLE if (was.get(k) or "") != (now[k] or "")]
    return (f"CAR {c.nc.car_number} corrected by the regional manager (correction {c.correction_no}"
            + (", after the issue" if c.after_issue else "") + f"): {'; '.join(diff)}; reason: {c.reason}")


# ---------------- the correction window (CORRECTION_WINDOW_HOURS), by server time ----------------
def window(nc):
    """(arrived, closes_at, still_open) by the DATABASE's clock, the one its guard reads (ledger/0061)."""
    with connection.cursor() as cur:
        cur.execute("SELECT r.received_at, r.received_at + make_interval(hours => %s), now() < r.received_at + make_interval(hours => %s)"
                    " FROM ledger_messagereceipt r WHERE r.message_id = %s", [CORRECTION_WINDOW_HOURS, CORRECTION_WINDOW_HOURS, str(nc.message_id)])
        row = cur.fetchone()
    return row if row else (None, None, False)


def _iso(t):
    return t.astimezone(SA).isoformat(timespec="seconds") if t else None


def correction_refusal(person, nc, status=None):
    """The rules of the correction that do not depend on what is typed, in the route's order: not on a withdrawn or closed CAR; never the
    raiser, never the FSA-staff recipient; only within the correction window (CORRECTION_WINDOW_HOURS, the database's clock). None = allowed. P3 register C (19 Nov 2026):
    the ONE rule the correct route (below) and the register's `correction_open` both use, so the screen never offers a button the server
    then refuses. (The route's scope check, 'nc.correct_24h' in scope, is applied by both as well.)"""
    from .carneeds import window_open
    st = status or car.car_status(nc)["status"]
    if st in ("withdrawn", "closed"):
        return f"car_{st}"
    if nc.raised_by_id == person.pk or car.is_recipient(person, nc):
        return "own_car"
    if not window_open(nc):
        return "correction_window_closed"
    return None


def _correct(person, nc, d, receipt):
    from .decisions import AREA_CODE, LEVELS
    from .models import NcIssue, NcWordingCorrection, Notification
    if set(d) - set(CORRECTABLE) - {"reason"}:
        raise car.Reject("malformed")
    for k, v in d.items():
        if v is not None and not isinstance(v, str):
            raise car.Reject("malformed")
    reason = (d.get("reason") or "").strip()
    if not reason or len(reason) > 4000:
        raise car.Reject("reasons_required")
    was = wording(nc)
    new = {k: ((d[k] or "").strip() if k in d else was[k]) for k in CORRECTABLE}
    new["immediate_action"] = (new["immediate_action"] or "").strip() or None
    new["clause"] = new["clause"] or ""
    if new["level"] not in LEVELS or new["area"] not in AREA_CODE or not new["description"] or not new["category"]:
        raise car.Reject("malformed")
    if any(len(new[k] or "") > n for k, n in MAX_LEN.items()):
        raise car.Reject("malformed")
    if new["level"] != "Minor" and not new["immediate_action"]:
        raise car.Reject("immediate_action_required")       # 2.5 Minor -> Major / Critical: the RM types it in the same correction
    if new == {**was, "immediate_action": (was["immediate_action"] or "").strip() or None, "clause": was["clause"] or ""}:
        raise car.Reject("nothing_changed")
    code = correction_refusal(person, nc)
    if code == "correction_window_closed":
        arrived, closes, _ = window(nc)
        raise car.Reject(code, offer=OFFER, arrived_at=_iso(arrived), window_closed_at=_iso(closes))
    if code:
        raise car.Reject(code)
    c = NcWordingCorrection.objects.create(nc=nc, record=nc.record, message=receipt({"nc": str(nc.pk), **d}), corrected_by=person,
                                           reason=reason, **new)
    c.refresh_from_db()                                       # correction_no, previous, after_issue: written by the database
    level_note = f": level {was['level']} to {new['level']}" if was["level"] != new["level"] else ""
    rev = revision(nc)
    text = (f"CAR {nc.car_number} was corrected by the regional manager on {_date(c.recorded_at)}{level_note}."
            + (f" Revision {rev['n']}: re-print it with the new wording." if rev else ""))
    told = {nc.raised_by_id}
    iss = NcIssue.objects.filter(nc_id=nc.pk).first()
    if iss is not None:
        told.add(iss.issued_by_id)
    for pid in told:                                          # in-app only (no e-mail); the number, the level and the date, no names
        Notification.objects.create(person_id=pid, record=nc.record, text=text)
    return {"car_number": nc.car_number, "correction_no": c.correction_no, "level": new["level"], "level_changed": bool(level_note),
            "revision": rev["n"] if rev else None, "critical_open": critical_open(nc)}


class CarCorrectView(APIView):
    """POST: the regional manager's correction (wording and level) within CORRECTION_WINDOW_HOURS. Refused after it with the offer to withdraw the CAR
    and have a new one raised (Louis, Q2)."""
    http_method_names = ["post", "options"]
    required_permission = "nc.correct_24h"

    def post(self, request, record_id, nc_id):
        return _manager_car_action(request, record_id, nc_id, "nc.correct_24h", "nc_correct", _correct)
