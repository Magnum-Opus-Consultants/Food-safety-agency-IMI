"""Batch A part 1 (design addendum 11 v2.5): the full non-conformance record and the CAR.

A1  raise details (`NcDetail`), written in the same transaction as the built raise row. NEVER a refusal for a date, the recipient or
    a replacement reference (R-N2, R-N3, R5-D2a): those are stored as sent and flagged for the regional manager.

Every "safe setting" that waits on Louis's second question sheet (16 Nov 2026) is ONE constant here, so another answer is a one-line
change: see SAFE_SETTINGS.
"""
import contextlib
import contextvars
import datetime
import uuid

from django.db import connection

from .models import RECIPIENT_TYPES, NcDetail
from .sync import SA, SQLSTATE_REASONS, UUID_RE, Reject, text

# Fable review 17 Nov 2026 fixes (ledger/0090 to 0093): the database's own refusals, in the program's words.
SQLSTATE_REASONS.update({"IMI34": "own_car", "IMIF1": "recipient_type_changed", "IMIF2": "reply_required", "IMIF3": "check_before_issue",
                         "IMIF4": "car_closed", "IMIF6": "check_before_reply"})

# ---- the safe settings (ASSUMPTION, TO CONFIRM; addendum 11 section 5 / "Questions for Louis 2") ----
OBSERVED_DAYS_BACK = 7          # "observed on" more than 7 days before the raise is flagged "date to be checked" (2.2, CA "Observed on")

RAISE_DETAIL_KEYS = {"observed_on", "clause", "due_on", "recipient_type", "recipient", "recipient_person_id", "replaces_car_ref"}

RECIPIENT_LABELS = {"abattoir": "abattoir", "supplier": "supplier", "service_provider": "service provider", "fsa_staff": "FSA staff"}

# flag codes and the words the regional manager reads
FLAG_TEXT = {
    "observed_in_future": "date to be checked: observed on a date after the raise",
    "observed_long_ago": f"date to be checked: observed more than {OBSERVED_DAYS_BACK} days before the raise",
    "due_before_observed": "date to be checked: due before the date observed",
    "due_date_not_set": "due date not set",
    "raiser_is_recipient": "the raiser named himself or herself as the FSA-staff recipient",
    "recipient_person_unknown": "the FSA-staff recipient named is not on the people list",
    # batch A part 2, PICKLIST: picked on the phone (perhaps offline) but not on this abattoir's pick list when the raise arrived
    "recipient_not_on_list": "the FSA-staff recipient named is not (or no longer) an inspector or vet of this abattoir with a login",
    "replaces_unknown": "replaces a CAR number that is not known",
    "replaces_not_to_be_replaced": "replaces a CAR that was not withdrawn 'to be replaced'",
    "replaces_already_replaced": "replaces a CAR that was already replaced",
}


# ---- Follow-up box speed fix (17 Nov 2026): the rows of many CARs read in bulk, for READING only ----
# Inside `bulk_loaded(ncs)` the helpers below take a CAR's rows from memory instead of asking the database once per CAR. Outside it (every
# write path: raise, issue, reply, check, review, withdrawal, the prints, the register) nothing changes: the context is never opened there.
# The answers are the same as the database's: the same filters, the same order (`.first()` on an unordered query = lowest primary key).
_BULK = contextvars.ContextVar("imi_car_bulk", default=None)


class _Bulk:
    def __init__(self, ncs):
        from .models import LedgerEvent, NcCheck, NcDueChange, NcIssue, NcReceipt, NcReply, NcReview, NcWithdrawal
        self.ids = {nc.pk for nc in ncs}
        ids = list(self.ids)
        # fix batch 4 (19 Nov 2026), register speed: the people each row names come in the same query (no question per CAR)
        self.issue = {i.nc_id: i for i in NcIssue.objects.filter(nc_id__in=ids).select_related("issued_by", "recipient_person")}
        self.detail = {d.nc_id: d for d in NcDetail.objects.filter(nc_id__in=ids).select_related("recipient_person")}
        self.names = {}                                   # may_see_staff_name, once per (viewer, abattoir) while the block runs
        self.withdrawal = {w.nc_id: w for w in NcWithdrawal.objects.filter(nc_id__in=ids).select_related("withdrawn_by")}

        def group(qs):
            out = {}
            for r in qs:
                out.setdefault(r.nc_id, []).append(r)
            return out
        self.checks = group(NcCheck.objects.filter(nc_id__in=ids).select_related("entered_by").order_by("pk"))
        self.reviews = group(NcReview.objects.filter(nc_id__in=ids).select_related("reviewed_by").order_by("pk"))
        self.replies = group(NcReply.objects.filter(nc_id__in=ids).select_related("entered_by").order_by("pk"))
        self.receipt_flags = group(NcReceipt.objects.filter(nc_id__in=ids).only("nc_id", "flags").order_by("pk"))
        self.due_changes = group(NcDueChange.objects.filter(nc_id__in=ids).order_by("pk"))
        from .models import NcWordingCorrection          # A9: the corrected wording and level, read in bulk too
        self.corrections = group(NcWordingCorrection.objects.filter(nc_id__in=ids).order_by("correction_no"))
        refs = ([r.check_id for v in self.checks.values() for r in v] + [r.review_id for v in self.reviews.values() for r in v]
                + [r.change_id for v in self.due_changes.values() for r in v])
        self.seq = {}
        if refs:
            for et, ref, seq in LedgerEvent.objects.filter(event_type__in=["nc_check", "nc_review", "nc_due_change"], ref_id__in=refs) \
                    .values_list("event_type", "ref_id", "chain_seq"):
                self.seq[(et, ref)] = seq
        nums = [nc.car_number for nc in ncs if nc.pk in self.withdrawal]
        self.replaced = {}
        if nums:
            for d in (NcDetail.objects.filter(replaces_car_ref__in=nums).exclude(flags__contains=["replaces_not_to_be_replaced"])
                      .exclude(flags__contains=["replaces_already_replaced"]).exclude(flags__contains=["replaces_unknown"])
                      .select_related("record").order_by("recorded_at")):
                self.replaced.setdefault((d.record.abattoir_id, d.replaces_car_ref), d.car_ref)


@contextlib.contextmanager
def bulk_loaded(ncs):
    """Read the follow-up rows of these CARs in a fixed, small number of queries; the CAR helpers use them while the block runs."""
    token = _BULK.set(_Bulk(list(ncs)))
    try:
        yield
    finally:
        _BULK.reset(token)


def _bulk(nc):
    b = _BULK.get()
    return b if b is not None and nc.pk in b.ids else None


def _detail_of(nc):
    b = _bulk(nc)
    return b.detail.get(nc.pk) if b else NcDetail.objects.filter(pk=nc.pk).first()


def issue_of(nc):
    """The CAR's issue row with its issuer and its person (fix batch 4: from the bulk rows inside the register)."""
    from .models import NcIssue
    b = _bulk(nc)
    return b.issue.get(nc.pk) if b else NcIssue.objects.filter(nc=nc).select_related("issued_by", "recipient_person").first()


def car_lock_key(abattoir_id, record_date):
    """A2: the advisory-lock key on abattoir + date; the SAME text as ledger/0031 imi_car_number builds."""
    return f"car:{abattoir_id}:{record_date.isoformat()}"


def next_car_number(rec, area_code):
    """A2: `YYMMDD-PPPPPP-AA-NNN` from the RECORD date (never the phone clock), the abattoir's prefix (made now if missing) and the
    counter per abattoir + date across all shifts. A clash takes the next number; never a refusal (ledger/0031)."""
    with connection.cursor() as cur:
        cur.execute("SELECT imi_car_number(%s, %s, %s)", [str(rec.abattoir_id), rec.record_date, area_code])
        return cur.fetchone()[0]


def _date(v):
    if v is None:
        return None
    if not isinstance(v, str):
        raise Reject("malformed")
    try:
        return datetime.date.fromisoformat(v)
    except ValueError:
        raise Reject("malformed")


def parse_raise_details(p):
    """The optional A1 keys of an nc.raise payload. Only a malformed value is refused (a value of the wrong kind: the built 'malformed'
    refusal); a date or a recipient is never refused for what it says."""
    rtype = p.get("recipient_type", "abattoir")
    if rtype not in RECIPIENT_TYPES:
        raise Reject("malformed")
    rp = p.get("recipient_person_id")
    if rp is not None and (not isinstance(rp, str) or not UUID_RE.match(rp)):
        raise Reject("malformed")
    rep = text(p.get("replaces_car_ref"), 32)
    return {"observed_on": _date(p.get("observed_on")), "due_on": _date(p.get("due_on")),
            "clause": (text(p.get("clause"), 120) or "").strip(), "recipient_type": rtype,
            "recipient": (text(p.get("recipient"), 200) or "").strip(), "recipient_person_id": rp,
            "replaces_car_ref": (rep or "").strip() or None}


def date_flags(observed_on, due_on, raised_on):
    out = []
    if observed_on is not None and observed_on > raised_on:
        out.append("observed_in_future")
    if observed_on is not None and observed_on < raised_on - datetime.timedelta(days=OBSERVED_DAYS_BACK):
        out.append("observed_long_ago")
    if due_on is not None and due_on < (observed_on or raised_on):
        out.append("due_before_observed")
    if due_on is None:
        out.append("due_date_not_set")
    return out


def replacement_flags(ref, abattoir_id):
    """R5-D2a: a bad reference is stored and flagged, never refused. Until withdrawal exists (A6) no CAR is 'withdrawn to be replaced'.
    Fable P3-1 (17 Nov 2026): the CAR replaced is looked up WITHIN the raise's abattoir only; another abattoir's number is 'unknown'."""
    if ref is None:
        return []
    from .models import NonConformance
    if not NonConformance.objects.filter(car_number=ref, record__abattoir_id=abattoir_id).exists():
        return ["replaces_unknown"]
    out = []
    for hook in REPLACEMENT_HOOKS:
        out += hook(ref, abattoir_id)
    if not REPLACEMENT_HOOKS:
        out.append("replaces_not_to_be_replaced")
    return out


REPLACEMENT_HOOKS = []          # A6 adds the withdrawal checks


def write_raise_details(ctx, rec, nc, d):
    """Stored in the raise's own transaction, right after the built row (A1)."""
    from people.models import Person
    flags = []
    person = None
    if d["recipient_person_id"] is not None:
        if d["recipient_type"] != "fsa_staff":
            raise Reject("malformed")                    # a person is named only for an FSA-staff recipient
        person = Person.objects.filter(pk=uuid.UUID(d["recipient_person_id"])).first()
        if person is None:
            flags.append("recipient_person_unknown")
    if person is not None and person.pk == ctx.person.pk:
        flags.append("raiser_is_recipient")
    elif person is not None:
        from people.staff_list import on_staff_list          # PICKLIST: stored and flagged, never refused (R-N2)
        if not on_staff_list(person, rec.abattoir):
            flags.append("recipient_not_on_list")
    flags += replacement_flags(d["replaces_car_ref"], rec.abattoir_id)
    raised_on = ctx.entered.astimezone(SA).date()
    return NcDetail.objects.create(nc=nc, record=rec, car_ref=nc.car_number, observed_on=d["observed_on"], clause=d["clause"],
                                   due_on=d["due_on"], recipient_type=d["recipient_type"], recipient=d["recipient"],
                                   recipient_person=person, replaces_car_ref=d["replaces_car_ref"],
                                   date_flags=date_flags(d["observed_on"], d["due_on"], raised_on), flags=flags)


# Fable part 2 (18 Nov 2026), P1-1 sweep: "the raiser named himself as the recipient" names the recipient wherever the raiser's name is
# shown (the register's N4 goes to every record reader). Only a viewer who may see the staff name reads it; everyone else reads this.
RAISER_FLAG_HIDDEN = "the FSA-staff recipient is to be checked by the regional manager"
# Fix batch 4 (19 Nov 2026), Fable re-check P3-1: the neutral sentence was printed for the raiser case ONLY, so it still marked that case.
# Now the three recipient flags all read the same one sentence for a viewer who may not see the name (once per CAR).
RECIPIENT_FLAGS_HIDDEN = ("raiser_is_recipient", "recipient_person_unknown", "recipient_not_on_list")


def detail_view(det, viewer=None, abattoir=None):
    """What every list shows for the raise details; an old non-conformance (no row) still shows ('due date not set'). No viewer = the
    record state (the same for every reader): the three recipient flags in one neutral sentence."""
    if det is None:
        return {"observed_on": None, "clause": "", "due_on": None, "recipient_type": "abattoir", "recipient_type_label": "abattoir",
                "replaces_car_ref": None, "flags": ["due_date_not_set"], "flag_texts": [FLAG_TEXT["due_date_not_set"]], "has_detail": False}
    fl = list(det.date_flags) + list(det.flags)
    open_ = abattoir is not None and may_see_staff_name(viewer, abattoir)
    texts = []
    for f in fl:
        t = RAISER_FLAG_HIDDEN if f in RECIPIENT_FLAGS_HIDDEN and not open_ else FLAG_TEXT.get(f, f)
        if t not in texts:
            texts.append(t)
    return {"observed_on": det.observed_on.isoformat() if det.observed_on else None, "clause": det.clause,
            "due_on": det.due_on.isoformat() if det.due_on else None, "recipient_type": det.recipient_type,
            "recipient_type_label": RECIPIENT_LABELS[det.recipient_type], "replaces_car_ref": det.replaces_car_ref,
            "flags": fl, "flag_texts": texts, "has_detail": True}


# ---------------- A3: issue, the CAR print and the register print ----------------
import hashlib
import json

from people.scope import current_assignments

# Louis, 16 Nov 2026 (second sheet, answer 4): the NAME of an FSA staff member on a CAR against him is seen only by his own manager (the
# regional manager in scope) and the IMI manager. ASSUMPTION: no "VPH" role exists in the code, so none is listed here; add its role code
# to this set when it exists. Everyone else, and every print for an abattoir, auditor or the Department, sees "FSA staff".
STAFF_NAME_ROLES = {"rm", "imi_manager"}

SIGNED_SHOWN_KEYS = ("car_ref", "record_date", "department", "level", "description", "immediate_action", "clause", "observed_on")


def _canon(o):
    return json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sha(o):
    return hashlib.sha256(_canon(o).encode("utf-8")).hexdigest()


def car_fixed_lines(nc):
    """The CAR lines the inspector sees before he signs at issue (current wording: A9, the regional manager's correction counts). Their
    fingerprint is `car_hash`."""
    from .carcorrect import wording
    det = _detail_of(nc)
    w = wording(nc)
    return {"car_ref": nc.car_number, "record_date": nc.record.record_date.isoformat(), "department": w["area"], "level": w["level"],
            "description": w["description"], "immediate_action": w["immediate_action"] or "", "clause": w["clause"] or "",
            "observed_on": det.observed_on.isoformat() if det and det.observed_on else None}


def car_hash(nc):
    return sha(car_fixed_lines(nc))


def may_see_staff_name(person, abattoir):
    if person is None:
        return False
    b = _BULK.get()
    if b is not None:                       # fix batch 4: inside a bulk read the answer is worked out once per viewer and abattoir
        key = (person.pk, abattoir.pk)
        if key not in b.names:
            b.names[key] = _may_see_staff_name(person, abattoir)
        return b.names[key]
    return _may_see_staff_name(person, abattoir)


def _may_see_staff_name(person, abattoir):
    for a in current_assignments(person):
        if a.role_id not in STAFF_NAME_ROLES:
            continue
        if a.role_id == "imi_manager":
            return True
        if a.scope_type == "national" or (a.scope_type == "province" and a.scope_value == abattoir.province) \
                or (a.scope_type == "abattoir" and a.scope_value == abattoir.code):
            return True
    return False


def recipient_shown(rtype, name, person_row, viewer, abattoir, external=False):
    """What a viewer sees as the recipient's name. Supplier, service provider and abattoir names follow the access of the record; an
    FSA staff member's name only for STAFF_NAME_ROLES and never on a print meant for outside FSA."""
    if rtype == "fsa_staff":
        if external or not may_see_staff_name(viewer, abattoir):
            return "FSA staff"
        if person_row is not None:
            return f"{person_row.display_name}" + (f" ({name})" if name else "")
        return name or "FSA staff"
    if rtype == "abattoir" and not name:
        return abattoir.name
    return name


def find_nc(rec, p):
    from .models import NonConformance
    qs = NonConformance.objects.filter(record=rec)
    try:
        if isinstance(p.get("nc_id"), str):
            return qs.filter(pk=uuid.UUID(p["nc_id"])).first()
        if isinstance(p.get("nc_message_id"), str):         # offline: the phone names the nc.raise message (as line.release does)
            return qs.filter(message_id=uuid.UUID(p["nc_message_id"])).first()
    except ValueError:
        return None
    return None


ISSUE_KEYS = {"nc_id", "nc_message_id", "recipient_type", "recipient", "recipient_person_id", "due_on", "paper_car_no", "signature_png",
              "car_hash", "done_on_record_id"}
ISSUE_HOOKS = []            # later items: refusals at issue (A6: a withdrawn CAR is not issued)
AFTER_ISSUE_HOOKS = []      # later items: what happens after an issue (A4: a reply that arrived first is attached)


def _done_on(p):
    v = p.get("done_on_record_id")
    if v is None:
        return None
    if not isinstance(v, str) or not UUID_RE.match(v):
        raise Reject("malformed")
    from .models import DailyRecord
    return DailyRecord.objects.filter(pk=uuid.UUID(v)).first()


def issue_view(i, viewer=None, external=False):
    if i is None:
        return None
    ab = i.record.abattoir
    return {"issued_at": i.issued_at.astimezone(SA).isoformat(timespec="seconds"), "issued_by": i.issued_by.display_name,
            "recipient_type": i.recipient_type, "recipient_type_label": RECIPIENT_LABELS[i.recipient_type],
            "recipient": recipient_shown(i.recipient_type, i.recipient, i.recipient_person, viewer, ab, external),
            "due_on": i.due_on.isoformat(), "due_added_at_issue": i.due_added_at_issue, "paper_car_no": i.paper_car_no}


# ---------------- A4: receipt and reply; rounds (round 1 here, later rounds from A7 and A8) ----------------
REPLY_KEYS = {"nc_id", "nc_message_id", "root_cause", "corrective_action", "corrected_on", "corrected_by", "signed_on_paper", "round_no",
              "done_on_record_id"}
RECEIPT_KEYS = {"nc_id", "nc_message_id", "received_by", "received_on", "signed_on_paper", "round_no", "done_on_record_id"}
ROUND_SOURCES = []           # fn(nc) -> [(chain_seq, due_on, why)]: rows that START a new round (A7 'not effective', A8 'returned')
LATE_ARRIVAL_HOOKS = []      # fn(nc) -> [flag]: A6 'arrived after the CAR was withdrawn', A8 'arrived after the CAR was closed'

MARK = "entered by the inspector for the recipient ({})"
NOT_SIGNED = "NOT signed by the recipient"


def rounds(nc):
    """[{no, due_on, starts}] in order. Round 1 starts at issue (due date of the issue); none before the issue (N4)."""
    from .models import NcIssue
    b = _bulk(nc)
    i = b.issue.get(nc.pk) if b else NcIssue.objects.filter(nc=nc).first()
    if i is None:
        return []
    out = [{"no": 1, "due_on": i.due_on, "starts": "issue"}]
    later = []
    for fn in ROUND_SOURCES:
        later += fn(nc)
    for n, (_, due, why) in enumerate(sorted(later, key=lambda x: x[0][1] if isinstance(x[0], tuple) else x[0]), start=2):
        out.append({"no": n, "due_on": due, "starts": why})
    for fn in ROUND_ADJUST:                 # A6: a due date change moves its round's due date
        out = [fn(nc, r) for r in out]
    return out


ROUND_ADJUST = []


def current_round_no(nc):
    r = rounds(nc)
    return r[-1]["no"] if r else 1          # before the issue a message is typed for round 1 (it waits for the issue)


def round_of(p):
    v = p.get("round_no", 1)                # an old phone sends none: round 1 (N3)
    if not isinstance(v, int) or isinstance(v, bool) or v < 1 or v > 999:
        raise Reject("malformed")
    return v


def arrival(nc, round_no, extra_flags=()):
    """(counts, flags) fixed when a follow-up line arrives: only a line for the CURRENT round counts; an earlier or unknown round is
    stored and flagged, never refused (N3, B4); a late arrival after a withdrawal or close is flagged (R-N4)."""
    from .models import NcIssue
    cur = current_round_no(nc)
    flags = list(extra_flags)
    if not NcIssue.objects.filter(nc=nc).exists():
        flags.append("arrived_before_issue")
    if round_no < cur:
        flags.append("typed_for_an_earlier_round")
    elif round_no > cur:
        flags.append("round_number_not_known")
    for fn in LATE_ARRIVAL_HOOKS:
        flags += fn(nc)
    counts = round_no == cur and "typed_by_recipient" not in flags and not any(f.startswith("arrived_after") for f in flags)
    return counts, flags


def recipient_type_of(nc):
    from .models import NcIssue
    b = _bulk(nc)
    i = b.issue.get(nc.pk) if b else NcIssue.objects.filter(nc=nc).first()
    if i is not None:
        return i.recipient_type, i.recipient_person_id
    d = _detail_of(nc)
    return (d.recipient_type, d.recipient_person_id) if d else ("abattoir", None)


def is_recipient(person, nc):
    rtype, pid = recipient_type_of(nc)
    return rtype == "fsa_staff" and pid is not None and person is not None and pid == person.pk


def days_late(corrected_on, due_on):
    if corrected_on is None or due_on is None or corrected_on <= due_on:
        return 0
    return (corrected_on - due_on).days


FOLLOW_FLAG_TEXT = {
    "arrived_before_issue": "arrived before the issue (attached when the CAR was issued)",
    "typed_for_an_earlier_round": "typed for an earlier round: does not count",
    "round_number_not_known": "round number not known: does not count",
    "typed_by_recipient": "typed by the recipient: does not count",
    "corrected_in_future": "date to be checked: corrected on a date after it was typed",
    "corrected_before_observed": "date to be checked: corrected before the date observed",
    "arrived_after_withdrawn": "arrived after the CAR was withdrawn: does not count",
    "arrived_after_closed": "arrived after the CAR was closed: does not count",
}


# Fable review 17 Nov 2026, P1-1: on a CAR against FSA staff, the typed "Corrected by" (reply) and "Received by" (receipt) are NAME fields:
# they follow the recipient's name rule (STAFF_NAME_ROLES only, never on a print for outside FSA, never in the record state). Root cause,
# corrective action, check note, review text and withdrawal reason are notes by nature and are shown as typed.
STAFF_NAME_HIDDEN = "FSA staff"


def is_staff_car(nc):
    """True when the CAR is directed at FSA staff at issue OR was raised so (the stricter of the two, for older rows)."""
    rtype, _ = recipient_type_of(nc)
    if rtype == "fsa_staff":
        return True
    d = _detail_of(nc)
    return d is not None and d.recipient_type == "fsa_staff"


def staff_name_field(value, staff_car, viewer=None, abattoir=None, external=False):
    """A typed name field of a CAR as this viewer may see it (no viewer = the record state, the same for every phone: hidden)."""
    if not staff_car or not value:
        return value
    if external or abattoir is None or not may_see_staff_name(viewer, abattoir):
        return STAFF_NAME_HIDDEN
    return value


def typed_line_by(name, flags, viewer=None, abattoir=None):
    """Fable part 2 (18 Nov 2026), P1-1: WHO typed a follow-up line (reply, check, vet check). A line flagged 'typed_by_recipient' was
    typed by the FSA-staff recipient himself, so his name beside that flag names the recipient: it follows the recipient's name rule
    (no viewer = the record state or the vet's list: always 'FSA staff')."""
    if "typed_by_recipient" not in (flags or ()):
        return name
    return staff_name_field(name, True, viewer, abattoir)


def reply_view(r, rtype, staff_car=None):
    flags = list(r.flags)
    staff = rtype == "fsa_staff" if staff_car is None else staff_car
    return {"reply_id": str(r.reply_id), "round_no": r.round_no, "counts": r.counts, "root_cause": r.root_cause,
            "corrective_action": r.corrective_action, "corrected_on": r.corrected_on.isoformat() if r.corrected_on else None,
            "corrected_by": staff_name_field(r.corrected_by, staff), "signed_on_paper": r.signed_on_paper,
            "mark": MARK.format(RECIPIENT_LABELS[rtype]), "not_signed": None if r.signed_on_paper else NOT_SIGNED,
            "entered_by": typed_line_by(r.entered_by.display_name, flags), "flags": flags,
            "flag_texts": [FOLLOW_FLAG_TEXT.get(f, f) for f in flags],
            "recorded_at": r.recorded_at.astimezone(SA).isoformat(timespec="seconds")}


def counting_reply(nc, round_no):
    from .models import NcReply
    b = _bulk(nc)
    if b:
        rows = [r for r in b.replies.get(nc.pk, []) if r.round_no == round_no and r.counts]
        return max(rows, key=lambda r: r.recorded_at) if rows else None
    return NcReply.objects.filter(nc=nc, round_no=round_no, counts=True).order_by("-recorded_at").first()


# ---------------- A5: statuses and flags, calculated on the server (2.4); overdue by the South African calendar date ----------------
from django.utils import timezone

NOT_ISSUED_RED_DAYS = 2      # ASSUMPTION, TO CONFIRM (N4): "raised, not issued" turns red from the 2nd calendar day after the raise
WITHDRAWN_HOOKS = []         # A6: fn(nc) -> dict or None (the withdrawal)
CLOSED_HOOKS = []            # A8: fn(nc) -> dict or None ({"how": "accepted" | "closed_no_reply", "round_no": n, ...})
EFFECTIVE_CHECK_HOOKS = []   # A7: fn(nc, round_no) -> bool (an effective on-site check counts in this round)
EXTRA_FLAG_HOOKS = []        # later items: fn(nc, st) -> [flag]
STATUS_WORDS = {"withdrawn": "withdrawn", "closed": "closed", "raised": "raised, not issued", "issued": "issued, no reply yet",
                "awaiting_check": "awaiting the check on site", "awaiting_review": "awaiting the office review"}


def _first(hooks, *a):
    for fn in hooks:
        v = fn(*a)
        if v:
            return v
    return None


def car_status(nc, now=None):
    """{status, status_text, closed, flags, round_no, due_on, days_overdue, not_issued_days}. Order (2.4): withdrawn; closed; raised (not
    issued); issued (current round has no counting reply); awaiting_check (Major or Critical, a reply but no effective check in this round);
    awaiting_review. Overdue = the SA calendar date is after the current round's due date AND the current round has no counting reply."""
    today = (now or timezone.now()).astimezone(SA).date()
    st = {"flags": [], "closed": False, "round_no": None, "due_on": None, "days_overdue": 0, "not_issued_days": None}
    w = _first(WITHDRAWN_HOOKS, nc)
    rs = rounds(nc)
    cur = rs[-1] if rs else None
    if cur:
        st["round_no"], st["due_on"] = cur["no"], cur["due_on"].isoformat()
    if w:
        st.update(status="withdrawn", withdrawal=w)
    else:
        c = _first(CLOSED_HOOKS, nc)
        if c:
            st.update(status="closed", closed=True, closure=c)
            if c.get("late_days"):
                st["flags"].append("closed_late")
        elif cur is None:
            n = (today - nc.raised_at.astimezone(SA).date()).days
            st.update(status="raised", not_issued_days=n)
            if n >= NOT_ISSUED_RED_DAYS:
                st["flags"].append("not_issued_reminder")
        else:
            reply = counting_reply(nc, cur["no"])
            if reply is None:
                st["status"] = "issued"
                if today > cur["due_on"]:
                    st["flags"].append("overdue")
                    st["days_overdue"] = (today - cur["due_on"]).days
            elif _level(nc) == "Minor" or _first(EFFECTIVE_CHECK_HOOKS, nc, cur["no"]):
                st["status"] = "awaiting_review"
            else:
                st["status"] = "awaiting_check"
    for fn in EXTRA_FLAG_HOOKS:
        st["flags"] += fn(nc, st)
    st["status_text"] = STATUS_WORDS[st["status"]]
    if st["status"] == "raised":
        st["status_text"] = f"raised, not issued, {st['not_issued_days']} day(s)"
    st["flag_texts"] = [STATUS_FLAG_TEXT.get(f, FOLLOW_FLAG_TEXT.get(f, FLAG_TEXT.get(f, f))) for f in st["flags"]]
    if "overdue" in st["flags"]:
        st["flag_texts"][st["flags"].index("overdue")] = f"OVERDUE {st['days_overdue']} day(s)"
    return st


def _level(nc):
    """A9 (2.5): the CORRECTED level counts everywhere, also for the check on site (D3)."""
    from .carcorrect import level_of
    return level_of(nc)


STATUS_FLAG_TEXT = {"not_issued_reminder": "issue this CAR (raised, not issued)", "closed_late": "closed late",
                    "overdue": "OVERDUE", "date_to_be_checked": "date to be checked", "late_arrival": "a late line arrived (see the CAR)"}


def date_check_flags(nc, st):
    """'date to be checked' (R-N3) when the raise or any follow-up line carries a date flag; 'late arrival' when a line arrived after the
    CAR was closed or withdrawn, for an earlier round or with an unknown round (shown to the regional manager)."""
    from .models import NcReceipt, NcReply
    out = []
    det = _detail_of(nc)
    dflags = [f for f in (det.date_flags if det else []) if f != "due_date_not_set"]
    b = _bulk(nc)
    if b:
        lines = [r.flags for r in b.replies.get(nc.pk, [])] + [r.flags for r in b.receipt_flags.get(nc.pk, [])]
    else:
        lines = list(NcReply.objects.filter(nc=nc).values_list("flags", flat=True)) + list(NcReceipt.objects.filter(nc=nc).values_list("flags", flat=True))
    if dflags or any(f.startswith("corrected_") for fl in lines for f in fl):
        out.append("date_to_be_checked")
    # fix batch 4, item 5b (A14 report finding 3): the inspector's own checks on site count for "late arrival" too (as the vet's do)
    if b:
        checks = [r.flags for r in b.checks.get(nc.pk, [])]
    else:
        from .models import NcCheck
        checks = list(NcCheck.objects.filter(nc=nc).values_list("flags", flat=True))
    if any(f in ("typed_for_an_earlier_round", "round_number_not_known") or f.startswith("arrived_after") for fl in lines + checks for f in fl):
        out.append("late_arrival")
    return out


EXTRA_FLAG_HOOKS.append(date_check_flags)


# ---------------- A6: due date changes and withdrawal (2.3 steps 7, 10; Louis Q2, Q3, second sheet answer 3) ----------------
def _due_changes(nc, round_no):
    from .models import LedgerEvent, NcDueChange
    b = _bulk(nc)
    if b:
        rows = [r for r in b.due_changes.get(nc.pk, []) if r.round_no == round_no]
        return sorted(rows, key=lambda r: b.seq.get(("nc_due_change", r.change_id), 0))
    rows = list(NcDueChange.objects.filter(nc=nc, round_no=round_no))
    if not rows:
        return []
    seq = dict(LedgerEvent.objects.filter(event_type="nc_due_change", ref_id__in=[r.change_id for r in rows]).values_list("ref_id", "chain_seq"))
    return sorted(rows, key=lambda r: seq.get(r.change_id, 0))


def pre_issue_due(nc):
    """The due date the issue must carry: the inspector's latest change before the issue, else the one set at raise (or None)."""
    ch = _due_changes(nc, 0)
    if ch:
        return ch[-1].due_on
    d = _detail_of(nc)                    # A15 walk 6 fix: from the bulk rows inside the Follow-up box (no extra question per CAR)
    return d.due_on if d else None


def _round_due(nc, r):
    ch = _due_changes(nc, r["no"])
    if ch:
        r["due_on"] = ch[-1].due_on
        r["due_changed"] = True
    return r


def withdrawal_of(nc):
    from .models import NcWithdrawal
    b = _bulk(nc)
    w = b.withdrawal.get(nc.pk) if b else NcWithdrawal.objects.filter(pk=nc.pk).select_related("withdrawn_by").first()
    if w is None:
        return None
    rep = replaced_by(nc)
    return {"kind": w.kind, "reason": w.reason, "by": w.withdrawn_by.display_name,
            "at": w.recorded_at.astimezone(SA).isoformat(timespec="seconds"), "status_at_withdrawal": w.status_at_withdrawal,
            "replaced_by": rep, "awaiting_replacement": w.kind == "to_be_replaced" and rep is None}


def replaced_by(nc):
    """The FIRST later CAR that names this one in `replaces_car_ref` while it was withdrawn 'to be replaced' (others are flagged)."""
    b = _bulk(nc)
    if b and nc.pk in b.withdrawal:
        return b.replaced.get((nc.record.abattoir_id, nc.car_number))
    # Fable P3-1: only a raise of the SAME abattoir replaces it (an old-style number is not unique across abattoirs)
    d = (NcDetail.objects.filter(replaces_car_ref=nc.car_number, record__abattoir_id=nc.record.abattoir_id)
         .exclude(flags__contains=["replaces_not_to_be_replaced"]).exclude(flags__contains=["replaces_already_replaced"])
         .exclude(flags__contains=["replaces_unknown"]).order_by("recorded_at").first())
    return d.car_ref if d else None


def _replacement_flags(ref, abattoir_id):
    from .models import NcWithdrawal, NonConformance
    old = NonConformance.objects.filter(car_number=ref, record__abattoir_id=abattoir_id).select_related("record").first()
    w = NcWithdrawal.objects.filter(pk=old.pk).first() if old else None
    if w is None or w.kind != "to_be_replaced":
        return ["replaces_not_to_be_replaced"]
    if replaced_by(old) is not None:
        return ["replaces_already_replaced"]
    return []


def _withdrawn_late(nc):
    from .models import NcWithdrawal
    return ["arrived_after_withdrawn"] if NcWithdrawal.objects.filter(pk=nc.pk).exists() else []


def _refuse_issue_when_withdrawn(ctx, rec, nc):
    from .models import NcWithdrawal
    if NcWithdrawal.objects.filter(pk=nc.pk).exists():
        raise Reject("car_withdrawn")


def withdrawn_text(w, external=False):
    s = "WITHDRAWN" + (f", replaced by CAR {w['replaced_by']}" if w["replaced_by"] else (", awaiting replacement" if w["awaiting_replacement"] else ""))
    return s + f" ({'raised in error' if w['kind'] == 'raised_in_error' else 'to be replaced'}; by {w['by']} on {w['at'][:10]}: {w['reason']})"


REPLACEMENT_HOOKS.append(_replacement_flags)
WITHDRAWN_HOOKS.append(withdrawal_of)
LATE_ARRIVAL_HOOKS.append(_withdrawn_late)
ISSUE_HOOKS.append(_refuse_issue_when_withdrawn)
ROUND_ADJUST.append(_round_due)
FOLLOW_FLAG_TEXT["arrived_after_withdrawn"] = "arrived after the CAR was withdrawn: does not count"
STATUS_FLAG_TEXT["awaiting_replacement"] = "withdrawn to be replaced: awaiting replacement"


# ---------------- A7: the inspector's check on site; 'not effective' starts a new round (2.3 step 5, 2.4; D3, P1-4) ----------------
CHECK_KEYS = {"nc_id", "nc_message_id", "effective", "note", "new_due_on", "recheck_value", "recheck_limit", "recheck_direction",
              "round_no", "done_on_record_id"}


def _not_effective_rounds(nc):
    from .models import LedgerEvent, NcCheck
    b = _bulk(nc)
    if b:
        return [((1, b.seq.get(("nc_check", r.check_id), 0)), r.new_due_on, "check on site: not effective")
                for r in b.checks.get(nc.pk, []) if r.counts and not r.effective]
    rows = list(NcCheck.objects.filter(nc=nc, counts=True, effective=False))
    seq = dict(LedgerEvent.objects.filter(event_type="nc_check", ref_id__in=[r.check_id for r in rows]).values_list("ref_id", "chain_seq"))
    return [((1, seq.get(r.check_id, 0)), r.new_due_on, "check on site: not effective") for r in rows]


def _effective_check(nc, round_no):
    from .models import NcCheck
    b = _bulk(nc)
    if b:
        return any(r.round_no == round_no and r.counts and r.effective for r in b.checks.get(nc.pk, []))
    return NcCheck.objects.filter(nc=nc, round_no=round_no, counts=True, effective=True).exists()


def check_view(c):
    return {"check_id": str(c.check_id), "round_no": c.round_no, "effective": c.effective, "note": c.note, "counts": c.counts,
            "new_due_on": c.new_due_on.isoformat() if c.new_due_on else None, "by": typed_line_by(c.entered_by.display_name, c.flags),
            "date": c.recorded_at.astimezone(SA).date().isoformat(),
            "recheck": {"value": str(c.recheck_value), "limit": str(c.recheck_limit), "direction": c.recheck_direction,
                        "result": c.recheck_result} if c.recheck_value is not None else None,
            "flags": list(c.flags), "flag_texts": [FOLLOW_FLAG_TEXT.get(f, f) for f in c.flags]}


ROUND_SOURCES.append(_not_effective_rounds)
EFFECTIVE_CHECK_HOOKS.append(_effective_check)


# ---------------- A8: the office review and close without reply (2.3 steps 6, 11; Louis's second sheet answers 1, 2) ----------------
STAFF_CAR_REVIEW_ROLES = {"rm", "imi_manager"}     # Louis, 16 Nov 2026, answer 1: an FSA-staff CAR only by these (database: ledger/0041)


def _returned_rounds(nc):
    from .models import LedgerEvent, NcReview
    b = _bulk(nc)
    if b:
        return [((2, b.seq.get(("nc_review", r.review_id), 0)), r.new_due_on, "returned by the office review")
                for r in b.reviews.get(nc.pk, []) if r.outcome == "returned"]
    rows = list(NcReview.objects.filter(nc=nc, outcome="returned"))
    seq = dict(LedgerEvent.objects.filter(event_type="nc_review", ref_id__in=[r.review_id for r in rows]).values_list("ref_id", "chain_seq"))
    return [((2, seq.get(r.review_id, 0)), r.new_due_on, "returned by the office review") for r in rows]


def closure_of(nc):
    from .models import NcReview
    b = _bulk(nc)
    if b:
        r = next((x for x in b.reviews.get(nc.pk, []) if x.outcome in ("accepted", "closed_no_reply")), None)   # lowest pk, as .first()
    else:
        r = NcReview.objects.filter(nc=nc, outcome__in=["accepted", "closed_no_reply"]).select_related("reviewed_by").first()
    if r is None:
        return None
    out = {"how": r.outcome, "by": r.reviewed_by.display_name, "at": r.recorded_at.astimezone(SA).isoformat(timespec="seconds"),
           "round_no": r.round_no, "text": r.review_text, "accepted_without_check": r.accepted_without_check, "late_days": 0}
    if r.outcome == "accepted":
        reply = counting_reply(nc, r.round_no)
        due = next((x["due_on"] for x in rounds(nc) if x["no"] == r.round_no), None)
        out["late_days"] = days_late(reply.corrected_on if reply else None, due)
    return out


def _closed_late(nc):
    from .models import NcReview
    return ["arrived_after_closed"] if NcReview.objects.filter(nc=nc, outcome__in=["accepted", "closed_no_reply"]).exists() else []


ROUND_SOURCES.append(_returned_rounds)
CLOSED_HOOKS.append(closure_of)
LATE_ARRIVAL_HOOKS.append(_closed_late)
