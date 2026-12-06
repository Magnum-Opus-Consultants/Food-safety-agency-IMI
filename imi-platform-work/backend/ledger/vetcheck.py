"""Batch A part 2, item A14 (design addendum 11 v2.6, 2.3 step 5, 2.4, 2.6; D3, P2-1, P2-12, N3): the vet's check on site, on the vet's page.

A vet has no registered phone, so the vet's check is a vet action on the website (`vet.nc_check`, permission `vet.nc_check`), as the
built vet decisions are (P2-1). It is the inspector's check (A7) in every rule:
- effective yes/no and a note; "not effective" MUST carry a new due date and starts a new round with it (P1-4); the page cannot send
  "not effective" without one, and the server refuses it ('due_date_required');
- the page sends the round it showed (`round_no`, required); only a line of the CURRENT round counts; an earlier or unknown round, or a
  line after the close or the withdrawal, is stored, flagged for the regional manager and does not count (N3, B4, R-N4);
- a check typed by the FSA-staff recipient himself is stored, flagged and does not count (R5-D1);
- only a signed-in vet of that abattoir (`has_login`, scope) (P2-12); only on an issued CAR.
Louis's ruling (vet slice 2, 14 Nov 2026, for part 2): where both exist, the vet's own decision counts over the inspector's entry. Read for
the check on site as: in the SAME round the vet's check is the effective one. A vet's "not effective" after the inspector's "effective"
starts the new round; an inspector's check arriving after a counting vet check of that round is stored, flagged ('vet_check_counts') and
does not count. A vet's check of a round the inspector's "not effective" already closed is "typed for an earlier round" (N3): it does not
count and is flagged for the regional manager (question for Louis in the A14 report).
The database holds the same walls on its own (ledger/0071).
"""
import uuid

from django.db import DatabaseError
from django.http import Http404
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from people.scope import abattoirs_in_scope

from . import car, carviews
from .models import LedgerEvent, NcIssue, NcReview, NcVetCheck, NcWithdrawal, NonConformance
from .sync import SA, SQLSTATE_REASONS, Reject, text
from .vet import _locked, _vet_receipt, _vet_record

SQLSTATE_REASONS.update({"IMI70": "car_not_issued", "IMI71": "refused_by_database", "IMIF5": "check_before_reply"})
car.FOLLOW_FLAG_TEXT["vet_check_counts"] = "the vet's check of this round counts: this one does not"
# Fable part 2 (18 Nov 2026), P2-1: a vet's check of a round with no counting reply is stored, flagged and never counts (database: IMIF5)
car.FOLLOW_FLAG_TEXT["check_before_reply"] = "no reply in this round yet: the check on site does not count"
CHECK_STATUSES = ("awaiting_check", "awaiting_review")      # where the vet's page offers the check (the round has a counting reply)
MARK = "the vet's own check"
KEYS = {"effective", "note", "new_due_on", "round_no"}


# ---------------- reading (with the Follow-up box's bulk rows when they are loaded) ----------------
def _rows(nc):
    """The vet's check lines of this CAR in ledger order: [(chain_seq, row)]."""
    b = car._bulk(nc)
    if b is not None:
        if not hasattr(b, "vet_checks"):
            rows = list(NcVetCheck.objects.filter(nc_id__in=list(b.ids)).select_related("vet").order_by("pk"))
            seq = dict(LedgerEvent.objects.filter(event_type="nc_vet_check", ref_id__in=[r.check_id for r in rows]).values_list("ref_id", "chain_seq"))
            b.vet_checks = {}
            for r in rows:
                b.vet_checks.setdefault(r.nc_id, []).append((seq.get(r.check_id, 0), r))
            for v in b.vet_checks.values():
                v.sort(key=lambda x: x[0])
        return b.vet_checks.get(nc.pk, [])
    rows = list(NcVetCheck.objects.filter(nc=nc).select_related("vet"))
    if not rows:
        return []
    seq = dict(LedgerEvent.objects.filter(event_type="nc_vet_check", ref_id__in=[r.check_id for r in rows]).values_list("ref_id", "chain_seq"))
    return sorted(((seq.get(r.check_id, 0), r) for r in rows), key=lambda x: x[0])


def _not_effective_rounds(nc):
    """ROUND_SOURCES: a counting vet 'not effective' starts a new round, exactly as the inspector's does (same ledger-order key)."""
    return [((1, s), r.new_due_on, "the vet's check on site: not effective") for s, r in _rows(nc) if r.counts and not r.effective]


def _effective(nc, round_no):
    return any(r.round_no == round_no and r.counts and r.effective for _, r in _rows(nc))


def vet_check_counts_in(nc, round_no):
    """For the inspector's nc.check: a counting vet check of this round already exists (then the inspector's does not count)."""
    return any(r.round_no == round_no and r.counts for _, r in _rows(nc))


def _late_flag(nc, st):
    """'late arrival' for the regional manager when a vet's line came for an earlier or unknown round, or after the close or withdrawal."""
    if "late_arrival" in st["flags"]:
        return []
    late = any(f in ("typed_for_an_earlier_round", "round_number_not_known") or f.startswith("arrived_after")
               for _, r in _rows(nc) for f in r.flags)
    return ["late_arrival"] if late else []


car.EXTRA_FLAG_HOOKS.append(_late_flag)
car.ROUND_SOURCES.append(_not_effective_rounds)
car.EFFECTIVE_CHECK_HOOKS.append(_effective)


def view(r):
    return {"check_id": str(r.check_id), "round_no": r.round_no, "effective": r.effective, "note": r.note, "counts": r.counts,
            "new_due_on": r.new_due_on.isoformat() if r.new_due_on else None,
            "vet": car.typed_line_by(r.vet.display_name, r.flags), "mark": MARK,         # Fable part 2 P1-1: never his name beside the flag
            "date": r.recorded_at.astimezone(SA).date().isoformat(), "flags": list(r.flags),
            "flag_texts": [car.FOLLOW_FLAG_TEXT.get(f, f) for f in r.flags]}


def _state(nc, c):
    c["vet_checks"] = [view(r) for _, r in _rows(nc)]


def _n9(nc):
    """N9 / the print's check line: the LAST counting check of either kind (the vet's counts over the inspector's in one round, and an
    inspector's line after a counting vet line of that round never counts, so the last counting line is the one that decides)."""
    vets = [r for _, r in _rows(nc) if r.counts]
    if not vets:
        return None
    ins = [c for c in carviews._checks(nc) if c.counts]
    last_v = vets[-1]
    if ins and ins[-1].recorded_at > last_v.recorded_at:
        return None                                       # the inspector's line is the later one: A7's text stands
    return f"vet {last_v.vet.display_name}, {last_v.recorded_at.astimezone(SA).date().isoformat()}, effective: {'Yes' if last_v.effective else 'No'}"


def _register(nc, row, viewer, external):
    t = _n9(nc)
    if t:
        row["N9"] = t


def _print(nc, out, viewer, external):
    t = _n9(nc)
    if t:
        out["check_on_site"] = t


carviews.CAR_STATE_HOOKS.append(_state)
carviews.REGISTER_HOOKS.append(_register)
carviews.PRINT_HOOKS.append(_print)


# ---------------- the vet's page ----------------
def _respond(fn):
    from django.db import transaction
    try:
        with transaction.atomic():
            return fn()
    except Reject as r:
        return Response({"reason_code": r.code, **r.extra}, status=422 if r.code in ("malformed", "due_date_required") else 409)
    except DatabaseError as e:
        state = getattr(getattr(e, "__cause__", None), "sqlstate", None)
        return Response({"reason_code": SQLSTATE_REASONS.get(state, "refused_by_database")}, status=409)


class VetNcCheckView(APIView):
    """POST: the vet's check on site of one CAR (A14). Body: effective (yes/no), note, new_due_on (required with 'not effective'),
    round_no (the round the page showed, required). Only a signed-in vet of the CAR's abattoir."""
    http_method_names = ["post", "options"]
    required_permission = "vet.nc_check"

    def post(self, request, record_id, nc_id):
        me, rec = _vet_record(request, record_id, self.required_permission)        # login and scope FIRST: an outsider learns nothing
        try:
            nc = NonConformance.objects.select_related("record__abattoir").get(pk=uuid.UUID(str(nc_id)), record=rec)
        except (NonConformance.DoesNotExist, ValueError):
            raise Http404
        p = request.data if isinstance(request.data, dict) else {}

        def go():
            if set(p) - KEYS or not isinstance(p.get("effective"), bool) or "round_no" not in p:
                raise Reject("malformed")
            rn = car.round_of(p)
            new_due = car._date(p.get("new_due_on"))
            if not p["effective"] and new_due is None:
                raise Reject("due_date_required")
            note = text(p.get("note") or "", 4000)
            _locked(rec)
            if not NcIssue.objects.filter(nc=nc).exists():
                raise Reject("car_not_issued")
            extra = ["typed_by_recipient"] if car.is_recipient(me, nc) else []
            counts, flags = car.arrival(nc, rn, extra)
            if car.counting_reply(nc, rn) is None:            # Fable part 2 P2-1: nothing to check yet in this round
                counts, flags = False, flags + ["check_before_reply"]
            body = {"nc": str(nc.pk), "effective": p["effective"], "note": note.strip(),
                    "new_due_on": new_due.isoformat() if new_due else None, "round_no": rn}
            c = NcVetCheck.objects.create(nc=nc, record=rec, message=_vet_receipt(me, rec, "nc_check", body), vet=me, effective=p["effective"],
                                          note=note.strip(), new_due_on=None if p["effective"] else new_due, round_no=rn, counts=counts,
                                          flags=flags)
            return Response({"car_number": nc.car_number, "check_id": str(c.check_id), "counts": counts, "flags": flags,
                             "flag_texts": [car.FOLLOW_FLAG_TEXT.get(f, f) for f in flags], "round_no": car.current_round_no(nc),
                             "status": car.car_status(nc)["status"]}, headers={"Cache-Control": "no-store"})
        return _respond(go)


class VetCarsView(APIView):
    """GET: the vet's list of CARs to check on site: Major and Critical CARs of the vet's own abattoirs, issued, neither withdrawn nor
    closed, with the round the page will send. The recipient TYPE only for a CAR to FSA staff (a vet never sees the person's name)."""
    http_method_names = ["get", "options"]
    required_permission = "vet.nc_check"

    def get(self, request):
        from .views import person_of
        me = person_of(request)
        if not getattr(me, "has_login", False):
            raise PermissionDenied("not permitted")
        abs_ = abattoirs_in_scope(me, "vet.nc_check")
        from django.db.models import Q
        from .carcorrect import current
        from .models import NcWordingCorrection
        # integration 18 Nov 2026 (A9 x A14): the CORRECTED level decides (2.5 "the corrected level counts everywhere"), so a raised Minor
        # that the regional manager corrected to Major is on the list and a Major corrected to Minor is not; the wording shown is the
        # current one. Candidates: raised Major/Critical OR corrected at least once; the level is then decided on the current wording.
        ncs = list(NonConformance.objects.filter(Q(level__in=["Major", "Critical"]) | Q(nc_id__in=NcWordingCorrection.objects.values("nc_id")),
                                                 record__abattoir__in=abs_, nc_id__in=NcIssue.objects.values("nc_id"))
                   .exclude(nc_id__in=NcWithdrawal.objects.values("nc_id"))
                   .exclude(nc_id__in=NcReview.objects.filter(outcome__in=["accepted", "closed_no_reply"]).values("nc_id"))
                   .select_related("record__abattoir").order_by("-raised_at"))
        out = []
        with car.bulk_loaded(ncs):
            ncs = [c for c in (current(x) for x in ncs) if c.level in ("Major", "Critical")][:200]
            for nc in ncs:
                st = car.car_status(nc)
                rtype, _ = car.recipient_type_of(nc)
                out.append({"record_id": str(nc.record_id), "nc_id": str(nc.nc_id), "car_number": nc.car_number,
                            "abattoir_code": nc.record.abattoir.code, "record_date": nc.record.record_date.isoformat(), "level": nc.level,
                            "area": nc.area, "description": nc.description, "status": st["status"], "status_text": st["status_text"],
                            "flag_texts": st["flag_texts"], "round_no": st["round_no"], "due_on": st["due_on"],
                            "may_check": st["status"] in CHECK_STATUSES,
                            "recipient_type_label": car.RECIPIENT_LABELS[rtype],
                            "vet_checks": [view(r) for _, r in _rows(nc)]})
        return Response({"cars": out}, headers={"Cache-Control": "no-store"})
