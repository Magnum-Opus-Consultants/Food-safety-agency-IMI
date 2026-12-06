"""Batch A part 1 (design addendum 11 v2.5, section 2.7): the CAR print, the register print and the CAR picture in the record state.

Deny by default: every view names its permission; the scope (which abattoir) is checked on the object. The prints show the CURRENT
wording only (the hidden history of part 2's 24-hour correction is never printed). `?for=external` = a print meant for an abattoir, an
auditor or the Department: an FSA staff member's name is never on it (Louis, 16 Nov 2026, second sheet, answer 4).
"""
import datetime
import uuid

from django.db.models import Q
from django.http import Http404
from rest_framework.response import Response
from rest_framework.views import APIView

from people.scope import abattoirs_in_scope

from . import car
from .models import NcDetail, NcIssue, NonConformance
from .state import LIST_SKIPPED_HOOKS, STATE_HOOKS
from .sync import SA, SQLSTATE_REASONS
from .views import person_of, record_in_scope

SQLSTATE_REASONS.update({"IMI30": "nc_unknown", "IMI31": "not_permitted", "IMI32": "due_date_fixed", "IMI33": "due_change_not_allowed",
                         "IMI34": "own_car", "IMI35": "car_withdrawn", "IMI36": "review_not_applicable", "IMI37": "review_conditions_not_met"})

# Each later item adds its lines and marks to the prints and its columns' content (A4 reply, A6 withdrawal, A7 check, A8 review).
PRINT_HOOKS = []          # fn(nc, out, viewer, external)
REGISTER_HOOKS = []       # fn(nc, row, viewer, external)
STATUS_HOOKS = []         # fn(nc, st) -> st  (A5 onwards: the calculated status and flags)
CAR_STATE_HOOKS = []      # fn(nc, car_dict): what each later item adds to a CAR in the record state

CAR_LINE_LABELS = [
    ("CA1", "Date of CA request"), ("CA2", "CAR Ref number"), ("CA3", "Recipient"), ("CA4", "Department"),
    ("CA5", "Name and signature of person requesting CA"), ("CA6", "Date CA must be corrected"), ("CA7", "Priority"),
    ("CA8", "Description"), ("CA9", "IMAGES"), ("CA10", "Root cause investigation"), ("CA11", "Corrective action"),
    ("CA12", "Date CA was corrected"), ("CA13", "Corrected by: name and signature"), ("CA14", "Office review"),
    ("CA15", "Reviewed by"), ("CA16", "Review date"),
]


def _iso(t):
    return t.astimezone(SA).isoformat(timespec="seconds") if t else None


def base_status(nc, now=None):
    """A5: the calculated status and flags (ledger/car.py car_status); STATUS_HOOKS may add to it."""
    st = car.car_status(nc, now)
    for fn in STATUS_HOOKS:
        st = fn(nc, st)
    return st


def _current(nc):
    """A9: the CAR with its CURRENT wording and level (the regional manager's 24-hour correction counts; the old wording is never shown)."""
    from .carcorrect import current
    return current(nc)


def car_print(nc, viewer, external=False):
    nc = _current(nc)
    det = NcDetail.objects.filter(pk=nc.pk).first()
    iss = NcIssue.objects.filter(nc=nc).select_related("issued_by", "recipient_person", "record__abattoir").first()
    ab = nc.record.abattoir
    rtype = iss.recipient_type if iss else (det.recipient_type if det else "abattoir")
    rname = car.recipient_shown(rtype, iss.recipient if iss else (det.recipient if det else ""),
                                iss.recipient_person if iss else (det.recipient_person if det else None), viewer, ab, external)
    st = base_status(nc)
    # fix batch 6 (Codex r3 P2-1): CA6 is the date that applies NOW: the current round's due date (after an extension, a 'not effective'
    # check or a 'returned' review); before the issue, the inspector's latest change (car.pre_issue_due). The date signed at issue is
    # kept visible, labelled "Original due date", when it differs. No stored row changes.
    due = st["due_on"] if iss else _pre_issue_due_iso(nc)
    original = iss.due_on.isoformat() if iss else None
    values = {
        "CA1": _iso(iss.issued_at) if iss else "not issued yet", "CA2": nc.car_number,
        "CA3": f"{car.RECIPIENT_LABELS[rtype]}: {rname}", "CA4": nc.area,
        "CA5": f"{iss.issued_by.display_name} (signed with a finger signature at issue)" if iss else "not issued yet",
        "CA6": due or "due date not set", "CA7": nc.level, "CA8": nc.description,
        "CA9": "No photos in the pilot (Louis, D7): see the paper CAR's images box.",
        "CA10": "", "CA11": "", "CA12": "", "CA13": "", "CA14": "", "CA15": "", "CA16": "",
    }
    out = {"car_number": nc.car_number, "abattoir_code": ab.code, "record_date": nc.record.record_date.isoformat(),
           "layout": "SOP-MSA-RM-B005 V3", "lines": [{"no": k, "label": lab, "value": values[k]} for k, lab in CAR_LINE_LABELS],
           "observed_on": det.observed_on.isoformat() if det and det.observed_on else nc.record.record_date.isoformat(),
           "regulation_quoted": nc._a9_wording["clause"] or "", "immediate_action": nc.immediate_action or "",
           "recipient_type": rtype, "recipient_type_label": car.RECIPIENT_LABELS[rtype],
           "internal": rtype == "fsa_staff",
           "internal_text": "Internal: directed at FSA staff" if rtype == "fsa_staff" else None,
           "handover_to_abattoir": rtype != "fsa_staff",          # an FSA-staff CAR is never handed to the abattoir (2.3.1)
           "paper_car_no": iss.paper_car_no if iss else "", "marks": [], "external": external,
           "status": st}
    if original and original != due:
        out["original_due_on"] = original
        out["marks"].append(f"Original due date: {original} (signed at issue). The date the CA must be corrected now is {due} (CA6).")
    for fn in PRINT_HOOKS:
        fn(nc, out, viewer, external)
    return out


def register_row(nc, viewer, external=False):
    nc = _current(nc)
    det = car._detail_of(nc)                 # fix batch 4: from the bulk rows inside the register (the same row otherwise)
    iss = car.issue_of(nc)
    ab = nc.record.abattoir
    rtype = iss.recipient_type if iss else (det.recipient_type if det else "abattoir")
    st = base_status(nc)
    row = {"nc_id": str(nc.nc_id), "record_id": str(nc.record_id), "abattoir_code": ab.code,
           "N1": _iso(iss.issued_at)[:10] if iss else "", "N2": nc.car_number, "N3": nc.area,
           "recipient_type": car.RECIPIENT_LABELS[rtype],
           "recipient": car.recipient_shown(rtype, iss.recipient if iss else (det.recipient if det else ""),
                                            iss.recipient_person if iss else (det.recipient_person if det else None), viewer, ab, external),
           "N4": nc.raised_by.display_name, "N5": nc.level, "N6": "Yes" if st["closed"] else "No",
           "N7": [f"Immediate action: {nc.immediate_action}"] if nc.immediate_action else [],
           "N8": "signed at issue" if iss else "", "N9": "", "status": st["status"], "status_text": st["status_text"],
           "flags": st["flags"], "flag_texts": st["flag_texts"],
           "due_on": st["due_on"] if iss else _pre_issue_due_iso(nc),        # fix batch 6: the CURRENT date, as CA6 on the print
           "level_raw": nc.level, "date": nc.record.record_date.isoformat(),
           # P3 register C (19 Nov 2026): the list line names the abattoir and the days overdue (additive fields)
           "abattoir_name": ab.name, "days_overdue": st["days_overdue"]}
    for fn in REGISTER_HOOKS:
        fn(nc, row, viewer, external)
    from .carneeds import add_needs          # P3 register C: bucket, needs_reasons, correction_open for THIS viewer (after every hook)
    add_needs(nc, row, viewer)
    return row


def _nc_in_scope(request, record_id, nc_id, perms):
    person, rec = record_in_scope(request, record_id, perms)
    try:
        nc = NonConformance.objects.select_related("record__abattoir", "raised_by").get(pk=uuid.UUID(str(nc_id)), record=rec)
    except (NonConformance.DoesNotExist, ValueError):
        raise Http404
    return person, nc


def _industry_only(person):
    """The person is the abattoir's own user (industry) and nothing else: a CAR to FSA staff is internal and never shown to them (2.3.1).
    Security review 30 Nov 2026 (M1): the office register already hid these; the ledger's register and print now do too."""
    from people.scope import current_assignments
    roles = {a.role_id for a in current_assignments(person)}
    return bool(roles) and roles <= {"industry"}


class CarPrintView(APIView):
    """GET the CAR (16 lines, B005 V3 layout). Managers in scope, and the inspector of the abattoir (to hand it over on paper)."""
    http_method_names = ["get", "options"]
    required_permission = ("record.read", "record.read.own")

    def get(self, request, record_id, nc_id):
        person, nc = _nc_in_scope(request, record_id, nc_id, self.required_permission)
        if _industry_only(person) and car.is_staff_car(nc):
            raise Http404                  # a CAR to FSA staff is internal: never handed to the abattoir (2.3.1)
        external = request.query_params.get("for") == "external"
        return Response(car_print(nc, person, external), headers={"Cache-Control": "no-store"})


class CarRegisterView(APIView):
    """GET the register (9 columns, a VIEW, never typed) of the abattoirs in the caller's scope; filters: abattoir_id, recipient_type,
    level, status, overdue, date_from, date_to; for=external."""
    http_method_names = ["get", "options"]
    required_permission = "record.read"

    def get(self, request):
        person = person_of(request)
        q = request.query_params
        abs_ = abattoirs_in_scope(person, "record.read")
        # P3 register C (Louis, 19 Nov 2026): the abattoirs the page's dropdown offers: exactly the viewer's record.read scope, the rule
        # this register already uses (no new scope); taken before the caller's abattoir_id narrows the list
        choice = [{"abattoir_id": str(a.pk), "code": a.code, "name": a.name} for a in abs_.order_by("code")]
        if q.get("abattoir_id"):
            try:
                abs_ = abs_.filter(pk=uuid.UUID(q["abattoir_id"]))
            except ValueError:
                return Response({"detail": "abattoir_id must be a UUID"}, status=400)
        ncs = NonConformance.objects.filter(record__abattoir__in=abs_).select_related("record__abattoir", "raised_by")
        for k in ("date_from", "date_to"):
            if q.get(k):
                try:
                    d = datetime.date.fromisoformat(q[k])
                except ValueError:
                    return Response({"detail": f"{k} must be a date"}, status=400)
                ncs = ncs.filter(**{"record__record_date__gte" if k == "date_from" else "record__record_date__lte": d})
        older = q.get("older") == "1"
        # fix batch 5, item 2 (Fable P3-3): the window also names the dates the caller sent, so a print can say what it holds
        window = {"days": REGISTER_DAYS, "from": None, "older_shown": older, "open_older_included": False,
                  "date_from": q.get("date_from") or None, "date_to": q.get("date_to") or None}
        if not older and not q.get("date_from") and not q.get("date_to"):
            # fix batch 4 (19 Nov 2026): by default the last 90 days, plus every older CAR still open (an old overdue CAR never drops
            # off the manager's screen); "show older" (older=1) lists every CAR, and a date the caller sends replaces this window
            since = datetime.datetime.now(SA).date() - datetime.timedelta(days=REGISTER_DAYS)
            ncs = ncs.filter(Q(record__record_date__gte=since) | _still_open())
            window.update({"from": since.isoformat(), "open_older_included": True})
        external = q.get("for") == "external"
        ncs = list(ncs.order_by("record__record_date", "raised_at", "car_number"))
        with car.bulk_loaded(ncs):           # fix batch 4 (Fable P3-7): the rows of every CAR listed in a fixed number of queries
            hide_staff = _industry_only(person)
            rows = [register_row(n, person, external) for n in ncs if not (hide_staff and car.is_staff_car(n))]
        if q.get("recipient_type"):
            want = car.RECIPIENT_LABELS.get(q["recipient_type"], q["recipient_type"])
            rows = [r for r in rows if r["recipient_type"] == want]
        if q.get("level"):           # Fable part 2 P3-1: the CORRECTED level (N5), not the level as raised (2.5)
            rows = [r for r in rows if r["N5"] == q["level"]]
        if q.get("status"):
            rows = [r for r in rows if r["status"] == q["status"]]
        if q.get("overdue") == "1":
            rows = [r for r in rows if "overdue" in r["flags"]]
        from .carcorrect import CORRECTION_WINDOW_HOURS
        from .carneeds import counts
        return Response({"columns": ["N1 date of issue", "N2 CAR number", "N3 area", "recipient", "N4 issuer", "N5 level",
                                     "N6 complete", "N7 comments", "N8 issuer's signature", "N9 check on site"],
                         "rows": rows, "external": external, "window": window,
                         "counts": counts(rows), "abattoirs": choice,
                         # Louis 19 Nov 2026: the page builds every word about the correction window from this number (72)
                         "correction_window_hours": CORRECTION_WINDOW_HOURS},          # P3 register C: how many CARs are in each of the three lists, for this viewer
                        headers={"Cache-Control": "no-store"})


REGISTER_DAYS = 90         # fix batch 4 (19 Nov 2026): the register's default window, by the day record's date (South African calendar)


def _still_open():
    """Still open for the register's default window: (a) neither withdrawn nor closed (an 'accepted' or 'closed_no_reply' review: the
    same test as car.withdrawal_of / car.closure_of), OR (b) withdrawn 'to be replaced' and not replaced yet ('awaiting replacement',
    car.withdrawal_of), whether or not it was closed before (withdrawn wins over closed, as in the Follow-up box). Fix batch 5, item 1
    (Fable P3-1, 19 Nov 2026): (b) is new, so such a CAR never drops off the manager's default register while it waits for its new CAR.
    'Replaced' is the ONE test the Follow-up box and car.replaced_by use (_replaced_q)."""
    from django.db.models import Exists, OuterRef
    from .models import NcReview, NcWithdrawal
    from .models import LineHold, LineRelease
    withdrawn = NcWithdrawal.objects.filter(nc=OuterRef("pk"))
    # third round (Fable re-check P3-3, 19 Nov 2026): (c) a CAR whose Critical (raised as Critical) is still open: its built hold is not
    # released. Closing or withdrawing the CAR does not end that Critical (ledger/0121), so it must not drop out of the default window
    # (and out of 'Needs me'). A Critical made only by a correction ends with the close or withdrawal, so it needs no test here; whether
    # the Critical is open after all (e.g. lowered by a correction) is decided per row as before (critical_open).
    open_hold = LineHold.objects.filter(nc=OuterRef("pk")).exclude(pk__in=LineRelease.objects.values("hold_id"))
    return ((~Exists(withdrawn) & ~Exists(NcReview.objects.filter(nc=OuterRef("pk"), outcome__in=["accepted", "closed_no_reply"])))
            | (Exists(withdrawn.filter(kind="to_be_replaced")) & ~Exists(_replaced_q()))
            | Exists(open_hold))


def _replaced_q():
    """A later CAR of the SAME abattoir naming this one in replaces_car_ref and not flagged: the same test as car.replaced_by (the bulk
    path in car._Bulk keys it by abattoir the same way). Used by the Follow-up box and the register window, so the two never differ."""
    from django.db.models import OuterRef
    return (NcDetail.objects.filter(replaces_car_ref=OuterRef("car_number"), record__abattoir_id=OuterRef("record__abattoir_id"))
            .exclude(flags__contains=["replaces_not_to_be_replaced"]).exclude(flags__contains=["replaces_already_replaced"])
            .exclude(flags__contains=["replaces_unknown"]))


def _pre_issue_due_iso(nc):
    """A15 walk 6 fix (17 Nov 2026): a CAR not issued yet has no round, so no round due date; the date its issue will carry is the one
    set at raise or the inspector's change before the issue (car.pre_issue_due). Shown so the phone can issue it from any list."""
    d = car.pre_issue_due(nc)
    return d.isoformat() if d else None


def car_state(rec, out):
    """The CARs raised on this record, for the phone and the manager page. Recipient TYPE only for an FSA-staff CAR (the record state is
    the same for every viewer); old non-conformances (no detail row) still show ('due date not set')."""
    cars = []
    for nc in NonConformance.objects.filter(record=rec).order_by("raised_at"):
        nc = _current(nc)
        det = NcDetail.objects.filter(pk=nc.pk).first()
        iss = NcIssue.objects.filter(nc=nc).first()
        v = car.detail_view(det)
        v["clause"] = nc._a9_wording["clause"]
        st = base_status(nc)
        rtype = iss.recipient_type if iss else v["recipient_type"]
        name = iss.recipient if iss else (det.recipient if det else "")
        cars.append({"nc_id": str(nc.nc_id), "nc_message_id": str(nc.message_id), "car_number": nc.car_number, "level": nc.level,
                     "area": nc.area, "description": nc.description, "immediate_action": nc.immediate_action,
                     "car_hash": car.car_hash(nc), "observed_on": v["observed_on"], "clause": v["clause"],
                     "due_on": iss.due_on.isoformat() if iss else _pre_issue_due_iso(nc),
                     "recipient_type": rtype, "recipient_type_label": car.RECIPIENT_LABELS[rtype],
                     "recipient": "FSA staff" if rtype == "fsa_staff" else (name or (rec.abattoir.name if rtype == "abattoir" else "")),
                     # fix batch 4, item 4: THAT the CAR is linked to the FSA staff member picked at the raise (never who), so the
                     # issue screen does not ask for the name again
                     "recipient_linked": _linked(rtype, iss.recipient_person_id if iss else (det.recipient_person_id if det else None)),
                     "issue": car.issue_view(iss, None) if iss else None, "raise_flags": v["flag_texts"],
                     "status": st["status"], "status_text": st["status_text"], "flags": st["flags"], "flag_texts": st["flag_texts"],
                     "closed": st["closed"], "record_id": str(rec.pk), "round_due_on": st["due_on"], "days_overdue": st["days_overdue"],
                     "not_issued_days": st["not_issued_days"]})
        for fn in CAR_STATE_HOOKS:
            fn(nc, cars[-1])
    out["cars"] = cars


STATE_HOOKS.append(car_state)
# Second round, item 5 (19 Nov 2026): the LIST views (the manager's 'Today's mornings', the phone's open-days list) never show the day's
# CARs, and nothing else in the picture reads out["cars"]; building it cost about ten database questions per CAR per record, every 30
# seconds. Left out there (as the Follow-up box already is); the record state of one day still holds it.
LIST_SKIPPED_HOOKS.append(car_state)


# ---------------- A4: the reply and the receipt on the prints, the register and the phone ----------------
def _replies(nc):
    from .models import NcReply
    b = car._bulk(nc)
    if b:                                    # fix batch 4: the bulk rows (in primary-key order), put in time order as the query does
        return sorted(b.replies.get(nc.pk, []), key=lambda r: r.recorded_at)
    return list(NcReply.objects.filter(nc=nc).select_related("entered_by").order_by("recorded_at"))


def _shown_reply(nc):
    """The reply the CAR shows: the counting reply of the current round, else the latest counting one (history stays on the ledger)."""
    cur = car.current_round_no(nc)
    return car.counting_reply(nc, cur) or next((r for r in reversed(_replies(nc)) if r.counts), None)


def _print_reply(nc, out, viewer, external):
    r = _shown_reply(nc)
    if r is None:
        return
    rtype = out["recipient_type"]
    v = {x["no"]: x for x in out["lines"]}
    v["CA10"]["value"] = r.root_cause
    v["CA11"]["value"] = f"{r.corrective_action} ({car.MARK.format(car.RECIPIENT_LABELS[rtype])})"
    v["CA12"]["value"] = r.corrected_on.isoformat() if r.corrected_on else ""
    by = car.staff_name_field(r.corrected_by, car.is_staff_car(nc), viewer, nc.record.abattoir, external)     # Fable P1-1
    v["CA13"]["value"] = (f"{by}: " if by else "") + ("signed on the paper CAR" if r.signed_on_paper else car.NOT_SIGNED)
    out["marks"].append(car.MARK.format(car.RECIPIENT_LABELS[rtype]))
    if not r.signed_on_paper:
        out["marks"].append(car.NOT_SIGNED)
    due = next((x["due_on"] for x in car.rounds(nc) if x["no"] == r.round_no), None)
    late = car.days_late(r.corrected_on, due)
    if late:
        out["marks"].append(f"corrected {late} days late")


def _register_reply(nc, row, viewer, external):
    r = _shown_reply(nc)
    if r is None:
        return
    rtype, _ = car.recipient_type_of(nc)
    row["N7"].append(f"Corrective action: {r.corrective_action} ({car.MARK.format(car.RECIPIENT_LABELS[rtype])})"
                     + ("" if r.signed_on_paper else f"; {car.NOT_SIGNED}"))


def _state_follow_up(nc, c):
    from .models import NcReceipt
    rtype, _ = car.recipient_type_of(nc)
    staff = car.is_staff_car(nc)              # Fable P1-1: the record state is the same for every viewer: a staff member's name never in it
    c["replies"] = [car.reply_view(r, rtype, staff) for r in _replies(nc)]
    c["receipts"] = [{"received_by": car.staff_name_field(x.received_by, staff), "received_on": x.received_on.isoformat() if x.received_on else None,
                      "signed_on_paper": x.signed_on_paper, "flags": x.flags}
                     for x in NcReceipt.objects.filter(nc=nc).order_by("recorded_at")]
    c["round_no"] = car.current_round_no(nc)
    c["mark"] = car.MARK.format(car.RECIPIENT_LABELS[rtype])


PRINT_HOOKS.append(_print_reply)
REGISTER_HOOKS.append(_register_reply)
CAR_STATE_HOOKS.append(_state_follow_up)


# ---------------- A5: the Follow-up box (2.7, P2-11): NOT part of the signed Morning, outside its fingerprint ----------------
FOLLOW_UP_STATUSES = ("raised", "issued", "awaiting_check", "awaiting_review")
FOLLOW_UP_EXTRA = []         # A6: fn(nc, st) -> bool (a withdrawn CAR "awaiting replacement" stays in the box)


def _never_in_the_box(ncs):
    """Speed fix, 17 Nov 2026: leave out, IN THE DATABASE QUERY, the CARs the box never shows, so a closed or withdrawn CAR costs nothing
    however many there are. The rule itself is unchanged (car.car_status + FOLLOW_UP_STATUSES + FOLLOW_UP_EXTRA still decide every line):
    - withdrawn 'raised in error' (status withdrawn, never awaiting replacement);
    - withdrawn 'to be replaced' AND replaced (the same test as car.replaced_by);
    - not withdrawn AND closed (an 'accepted' or 'closed_no_reply' review: car.closure_of). Withdrawn wins over closed, so a CAR closed and
      then withdrawn 'to be replaced' without a replacement stays a candidate ('awaiting replacement')."""
    from django.db.models import Exists, OuterRef
    from .models import NcReview, NcWithdrawal
    withdrawn = NcWithdrawal.objects.filter(nc=OuterRef("pk"))
    replaced = _replaced_q()         # Fable P3-1: the same test as car.replaced_by (shared with the register window, fix batch 5)
    closed = NcReview.objects.filter(nc=OuterRef("pk"), outcome__in=["accepted", "closed_no_reply"])
    return (ncs.exclude(Exists(withdrawn.filter(kind="raised_in_error")))
            .exclude(Exists(withdrawn.filter(kind="to_be_replaced")) & Exists(replaced))
            .exclude(~Exists(withdrawn) & Exists(closed)))


def follow_up_lines(rec, now=None):
    """This abattoir's CARs from EARLIER days that still need following up: not issued, open, overdue, awaiting check or review.
    Each line shows the recipient TYPE only, never a person's name (2.7)."""
    out = []
    ncs = list(_never_in_the_box(NonConformance.objects.filter(record__abattoir_id=rec.abattoir_id, record__record_date__lt=rec.record_date)
                                 .select_related("record").order_by("record__record_date", "raised_at")))
    with car.bulk_loaded(ncs):          # speed fix 2, 17 Nov 2026: their rows in a fixed number of queries, not ~9 per CAR
        return _follow_up_lines(ncs, now, out)


def _follow_up_lines(ncs, now, out):
    for nc in ncs:
        nc = _current(nc)
        st = base_status(nc, now)
        if st["status"] not in FOLLOW_UP_STATUSES and not any(fn(nc, st) for fn in FOLLOW_UP_EXTRA):
            continue
        rtype, pid = car.recipient_type_of(nc)
        reply = car.counting_reply(nc, st["round_no"]) if st["round_no"] else None
        fixed = car.car_fixed_lines(nc)       # Fable P2-4: the line SHOWS every line its issue signature covers (car_hash)
        out.append({"nc_id": str(nc.nc_id), "record_id": str(nc.record_id), "record_date": nc.record.record_date.isoformat(),
                    "car_number": nc.car_number, "level": nc.level, "area": nc.area, "description": nc.description,
                    "recipient_type": rtype, "recipient_type_label": car.RECIPIENT_LABELS[rtype], "status": st["status"],
                    "status_text": st["status_text"], "flags": st["flags"], "flag_texts": st["flag_texts"], "days_overdue": st["days_overdue"],
                    "due_on": st["due_on"] or (_pre_issue_due_iso(nc) if st["status"] == "raised" else None), "round_no": st["round_no"] or 1,
                    "car_hash": car.sha(fixed),
                    "mark": car.MARK.format(car.RECIPIENT_LABELS[rtype]) if reply else None, "issued": st["round_no"] is not None,
                    # the recipient stays TYPE only in the box (2.7): no name of any kind (it is not in the signed fingerprint either)
                    "immediate_action": nc.immediate_action, "clause": fixed["clause"], "observed_on": fixed["observed_on"],
                    "recipient_linked": _linked(rtype, pid)})          # fix batch 4, item 4 (yes/no only)
    return out


def _linked(rtype, person_id):
    return rtype == "fsa_staff" and person_id is not None


def follow_up_state(rec, out):
    out["follow_up"] = {"title": "Follow up today", "not_part_of_signed_morning": True,
                        "note": "Not part of the signed Morning. It changes as CARs are followed up and never makes the Morning out of date.",
                        "cars": follow_up_lines(rec)}


STATE_HOOKS.append(follow_up_state)
LIST_SKIPPED_HOOKS.append(follow_up_state)    # walk fix, 17 Nov 2026: the open-days and manager lists never show the box


# ---------------- A6: withdrawal and due date change on the website; the marks on the prints ----------------
def _manager_car_action(request, record_id, nc_id, permission, kind, fn):
    """Scope first (an outsider learns nothing more), then the record's lock, the manager's receipt (no device) and the row; a database
    refusal is a 409 with its reason, never a 500."""
    from django.core.exceptions import PermissionDenied
    from django.db import DatabaseError, connection, transaction
    from people.scope import in_scope
    from .conflicts import manager_receipt
    person = person_of(request)
    try:
        nc = NonConformance.objects.select_related("record__abattoir").get(pk=uuid.UUID(str(nc_id)), record_id=uuid.UUID(str(record_id)))
    except (NonConformance.DoesNotExist, ValueError):
        raise Http404
    if not in_scope(person, permission, nc.record.abattoir_id):
        raise PermissionDenied("this CAR is not in your scope")
    d = request.data if isinstance(request.data, dict) else {}
    try:
        with transaction.atomic():
            with connection.cursor() as cur:
                cur.execute("SET CONSTRAINTS ALL DEFERRED")
                cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [str(nc.record_id)])
            out = fn(person, nc, d, lambda body: manager_receipt(person, nc.record, kind, body))
    except car.Reject as r:
        return Response({"reason_code": r.code, **r.extra}, status=409 if r.code not in ("malformed", "reasons_required") else 422)
    except DatabaseError as e:
        state = getattr(getattr(e, "__cause__", None), "sqlstate", None)
        return Response({"reason_code": SQLSTATE_REASONS.get(state, "refused_by_database")}, status=409)
    return Response(out)


def _withdraw(person, nc, d, receipt):
    from .models import NcWithdrawal
    if set(d) - {"kind", "reason"} or d.get("kind") not in ("raised_in_error", "to_be_replaced"):
        raise car.Reject("malformed")
    reason = str(d.get("reason") or "").strip()
    if not reason or len(reason) > 4000:
        raise car.Reject("reasons_required")
    if NcWithdrawal.objects.filter(pk=nc.pk).exists():
        raise car.Reject("already_withdrawn")
    st = car.car_status(nc)["status"]
    NcWithdrawal.objects.create(nc=nc, record=nc.record, message=receipt({"nc": str(nc.pk), **d}), withdrawn_by=person, kind=d["kind"],
                                reason=reason, status_at_withdrawal=st)
    return {"car_number": nc.car_number, "withdrawn": True, "status_at_withdrawal": st}


def _due_change_manager(person, nc, d, receipt):
    from .models import NcDueChange, NcIssue
    if set(d) - {"due_on", "reason"}:
        raise car.Reject("malformed")
    due = car._date(d.get("due_on"))
    reason = str(d.get("reason") or "").strip()
    if due is None or not reason or len(reason) > 4000:
        raise car.Reject("reasons_required")
    if not NcIssue.objects.filter(nc=nc).exists():
        raise car.Reject("car_not_issued")
    if car.withdrawal_of(nc):
        raise car.Reject("car_withdrawn")
    if car.closure_of(nc):
        raise car.Reject("car_closed")             # Fable P3-4: a later due date must never wipe "closed late" (database: ledger/0093)
    rn = car.current_round_no(nc)
    NcDueChange.objects.create(nc=nc, record=nc.record, message=receipt({"nc": str(nc.pk), **d}), changed_by=person, by_role="manager",
                               round_no=rn, due_on=due, reason=reason)
    return {"car_number": nc.car_number, "round_no": rn, "due_on": due.isoformat()}


class CarWithdrawView(APIView):
    """POST: the regional manager or the IMI manager in scope withdraws a CAR ('raised_in_error' or 'to_be_replaced', reason required),
    at any status, also after close; never the raiser, never the recipient (database IMI34). History kept as evidence."""
    http_method_names = ["post", "options"]
    required_permission = "nc.withdraw"

    def post(self, request, record_id, nc_id):
        return _manager_car_action(request, record_id, nc_id, "nc.withdraw", "nc_withdraw", _withdraw)


class CarDueChangeView(APIView):
    """POST: the ARM or the RM in scope sets a new due date for the CURRENT round of an issued CAR, with a reason."""
    http_method_names = ["post", "options"]
    required_permission = "nc.due_change"

    def post(self, request, record_id, nc_id):
        return _manager_car_action(request, record_id, nc_id, "nc.due_change", "nc_due_change", _due_change_manager)


def _print_withdrawn(nc, out, viewer, external):
    w = car.withdrawal_of(nc)
    det = NcDetail.objects.filter(pk=nc.pk).first()
    if det and det.replaces_car_ref:
        out["marks"].insert(0, f"Replaces CAR {det.replaces_car_ref}")
    if w:
        out["marks"].insert(0, car.withdrawn_text(w))
        out["withdrawn"] = w


def _register_withdrawn(nc, row, viewer, external):
    w = car.withdrawal_of(nc)
    det = car._detail_of(nc)
    row["replaces"] = det.replaces_car_ref if det else None
    row["replaced_by"] = w["replaced_by"] if w else None
    if det and det.replaces_car_ref:
        row["N7"].insert(0, f"Replaces CAR {det.replaces_car_ref}")
    if w:
        row["N7"].insert(0, car.withdrawn_text(w))
        row["N6"] = "Withdrawn"


def _awaiting_replacement_flag(nc, st):
    w = st.get("withdrawal")
    return ["awaiting_replacement"] if st["status"] == "withdrawn" and w and w["awaiting_replacement"] else []


PRINT_HOOKS.append(_print_withdrawn)
REGISTER_HOOKS.append(_register_withdrawn)
car.EXTRA_FLAG_HOOKS.append(_awaiting_replacement_flag)
FOLLOW_UP_EXTRA.append(lambda nc, st: "awaiting_replacement" in st["flags"])


# ---------------- A7: the check on site on the print (N9), the register and the phone ----------------
def _checks(nc):
    from .models import NcCheck
    b = car._bulk(nc)
    if b:                                    # fix batch 4: the bulk rows, put in time order as the query does
        return sorted(b.checks.get(nc.pk, []), key=lambda r: r.recorded_at)
    return list(NcCheck.objects.filter(nc=nc).select_related("entered_by").order_by("recorded_at"))


def _n9(nc):
    cs = [c for c in _checks(nc) if c.counts]
    if not cs:
        return ""
    c = cs[-1]
    return f"inspector {c.entered_by.display_name}, {c.recorded_at.astimezone(SA).date().isoformat()}, effective: {'Yes' if c.effective else 'No'}"


def _register_check(nc, row, viewer, external):
    row["N9"] = _n9(nc)


def _print_check(nc, out, viewer, external):
    out["check_on_site"] = _n9(nc)


def _state_checks(nc, c):
    c["checks"] = [car.check_view(x) for x in _checks(nc)]
    c["check_needed"] = nc.level != "Minor"


REGISTER_HOOKS.append(_register_check)
PRINT_HOOKS.append(_print_check)
CAR_STATE_HOOKS.append(_state_checks)


# ---------------- A8: the office review on the website; N6 and the review lines on the prints ----------------
def _review(person, nc, d, receipt):
    from .corrections import _signature
    from .models import NcIssue, NcReview
    if set(d) - {"outcome", "text", "new_due_on", "accepted_without_check", "signature_png"} or d.get("outcome") not in ("accepted", "returned", "closed_no_reply"):
        raise car.Reject("malformed")
    wo = d.get("accepted_without_check", False)
    if not isinstance(wo, bool):
        raise car.Reject("malformed")
    txt = str(d.get("text") or "").strip()
    if len(txt) > 4000:
        raise car.Reject("malformed")
    due = car._date(d.get("new_due_on"))
    if (d["outcome"] != "accepted" or wo) and not txt:
        raise car.Reject("reasons_required")
    if d["outcome"] == "returned" and due is None:
        raise car.Reject("due_date_required")
    if not NcIssue.objects.filter(nc=nc).exists():
        raise car.Reject("car_not_issued")
    st = car.car_status(nc)
    if st["status"] in ("withdrawn", "closed"):
        raise car.Reject(f"car_{st['status']}")
    rn = car.current_round_no(nc)
    if d["outcome"] == "accepted":
        if car.counting_reply(nc, rn) is None:
            raise car.Reject("reply_required")             # only a reply of the CURRENT round counts
        if _current(nc).level != "Minor" and not car._first(car.EFFECTIVE_CHECK_HOOKS, nc, rn):     # A9: the corrected level; A14: the inspector's OR the vet's check
            rtype, _ = car.recipient_type_of(nc)
            if not (wo and rtype == "fsa_staff"):
                raise car.Reject("check_required")
    elif wo:
        raise car.Reject("malformed")
    if d["outcome"] == "returned" and car.counting_reply(nc, rn) is None:
        raise car.Reject("reply_required")             # Fable P3-2: nothing to return in this round (a double click made round 3)
    png = _signature(d.get("signature_png"))
    body = {"nc": str(nc.pk), "outcome": d["outcome"], "text": txt, "new_due_on": due.isoformat() if due else None, "round_no": rn,
            "accepted_without_check": wo}
    NcReview.objects.create(nc=nc, record=nc.record, message=receipt(body), reviewed_by=person, outcome=d["outcome"], review_text=txt,
                            new_due_on=due if d["outcome"] == "returned" else None, round_no=rn, accepted_without_check=wo, signature_png=png,
                            content_hash=car.sha({**body, "car_hash": car.car_hash(nc)}))
    return {"car_number": nc.car_number, "outcome": d["outcome"], "round_no": car.current_round_no(nc),
            "status": car.car_status(nc)["status"]}


class CarReviewView(APIView):
    """POST: the office review. 'accepted' and 'returned' by the ARM, RM, head office or IMI manager in scope ('nc.review'); 'closed_no_reply'
    by the RM, head office or IMI manager ('nc.close_no_reply'); an FSA-staff CAR only by the RM in scope or the IMI manager; never the
    raiser, never the recipient (database). Finger signature."""
    http_method_names = ["post", "options"]
    required_permission = ("nc.review", "nc.close_no_reply")

    def post(self, request, record_id, nc_id):
        d = request.data if isinstance(request.data, dict) else {}
        perm = "nc.close_no_reply" if d.get("outcome") == "closed_no_reply" else "nc.review"
        return _manager_car_action(request, record_id, nc_id, perm, "nc_review", _review)


def _print_review(nc, out, viewer, external):
    from .models import NcReview
    r = NcReview.objects.filter(nc=nc).select_related("reviewed_by").order_by("-recorded_at").first()
    if r is None:
        return
    v = {x["no"]: x for x in out["lines"]}
    words = {"accepted": "Accepted", "returned": "Returned", "closed_no_reply": "Closed without the recipient's reply"}
    v["CA14"]["value"] = f"{words[r.outcome]}" + (f": {r.review_text}" if r.review_text else "") + (" (accepted without on-site check)" if r.accepted_without_check else "")
    v["CA15"]["value"] = f"{r.reviewed_by.display_name} (signed with a finger signature)"
    v["CA16"]["value"] = r.recorded_at.astimezone(SA).date().isoformat()
    if r.accepted_without_check:
        out["marks"].append("accepted without on-site check")
    if r.outcome == "closed_no_reply":
        out["marks"].append("closed without reply")


def _register_review(nc, row, viewer, external):
    c = car.closure_of(nc)
    if c is None or row.get("N6") == "Withdrawn":
        return
    row["N6"] = "Yes" if c["how"] == "accepted" else "Yes (closed without reply)"
    if c["how"] == "closed_no_reply":
        row["N7"].append(f"Closed without reply: {c['text']}")
    if c["accepted_without_check"]:
        row["N7"].append(f"Accepted without on-site check: {c['text']}")
        row["N9"] = row["N9"] or "accepted without on-site check"


def _state_reviews(nc, c):
    from .models import NcReview
    c["reviews"] = [{"outcome": r.outcome, "text": r.review_text, "round_no": r.round_no, "new_due_on": r.new_due_on.isoformat() if r.new_due_on else None,
                     "by": r.reviewed_by.display_name, "at": r.recorded_at.astimezone(SA).isoformat(timespec="seconds"),
                     "accepted_without_check": r.accepted_without_check}
                    for r in NcReview.objects.filter(nc=nc).select_related("reviewed_by").order_by("recorded_at")]


PRINT_HOOKS.append(_print_review)
REGISTER_HOOKS.append(_register_review)
CAR_STATE_HOOKS.append(_state_reviews)
