"""Item 7 message types: decision.record, resolution.record, nc.raise, line.release (R7 to R11, R15).

The program checks first so the phone gets a plain reason; the database refuses the same things on its own
(migration 0004) in case the program has a bug.
"""
import datetime
import uuid

from django.db.models import Count

from rules import morning as R

from . import car, redecision
from .deviation import record_if_short
from .models import Decision, DecisionResolution, LedgerEvent, LineHold, LineRelease, MessageReceipt, MorningClose, NonConformance
from .state import morning_evaluation
from .sync import SA, Reject, _record_for, handler, text

# Area codes: "DE" (Dispatch) is the only one seen on McAuley's NCR register; the others are the demo's (made up).
AREA_CODE = {"Lairage": "LA", "Slaughter floor": "SF", "Stunning": "ST", "Bleeding": "BL", "Evisceration": "EV", "Carcass wash": "CW",
             "Chiller": "CH", "Cut-up": "CU", "Dispatch": "DE", "Other": "OT"}
LEVELS = ("Minor", "Major", "Critical")


def open_holds(rec):
    return LineHold.objects.filter(record=rec, release__isnull=True)


def latest_decision(rec):
    return Decision.objects.filter(record=rec).order_by("-decision_seq").first()


# ---- a stop recorded AFTER the Morning was closed (Louis, 14 Nov 2026; Fable r3 P2-3, P2-4). Read from the ledger's own numbers. ----
def _close_seq(rec):
    e = LedgerEvent.objects.filter(record_id=rec.pk, event_type="morning_close").first()
    return e.chain_seq if e else None


def _decision_seqs(rec):
    return {e.ref_id: e.chain_seq for e in LedgerEvent.objects.filter(record_id=rec.pk, event_type="decision")}


def is_post_close_stop(rec, d, close_seq=None, seqs=None):
    close_seq = _close_seq(rec) if close_seq is None else close_seq
    if d is None or d.verdict != "not" or close_seq is None:
        return False
    seqs = _decision_seqs(rec) if seqs is None else seqs
    return seqs.get(d.decision_id, 0) > close_seq


def _resolved(d):
    return DecisionResolution.objects.filter(decision=d).exists()


def morning_outcome(rec):
    """The Morning's OWN decision: the latest decision that is not a stop recorded after the close (the signed decision, or the ONE
    more MAY after an approved correction). A stop after the close is its own line (Fable r3 P2-3)."""
    cs, seqs = _close_seq(rec), _decision_seqs(rec)
    for d in Decision.objects.filter(record=rec).order_by("-decision_seq"):
        if not is_post_close_stop(rec, d, cs, seqs):
            return d
    return None


def lock_decision(rec):
    """The decision the Production lock reads (R13), the same rule as the database's imi_lock_verdict (ledger/0023): the latest
    decision; but when that is a RESOLVED stop after the close, the Morning's own decision (morning_outcome) counts again. Only the
    latest decision can be resolved (R11), so resolving the latest stop after the close resolves every stop after the close."""
    d = latest_decision(rec)
    if d is not None and is_post_close_stop(rec, d) and _resolved(d):
        return morning_outcome(rec)
    return d


def stops_after_close(rec):
    cs = _close_seq(rec)
    if cs is None:
        return []
    seqs = _decision_seqs(rec)
    closer = MorningClose.objects.filter(record=rec).values_list("closed_by_id", flat=True).first()
    out = []
    for d in Decision.objects.filter(record=rec).select_related("decided_by").order_by("decision_seq"):
        if not is_post_close_stop(rec, d, cs, seqs):
            continue
        flags = []                                     # never a refusal: shown to the regional manager (Fable r3 P2-3)
        if d.decided_at.astimezone(SA).date() > rec.record_date:
            flags.append("recorded on a later day than the record")
        if closer is not None and d.decided_by_id != closer:
            flags.append("by another inspector than the one who closed the Morning")
        v = decision_view(d)
        out.append({**v, "flags": flags})
    return out


def _blank(s):
    return s is None or str(s).strip() == ""


@handler("decision.record")
def decision_record(ctx, permission):
    p = ctx.m["payload"]
    if set(p) - {"verdict", "reasons", "phone_facts_hash"} or p.get("verdict") not in ("may", "not"):
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    reasons = text(p.get("reasons") or "", 4000)
    form, values, ev = morning_evaluation(rec)
    if MorningClose.objects.filter(record=rec).exists() and p["verdict"] == "may":
        # A closed Morning: a MAY only as the ONE more decision after an approved correction (Louis, 13 Nov 2026); the database holds it too.
        # A stop (NOT) is never refused on a closed Morning (Codex r2 D; Louis, 13 Nov 2026: "a stop is never refused, information always
        # flows in"): it is recorded as a new decision AFTER the close. Nothing already recorded changes and the Morning stays closed.
        if not redecision.info(rec, R.facts_hash(form, rec.abattoir.chiller_count, values))["allowed"]:
            raise Reject("record_closed")
    ph = p.get("phone_facts_hash")
    now_hash = R.facts_hash(form, rec.abattoir.chiller_count, values)
    picture_differs = bool(ph) and ph != now_hash
    if p["verdict"] == "may":
        # D2 (13 Nov 2026) and the Codex round 1 appendix: a MAY is made on facts the inspector SAW. It must carry the phone's
        # fingerprint, and the fingerprint must be the server's: otherwise it is refused exactly as the close is, and the inspector
        # sees the server's facts and decides again.
        if not (isinstance(ph, str) and ph):
            raise Reject("facts_hash_required")
        if picture_differs:
            raise Reject("decision_out_of_date")
    # Louis, 13 Nov 2026 (D2, changed): a "may NOT commence" (a stop) is NEVER refused because the phone's picture is old, and it
    # needs no fingerprint: information must always flow into the system. It is stored against the server's own facts, and the
    # phone is told its picture differed (`phone_view_differs`), so it looks at the server's answers.
    code = R.decide_check(p["verdict"], reasons, ev)
    if code:
        raise Reject(code, missing=ev["missing"] + ev["am_missing"], fails=ev["fails"])
    prev = latest_decision(rec)
    if p["verdict"] == "may":
        # R9 (a MAY refused while a Critical holds the line) was REMOVED on 13 Nov 2026 (Louis): a Critical gates nothing.
        if prev is not None and prev.verdict == "not" and not DecisionResolution.objects.filter(decision=prev).exists():
            raise Reject("needs_resolution")                                     # R10
    d = Decision.objects.create(message_id=ctx.mid, record=rec, decision_seq=0, verdict=p["verdict"], reasons=reasons.strip(),
                                facts_hash=now_hash,
                                fails_count=len(ev["fails"]), missing_count=len(ev["missing"]) + len(ev["am_missing"]),   # 0 for every MAY (R7)
                                decided_by=ctx.person, decided_at=ctx.entered)
    d.refresh_from_db()
    # Louis, 14 Nov 2026: fewer complete readings than the site's own number is a deviation; the regional manager is alerted (same
    # transaction). In practice a stop, because a MAY needs a complete Morning. It never refuses the decision.
    record_if_short(rec, ev, "ledger_decision", d.decision_id)
    out = {"decision_id": str(d.decision_id), "decision_seq": d.decision_seq, "verdict": d.verdict,
           "decided_at": d.decided_at.astimezone(SA).isoformat(timespec="seconds"), "facts_hash": d.facts_hash,
           "warnings": ["phone_view_differs"] if picture_differs else []}
    return out


@handler("resolution.record")
def resolution_record(ctx, permission):
    p = ctx.m["payload"]
    if set(p) - {"text"}:
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    t = text(p.get("text") or "", 4000)
    prev = latest_decision(rec)
    if prev is None or prev.verdict != "not" or DecisionResolution.objects.filter(decision=prev).exists():
        raise Reject("resolution_not_applicable")
    if MorningClose.objects.filter(record=rec).exists() and not is_post_close_stop(rec, prev):
        raise Reject("record_closed")          # a closed Morning: only a stop recorded AFTER the close is resolved (Louis, 14 Nov 2026)
    # (no refusal for an open Critical: Louis, 13 Nov 2026)
    if _blank(t):
        raise Reject("reasons_required")
    r = DecisionResolution.objects.create(decision=prev, record=rec, message_id=ctx.mid, resolution_text=t.strip(), resolved_by=ctx.person,
                                          resolved_at_device=ctx.entered)
    r.refresh_from_db()
    return {"decision_id": str(prev.decision_id), "resolved_at": r.resolved_at.astimezone(SA).isoformat(timespec="seconds")}


@handler("nc.raise")
def nc_raise(ctx, permission):
    p = ctx.m["payload"]
    if set(p) - {"area", "category", "level", "description", "immediate_action"} - car.RAISE_DETAIL_KEYS:
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    if p.get("level") not in LEVELS or p.get("area") not in AREA_CODE:
        raise Reject("bad_answer")
    desc, imm = text(p.get("description") or "", 4000), text(p.get("immediate_action"), 4000)
    cat = text(p.get("category") or "", 60)
    if _blank(desc) or (p["level"] != "Minor" and _blank(imm)):
        raise Reject("reasons_required")
    details = car.parse_raise_details(p)          # A1: only a malformed value is refused; dates and recipients are flagged (R-N2, R-N3)
    car_no = car.next_car_number(rec, AREA_CODE[p["area"]])            # A2: per abattoir + RECORD date, never refused (ledger/0031)
    nc = NonConformance.objects.create(message_id=ctx.mid, record=rec, car_number=car_no, area=p["area"], category=cat.strip(), level=p["level"],
                                       description=desc.strip(), immediate_action=(imm or "").strip() or None, raised_by=ctx.person,
                                       raised_at=ctx.entered)
    det = car.write_raise_details(ctx, rec, nc, details)      # the same transaction as the built row (A1)
    hold = LineHold.objects.filter(nc=nc).first()
    return {"nc_id": str(nc.nc_id), "car_number": car_no, "level": nc.level, "hold_id": str(hold.hold_id) if hold else None,
            "recipient_type": det.recipient_type, "flags": list(det.date_flags) + list(det.flags)}


@handler("line.release")
def line_release(ctx, permission):
    p = ctx.m["payload"]
    if set(p) - {"hold_id", "nc_message_id", "reason"} or not (isinstance(p.get("hold_id"), str) or isinstance(p.get("nc_message_id"), str)):
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    try:
        if isinstance(p.get("hold_id"), str):
            hold = open_holds(rec).filter(pk=p["hold_id"]).first()
        else:   # an offline phone names the nc.raise message that made the hold (it cannot know the server's hold number)
            hold = open_holds(rec).filter(nc__message_id=p["nc_message_id"]).first()
    except Exception:
        hold = None
    if hold is None:
        raise Reject("hold_not_open")
    reason = text(p.get("reason") or "", 4000)
    if _blank(reason):
        raise Reject("reasons_required")
    LineRelease.objects.create(hold=hold, record=rec, message_id=ctx.mid, reason=reason.strip(), released_by=ctx.person)
    return {"hold_id": str(hold.hold_id), "car_number": hold.nc.car_number}


# ---------------- the record's Morning, as the server sees it ----------------
def _iso(t):
    return t.astimezone(SA).isoformat(timespec="seconds") if t else None


def decision_view(d):
    if d is None:
        return None
    res = getattr(d, "resolution", None) if DecisionResolution.objects.filter(decision=d).exists() else None
    return {"decision_id": str(d.decision_id), "decision_seq": d.decision_seq, "verdict": d.verdict, "reasons": d.reasons,
            "after_close": is_post_close_stop(d.record, d),
            "message_id": str(d.message_id), "facts_hash": d.facts_hash,
            "decided_by": d.decided_by.display_name, "decided_at": _iso(d.decided_at), "received_at": _iso(d.received_at),
            "resolution": {"text": res.resolution_text, "resolved_by": res.resolved_by.display_name, "resolved_at": _iso(res.resolved_at)}
            if res else None}


PHONE_OVERLAY_TYPES = ("decision.record", "resolution.record", "nc.raise", "line.release")


def accepted_message_ids(rec):
    """Codex round 1, finding 4: the message numbers of every decision, resolution, non-conformance and release the server has ACCEPTED for
    this record. The phone puts its own not-yet-answered actions on top of the server's picture, and drops an action from that overlay
    once its number is in this list (the server's picture then shows it)."""
    return [str(m) for m in MessageReceipt.objects.filter(record=rec, outcome="accepted", msg_type__in=PHONE_OVERLAY_TYPES)
            .order_by("received_at").values_list("message_id", flat=True)]


def morning_extra(rec, facts_hash, started):
    d = latest_decision(rec)                       # the latest decision of any kind (the phone's picture builds on it)
    o = morning_outcome(rec)                       # the Morning's own decision (Fable r3 P2-3): what the Morning's state says
    lk = lock_decision(rec)                        # what the Production lock reads (R13)
    stale = o is not None and o.facts_hash != facts_hash
    stops = stops_after_close(rec)
    from .carcorrect import corrected_critical_open, critical_open, current
    # A9 (N2): "Critical open" is WORKED OUT (the built hold, the built release and the level corrections, in chain order): a hold whose
    # Critical the regional manager lowered is not shown; a Critical made by his correction is shown (no hold, so nothing to release).
    holds = [{"hold_id": str(h.hold_id), "nc_message_id": str(h.nc.message_id), "car_number": h.nc.car_number, "area": current(h.nc).area,
              "description": current(h.nc).description, "opened_at": _iso(h.opened_at)}
             for h in open_holds(rec).select_related("nc").order_by("opened_at") if critical_open(h.nc)]
    holds += corrected_critical_open(rec)
    if o is None:
        st = "in_progress" if started else "not_started"
    elif stale:
        st = "out_of_date"
    else:
        st = "decided_may" if o.verdict == "may" else "decided_not"
    return {"decision": decision_view(d), "morning_outcome": decision_view(o), "stops_after_close": stops,
            "stop_after_close_open": d is not None and is_post_close_stop(rec, d) and not _resolved(d),
            "out_of_date": stale, "instruction_active": lk is not None and lk.verdict == "not",
            "needs_resolution": d is not None and d.verdict == "not" and not DecisionResolution.objects.filter(decision=d).exists(),
            "open_holds": holds, "morning_state": st, "accepted_message_ids": accepted_message_ids(rec),
            "non_conformances": [{"car_number": n.car_number, "level": n.level, "area": n.area, "description": n.description,
                                  "raised_at": _iso(n.raised_at)}
                                 for n in map(current, NonConformance.objects.filter(record=rec).order_by("car_number"))]}


def history(rec):
    ds = list(Decision.objects.filter(record=rec).order_by("decision_seq"))
    return [decision_view(d) for d in ds[:-1]]


# ---------------- Batch A, A3: issue the CAR (addendum 11 2.3 step 2) ----------------
@handler("nc.issue")
def nc_issue(ctx, permission):
    """Sent on the non-conformance's OWN day record (its chain), from any later day too; allowed after the close and under "may NOT
    commence" (follow-up steps are not Production capture, R13). Needs a connection: the number is the server's."""
    from .corrections import _signature
    from .models import NcDetail, NcIssue, Notification
    from people.models import Person
    p = ctx.m["payload"]
    if set(p) - car.ISSUE_KEYS:
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    nc = car.find_nc(rec, p)
    if nc is None:
        raise Reject("nc_unknown")
    if NcIssue.objects.filter(nc=nc).exists():
        raise Reject("already_issued")
    for hook in car.ISSUE_HOOKS:
        hook(ctx, rec, nc)
    rtype = p.get("recipient_type")
    if rtype is None:
        raise Reject("recipient_required")
    if rtype not in car.RECIPIENT_TYPES:
        raise Reject("malformed")
    name = (text(p.get("recipient"), 200) or "").strip()
    person = None
    rp = p.get("recipient_person_id")
    if rp is not None:
        if rtype != "fsa_staff" or not isinstance(rp, str) or not car.UUID_RE.match(rp):
            raise Reject("malformed")
        person = Person.objects.filter(pk=uuid.UUID(rp)).first()
        if person is None:
            raise Reject("recipient_required")
    det = NcDetail.objects.filter(pk=nc.pk).select_related("recipient_person").first()
    if det is not None and det.recipient_type == "fsa_staff":
        # Fable review 17 Nov 2026, P2-2: a CAR raised against FSA staff keeps that type and person at issue; another type or another
        # person is REFUSED (never silently changed: the signer sees the reason at once, an issue needs a signal, the CAR stays raised).
        if rtype != "fsa_staff" or (person is not None and det.recipient_person_id is not None and person.pk != det.recipient_person_id):
            raise Reject("recipient_type_changed")
        if person is None and det.recipient_person is not None:
            # A15 walk 5 fix (17 Nov 2026): the phone shows an FSA-staff recipient as the type only, so its issue never names the person;
            # the person named at the raise is kept (as the database's imi_car_recipient_person already does).
            person = det.recipient_person
    if person is not None and person.pk == ctx.person.pk:
        raise Reject("own_car")                         # Fable P2-2: the recipient never issues his own CAR (database: ledger/0090)
    if rtype == "abattoir" and not name:
        name = rec.abattoir.name                         # the abattoir itself, filled by the app
    if rtype == "fsa_staff" and not name and person is not None:
        name = "FSA staff member"
    if not name:
        raise Reject("recipient_required")
    due = car._date(p.get("due_on"))
    set_due = car.pre_issue_due(nc)                     # set at raise, or changed by the inspector before the issue (A6)
    if set_due is not None:
        if due is not None and due != set_due:
            raise Reject("due_date_fixed")              # a due date set before the issue is never changed at issue (P1-8)
        due = set_due
    if due is None:
        raise Reject("due_date_required")               # a CAR cannot be issued without a due date (P2-14); never the raise
    if p.get("car_hash") != car.car_hash(nc):
        raise Reject("car_out_of_date", car_hash=car.car_hash(nc))   # signed on exactly what was shown
    paper = (text(p.get("paper_car_no"), 40) or "").strip()
    png = _signature(p.get("signature_png"))
    done = car._done_on(p)
    content = car.sha({"shown": p["car_hash"], "recipient_type": rtype, "recipient": name,
                       "recipient_person": str(person.pk) if person else None, "due_on": due.isoformat(), "paper_car_no": paper})
    i = NcIssue.objects.create(nc=nc, record=rec, done_on_record=done, message_id=ctx.mid, issued_by=ctx.person, recipient_type=rtype,
                               recipient=name, recipient_person=person, due_on=due, paper_car_no=paper, signature_png=png,
                               shown_hash=p["car_hash"], content_hash=content)
    if person is not None and person.pk != ctx.person.pk:
        # 2.3.1: an FSA-staff recipient who is a user gets an in-app line (no e-mail). The number and the date only; no wording.
        Notification.objects.create(person=person, record=rec, text=f"A CAR ({nc.car_number}) was issued to you, due {due.isoformat()}.")
    out = {"car_number": nc.car_number, "issued": True, "due_on": due.isoformat(), "internal": rtype == "fsa_staff"}
    for hook in car.AFTER_ISSUE_HOOKS:
        out.update(hook(ctx, rec, nc, i) or {})
    return out


# ---------------- Batch A, A4: the recipient took note, and the recipient's reply typed by the inspector (addendum 11 2.3 steps 3, 4) ----------------
def _follow_up_date_flags(nc, d, ctx):
    from .models import NcDetail
    out = []
    if d is None:
        return out
    if d > ctx.entered.astimezone(SA).date():
        out.append("corrected_in_future")
    det = NcDetail.objects.filter(pk=nc.pk).first()
    observed = det.observed_on if det and det.observed_on else nc.record.record_date
    if d < observed:
        out.append("corrected_before_observed")
    return out


def _yes_no(v):
    if not isinstance(v, bool):
        raise Reject("malformed")
    return v


@handler("nc.reply")
def nc_reply(ctx, permission):
    """Never refused for its date, its round, or for arriving before the issue or after a close or withdrawal (R-N3, R-N4, N3): stored and
    flagged. Refused only when malformed or without root cause and corrective action (the phone never sends those)."""
    from .models import NcReply
    p = ctx.m["payload"]
    if set(p) - car.REPLY_KEYS:
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    nc = car.find_nc(rec, p)
    if nc is None:
        raise Reject("nc_unknown")
    rc, ca = text(p.get("root_cause") or "", 4000), text(p.get("corrective_action") or "", 4000)
    if _blank(rc) or _blank(ca):
        raise Reject("reasons_required")
    corrected_on = car._date(p.get("corrected_on"))
    by = (text(p.get("corrected_by"), 200) or "").strip()
    signed = _yes_no(p.get("signed_on_paper"))
    rn = car.round_of(p)
    extra = _follow_up_date_flags(nc, corrected_on, ctx)
    if car.is_recipient(ctx.person, nc):
        extra.append("typed_by_recipient")            # R5-D1: stored, flagged, does not count
    counts, flags = car.arrival(nc, rn, extra)
    r = NcReply.objects.create(nc=nc, record=rec, done_on_record=car._done_on(p), message_id=ctx.mid, entered_by=ctx.person,
                               root_cause=rc.strip(), corrective_action=ca.strip(), corrected_on=corrected_on, corrected_by=by,
                               signed_on_paper=signed, round_no=rn, counts=counts, flags=flags)
    return {"car_number": nc.car_number, "reply_id": str(r.reply_id), "counts": counts, "flags": flags}


@handler("nc.receipt")
def nc_receipt(ctx, permission):
    from .models import NcReceipt
    p = ctx.m["payload"]
    if set(p) - car.RECEIPT_KEYS:
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    nc = car.find_nc(rec, p)
    if nc is None:
        raise Reject("nc_unknown")
    rn = car.round_of(p)
    counts, flags = car.arrival(nc, rn)
    r = NcReceipt.objects.create(nc=nc, record=rec, done_on_record=car._done_on(p), message_id=ctx.mid, entered_by=ctx.person,
                                 received_by=(text(p.get("received_by"), 200) or "").strip(), received_on=car._date(p.get("received_on")),
                                 signed_on_paper=_yes_no(p.get("signed_on_paper")), round_no=rn, counts=counts, flags=flags)
    return {"car_number": nc.car_number, "receipt_id": str(r.receipt_id), "flags": flags}


# ---------------- Batch A, A6: the inspector's due date change (addendum 11 2.3 step 7, P1-8) ----------------
@handler("nc.due_change")
def nc_due_change(ctx, permission):
    """Only while the CAR's day record is open (Morning not closed) AND the CAR is not issued; after that the ARM or the RM (website)."""
    from .models import NcDueChange, NcIssue
    p = ctx.m["payload"]
    if set(p) - {"nc_id", "nc_message_id", "due_on", "reason", "done_on_record_id"}:
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    nc = car.find_nc(rec, p)
    if nc is None:
        raise Reject("nc_unknown")
    due = car._date(p.get("due_on"))
    reason = text(p.get("reason") or "", 4000)
    if due is None or _blank(reason):
        raise Reject("reasons_required")
    if car.withdrawal_of(nc):
        raise Reject("car_withdrawn")
    if NcIssue.objects.filter(nc=nc).exists():
        raise Reject("car_issued")
    if MorningClose.objects.filter(record=rec).exists():
        raise Reject("record_closed")
    NcDueChange.objects.create(nc=nc, record=rec, done_on_record=car._done_on(p), message_id=ctx.mid, changed_by=ctx.person,
                               by_role="inspector", round_no=0, due_on=due, reason=reason.strip())
    return {"car_number": nc.car_number, "due_on": due.isoformat()}


# ---------------- Batch A, A7: the inspector's check on site (addendum 11 2.3 step 5; D3, P1-4, N6d, R5-D1) ----------------
@handler("nc.check")
def nc_check(ctx, permission):
    """Effective yes/no; 'not effective' needs a new due date (the phone cannot send it without one; a malformed one is refused here)
    and starts a new round. Never refused for its round or its arrival; a check by the FSA-staff recipient himself does not count."""
    from decimal import Decimal
    from .models import NcCheck
    p = ctx.m["payload"]
    if set(p) - car.CHECK_KEYS or not isinstance(p.get("effective"), bool):
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    nc = car.find_nc(rec, p)
    if nc is None:
        raise Reject("nc_unknown")
    new_due = car._date(p.get("new_due_on"))
    if not p["effective"] and new_due is None:
        raise Reject("due_date_required")
    note = (text(p.get("note"), 4000) or "").strip()
    rv = rl = None
    rd = rr = ""
    if p.get("recheck_value") is not None:
        canon, err = R.parse_reading(text(p.get("recheck_value"), 40) or "", R.MAX_DECIMALS)
        lim, err2 = R.parse_reading(text(p.get("recheck_limit"), 40) or "", R.MAX_DECIMALS)
        if err or err2 or p.get("recheck_direction") not in ("max", "min"):
            raise Reject("malformed")
        rv, rl, rd = Decimal(canon), Decimal(lim), p["recheck_direction"]
        rr = R.judge(canon, rd, lim)
    rn = car.round_of(p)
    extra = ["typed_by_recipient"] if car.is_recipient(ctx.person, nc) else []
    counts, flags = car.arrival(nc, rn, extra)
    if "arrived_before_issue" in flags:
        counts = False                    # Fable P3-3: a check before the issue is stored and flagged; it never starts round 2 at issue
    if car.counting_reply(nc, rn) is None:            # fix batch 4, item 5a (the vet's rule, Fable part 2 P2-1): nothing to check yet in
        counts, flags = False, flags + ["check_before_reply"]       # this round: stored, flagged, never counts (database: IMIF6)
    from .vetcheck import vet_check_counts_in          # A14 (Louis): in the same round the vet's check counts over the inspector's
    if counts and vet_check_counts_in(nc, rn):
        counts, flags = False, flags + ["vet_check_counts"]
    c = NcCheck.objects.create(nc=nc, record=rec, done_on_record=car._done_on(p), message_id=ctx.mid, entered_by=ctx.person,
                               effective=p["effective"], note=note, new_due_on=None if p["effective"] else new_due, recheck_value=rv,
                               recheck_limit=rl, recheck_direction=rd, recheck_result=rr, round_no=rn, counts=counts, flags=flags)
    out = {"car_number": nc.car_number, "check_id": str(c.check_id), "counts": counts, "flags": flags,
           "round_no": car.current_round_no(nc)}
    if rr:
        out["recheck_result"] = rr
    return out
