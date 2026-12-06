"""The office website's register routes (Louis's office design: Abattoirs, Non-compliances, Reports), under /api/v1/office/.

Deny by default: every view names its permission (core.access); the scope (which abattoir) is checked on the object or narrows the list
(people.scope). Read-only roles hold only read permissions (register/0003), so they can never write here.

  GET  register/abattoirs                    the SHARED summary other tabs read (exact shape: OFFICE-BUILD-CONTRACT.md)   register.read
  GET  register/list                         the Abattoirs tab: every abattoir in scope with its tier and staffing        register.read
  GET  register/abattoirs/<code>             one abattoir: lines, people on site, last 30 days per species, trend          register.read
  GET  register/cars/<nc_id>                 one CAR for the Non-compliances detail: the register line, its history, the
                                             recorded reply, the abattoir's answers and what THIS viewer may do             record.read
  POST register/records/<rid>/cars/<nc_id>/answer   the abattoir answers its own CAR (role industry, own abattoir)          nc.industry_reply
  GET  register/reports/morning              the morning report card (one day, the viewer's scope)                         record.read
  GET  register/reports/export?report=staff|nc|morning&fmt=pdf|xlsx|docx   the Reports tab's files (A4)                     report.read

The CARs themselves stay in the ledger (one CAR store): the list is the ledger's register (GET cars/register), every manager action is the
ledger's own route (review, withdraw, due-change, correct). Louis's CAR rules are the ledger's; nothing here changes them.
"""
import datetime
import uuid
from collections import defaultdict

from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from ledger import car
from ledger.carviews import _manager_car_action, _shown_reply, _still_open, register_row, REGISTER_DAYS
from ledger.models import DailyRecord, NcIssue, NonConformance, Notification
from ledger.sync import SA, SQLSTATE_REASONS
from ledger.views import person_of
from people.models import Abattoir, Assignment
from people.scope import abattoirs_in_scope, in_scope, permissions_of, roles_with

from . import exports
from . import staffing as S
from .models import AbattoirProfile, IndustryReply

SQLSTATE_REASONS.update({"IMIR1": "not_to_the_abattoir", "IMIR2": "car_closed"})
NO_STORE = {"Cache-Control": "no-store"}
PROVINCES = ["Eastern Cape", "Free State", "Gauteng", "KwaZulu-Natal", "Limpopo", "Mpumalanga", "North West", "Northern Cape", "Western Cape"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
# the report engine's species codes (reports.findings.SPECIES) in the design's words; nothing is ever added across species
SPECIES_NAME = {"Bovine": "Cattle", "Sheep": "Sheep", "Goat": "Goats", "Pig": "Pigs", "Horse": "Horses", "Other": "Other species",
                "": "Species not given"}
SPECIES_ORDER = ["Bovine", "Sheep", "Goat", "Pig", "Horse", "Other", ""]
# red meat units (reg 1): 1 cow = 1, 6 sheep or goats = 1, 4 porkers = 1 (calves count as cattle in Production). ASSUMPTION: a horse = 1.
UNIT_FACTOR = {"Bovine": 1, "Sheep": 1 / 6, "Goat": 1 / 6, "Pig": 0.25, "Horse": 1}
ROLE_ON_SITE = {"inspector": "Inspector", "veterinarian": "Veterinarian"}


def today_sa():
    return timezone.now().astimezone(SA).date()


def nice_day(d):
    return f"{DAYS[(d.weekday() + 1) % 7]} {d.day} {MONTHS[d.month - 1]} {d.year}"


def when_text(t):
    if t is None:
        return ""
    t = t.astimezone(SA)
    return f"{t.day} {MONTHS[t.month - 1]} {t.year} {t:%H:%M}"


# ---------------- the register: one abattoir as the design reads it ----------------
def profile_of(ab):
    """The abattoir's register row; one not captured yet reads as an FSA client with no capacity (nothing is worked out for it)."""
    try:
        return ab.register_profile
    except AbattoirProfile.DoesNotExist:
        return AbattoirProfile(abattoir=ab, kind="P" if ab.species_group == "poultry" else "R", fsa_client=True, operating_days=[1, 2, 3, 4, 5])


def scope_abattoirs(person, permission="register.read"):
    return (abattoirs_in_scope(person, permission).filter(active=True).select_related("register_profile")
            .prefetch_related("lines").order_by("province", "name"))


def staffing_of(abattoirs):
    """{abattoir pk: staffing} from ONE place: the People and designations tab's staffing (designations.staffing, the module behind the
    shared route office/designations/staffing): the guideline plus the register's Department extra, against the people DESIGNATED and
    placed on site; red / amber / green, 'na' (not an FSA client, or no registered capacity). The register never works it out itself."""
    from designations.staffing import req_text, staffing_json, staffing_rows
    out = {}
    for a, b, st, c in staffing_rows(abattoirs):
        j = staffing_json(a, b, st, c)
        band = st["band"] or {}
        d = j["designated"]
        act = [f"{d['MI']} MI"] if d["MI"] else []
        if d["ME"]:
            act.append(f"{d['ME']} ME")
        if d["PME"]:
            act.append(f"{d['PME']} PME II")
        out[a.pk] = {"ex": st["ex"], "status": j["status"], "text": j["text"], "short": j["gap"], "base": j["base"],
                     "total": dict(st["total"]), "extra": j["extra"], "basis": j["basis"],
                     "band": {"rot": bool(band.get("rot")), "cl": bool(band.get("cl"))} if st["band"] else None,
                     "required_text": req_text(st["base"]), "total_text": j["required_text"], "designated": d,
                     "actual_text": "Not FSA" if not b["client"] else (" + ".join(act) or "0") + (f" (+{d['CL']} classifier)" if d["CL"] else ""),
                     "unset": b["kind"] != "G" and b["registered"] is None, "source": "office/designations/staffing"}
    return out


def abattoir_full(ab, st=None):
    pr = profile_of(ab)
    lines = sorted(ab.lines.all(), key=lambda x: x.line_no)
    species = []
    for ln in lines:
        for s in ln.species or []:
            if s not in species:
                species.append(s)
    t = S.tier_of(pr.kind, pr.registered_capacity)
    peo = None
    if pr.kind == "G" and (pr.peo_mi is not None or pr.peo_me is not None):
        peo = {"MI": pr.peo_mi or 0, "ME": pr.peo_me or 0, "ref": pr.peo_ref}
    return {
        "abattoir_id": str(ab.pk), "code": ab.code, "name": ab.name, "province": ab.province,
        "kind": pr.kind, "kind_name": S.KIND_NAME[pr.kind], "schedule": "9" if pr.kind == "P" else "8", "species": species,
        "client": pr.fsa_client, "registration": pr.registration_no,
        "legal": pr.legal_grade, "legal_name": S.LEGAL_NAME.get(pr.legal_grade, "not captured yet"), "legal_note": pr.legal_note,
        "tier": t, "tier_name": S.TIER_NAME[t] if t else "not set", "word": S.word(pr.kind),
        "registered": pr.registered_capacity, "average": pr.average_throughput, "reg_text": S.reg_text(pr.kind, pr.registered_capacity),
        "days": list(pr.operating_days or [1, 2, 3, 4, 5]),
        "lines": [{"no": ln.line_no, "name": ln.name, "species": list(ln.species or []), "type": S.line_type(ln.species)} for ln in lines],
        "extra": S.extra_of(pr), "peo": peo, "staffing": st if st is not None else staffing_of([ab])[ab.pk],
        "captured": not pr._state.adding,
    }


def shared_view(full):
    """The contract's shape for office/register/abattoirs, exactly."""
    return {"code": full["code"], "name": full["name"], "province": full["province"], "schedule": full["schedule"],
            "species": full["species"], "client": full["client"], "registration": full["registration"], "category": full["kind_name"],
            "throughput": {"registered": full["registered"], "average": full["average"]}, "legal_band": full["legal"],
            "lines": full["lines"]}


def scope_words(person, permission="register.read"):
    """National, or which provinces / abattoirs the person sees (for the design's province filter)."""
    national, provinces, own = False, set(), set()
    for a in roles_with(person, permission):
        if a.scope_type == "national":
            national = True
        elif a.scope_type == "province":
            provinces.add(a.scope_value)
        elif a.scope_type == "abattoir":
            own.add(a.scope_value)
    return {"national": national, "provinces": sorted(provinces), "abattoirs": sorted(own)}


class RegisterAbattoirsView(APIView):
    """The shared summary (other tabs read it): every abattoir in the caller's scope."""
    http_method_names = ["get", "options"]
    required_permission = "register.read"

    def get(self, request):
        person = person_of(request)
        rows = list(scope_abattoirs(person))
        st = staffing_of(rows)
        return Response({"abattoirs": [shared_view(abattoir_full(a, st[a.pk])) for a in rows]}, headers=NO_STORE)


class RegisterListView(APIView):
    """The Abattoirs tab (renderAbattoirs): every abattoir in scope with its legal grade, working tier, capacity and staffing."""
    http_method_names = ["get", "options"]
    required_permission = "register.read"

    def get(self, request):
        person = person_of(request)
        rows = list(scope_abattoirs(person))
        st = staffing_of(rows)
        abs_ = [abattoir_full(a, st[a.pk]) for a in rows]
        return Response({"abattoirs": abs_, "scope": scope_words(person), "provinces": PROVINCES,
                         "guideline_label": S.GUIDELINE_LABEL, "reg5_note": S.REG5_NOTE}, headers=NO_STORE)


def _day_facts(ab, start, end):
    """Production head counts, dead on arrival, carcasses and offal condemned per species and day, from the report engine's daily totals
    (reports.DayFact: derived from the ledger, never typed). Nothing is added across species."""
    from reports.models import DayFact
    rows = (DayFact.objects.filter(abattoir=ab, day__gte=start, day__lte=end)
            .filter(Q(finding="PROD", measure="head") | Q(finding="AM", measure="doa") | Q(measure__in=["condemned", "offal_condemned"]))
            .values_list("day", "finding", "species", "measure", "value"))
    out = defaultdict(lambda: defaultdict(lambda: {"head": 0, "doa": 0, "carc": 0, "offal": 0}))
    for day, finding, sp, measure, value in rows:
        k = {"head": "head", "doa": "doa", "condemned": "carc", "offal_condemned": "offal"}[measure]
        if k == "head" and finding != "PROD":
            continue
        out[day][sp][k] += value
    return out


class RegisterAbattoirView(APIView):
    """One abattoir (renderAbattoir): its register row, lines, the people placed there (current assignments), the vet, the last 30 days per
    species and a 30-day trend, from the daily totals."""
    http_method_names = ["get", "options"]
    required_permission = "register.read"

    def get(self, request, code):
        person = person_of(request)
        ab = Abattoir.objects.filter(code=code).select_related("register_profile").prefetch_related("lines").first()
        if ab is None:
            raise Http404
        if not in_scope(person, "register.read", ab.pk):
            raise PermissionDenied("this abattoir is not in your scope")
        full = abattoir_full(ab)
        on = today_sa()
        # People on site: the People and designations tab's list (designated or awaiting the PEO, placed here now), then anyone else the
        # sign-in system assigns to this abattoir as inspector or vet (not on the designations list yet)
        from designations.models import Designation
        from designations.staffing import role_name
        people, seen = [], set()
        for d in Designation.objects.filter(abattoir=ab, on_site=True).select_related("person").order_by("role", "person__display_name"):
            seen.add(d.person_id)
            people.append({"name": d.person.display_name, "role": role_name(d), "role_code": "veterinarian" if d.role == "VET" else d.role,
                           "designation": "n/a" if d.role == "CL" else ("Designated" if d.status == "designated" else "Awaiting PEO")})
        for a in (Assignment.objects.filter(scope_type="abattoir", scope_value=ab.code, role_id__in=list(ROLE_ON_SITE), person__active=True)
                  .filter(Q(valid_from__isnull=True) | Q(valid_from__lte=on)).filter(Q(valid_to__isnull=True) | Q(valid_to__gte=on))
                  .select_related("person").order_by("role_id", "person__display_name")):
            if a.person_id in seen:
                continue
            seen.add(a.person_id)
            people.append({"name": a.person.display_name, "role": ROLE_ON_SITE[a.role_id], "role_code": a.role_id, "designation": "not on the list"})
        start = on - datetime.timedelta(days=29)
        facts = _day_facts(ab, start, on)
        split = defaultdict(lambda: {"head": 0, "doa": 0, "carc": 0, "offal": 0})
        for d in facts.values():
            for sp, v in d.items():
                for k in v:
                    split[sp][k] += v[k]
        species = [sp for sp in SPECIES_ORDER if sp in split and any(split[sp].values())]
        days = [start + datetime.timedelta(days=i) for i in range(30)]
        trend = {}
        for sp in species:
            trend[sp] = [{"day": d.isoformat(), "head": (facts[d][sp]["head"] if d in facts and facts[d][sp]["head"] else None),
                          "rate": (round(facts[d][sp]["carc"] / facts[d][sp]["head"] * 100, 2) if d in facts and facts[d][sp]["head"] else None)}
                         for d in days]
        units = []
        for d in days:
            if d in facts:
                u = sum(v["head"] * UNIT_FACTOR.get(sp, 0) for sp, v in facts[d].items()) if full["kind"] != "P" else sum(v["head"] for v in facts[d].values())
                if u:
                    units.append(u)
        full.update({
            "people": people, "vet": "contracted" if any(p["role_code"] == "veterinarian" for p in people) else "none",
            "split30": [{"species": sp, "name": SPECIES_NAME.get(sp, sp), **split[sp]} for sp in species],
            "trend": {"from": start.isoformat(), "to": on.isoformat(), "species": [{"code": sp, "name": SPECIES_NAME.get(sp, sp)} for sp in species],
                      "days": [d.isoformat() for d in days], "series": trend},
            "avg30": {"value": round(sum(units) / len(units), 1) if units else None, "days": len(units)},
            "guideline_label": S.GUIDELINE_LABEL, "reg5_note": S.REG5_NOTE,
            "reg5_lines": {ln["no"]: S.reg5_line_note(ln["type"]) for ln in full["lines"]},
        })
        return Response(full, headers=NO_STORE)


# ---------------- the abattoir's own answer to a CAR (role industry) ----------------
ANSWER_KEYS = {"root_cause", "corrective_action", "responsible", "completion_on"}
ANSWER_FLAG_TEXT = {"completion_after_due": "completion date after the due date",
                    "reply_already_recorded": "the inspector had already recorded a reply for this round"}
ANSWER_NOTE = "Not the recorded reply: the inspector records the recipient's reply on the CAR."


def answer_view(x):
    return {"reply_id": str(x.reply_id), "round_no": x.round_no, "root_cause": x.root_cause, "corrective_action": x.corrective_action,
            "responsible": x.responsible, "completion_on": x.completion_on.isoformat() if x.completion_on else None,
            "by": x.entered_by.display_name, "at": x.recorded_at.astimezone(SA).isoformat(timespec="seconds"), "at_text": when_text(x.recorded_at),
            "flags": list(x.flags), "flag_texts": [ANSWER_FLAG_TEXT.get(f, f) for f in x.flags], "note": ANSWER_NOTE}


def _answer(person, nc, d, receipt):
    if set(d) - ANSWER_KEYS:
        raise car.Reject("malformed")
    rc, ca = str(d.get("root_cause") or "").strip(), str(d.get("corrective_action") or "").strip()
    if not rc or not ca:
        raise car.Reject("reasons_required")
    responsible = str(d.get("responsible") or "").strip()
    if len(rc) > 4000 or len(ca) > 4000 or len(responsible) > 200:
        raise car.Reject("malformed")
    completion = car._date(d.get("completion_on") or None)
    iss = NcIssue.objects.filter(nc=nc).select_related("issued_by").first()
    if iss is None:
        raise car.Reject("car_not_issued")
    if iss.recipient_type != "abattoir":
        raise car.Reject("not_to_the_abattoir")          # Louis's recipient types: only a CAR to the abattoir is the abattoir's to answer
    st = car.car_status(nc)
    if st["status"] in ("withdrawn", "closed"):
        raise car.Reject(f"car_{st['status']}")
    rn = car.current_round_no(nc)
    flags = []
    if completion and st["due_on"] and completion > datetime.date.fromisoformat(st["due_on"]):
        flags.append("completion_after_due")
    if st["status"] != "issued":
        flags.append("reply_already_recorded")
    body = {"nc": str(nc.pk), "root_cause": rc, "corrective_action": ca, "responsible": responsible,
            "completion_on": completion.isoformat() if completion else None, "round_no": rn}
    x = IndustryReply.objects.create(nc=nc, record=nc.record, message=receipt(body), entered_by=person, root_cause=rc, corrective_action=ca,
                                     responsible=responsible, completion_on=completion, round_no=rn, flags=flags)
    # the inspectors of the CAR are told in the app (no e-mail; the number only, no wording), so they record the recipient's reply
    for pid in {nc.raised_by_id, iss.issued_by_id}:
        Notification.objects.create(person_id=pid, record=nc.record,
                                    text=f"The abattoir answered CAR {nc.car_number} on the website: record its reply on the CAR.")
    return {"car_number": nc.car_number, "reply_id": str(x.reply_id), "round_no": rn, "flags": flags}


class IndustryAnswerView(APIView):
    """POST: the abattoir's own answer to an issued CAR directed at it (root cause, corrective and preventive action, responsible person,
    completion date). Role 'industry', its own abattoir only (scope first: an outsider learns nothing more). Written the ledger's way
    (ledger.carviews._manager_car_action: the record's lock, a manager-style receipt, a database refusal is a 409 with its reason)."""
    http_method_names = ["post", "options"]
    required_permission = "nc.industry_reply"

    def post(self, request, record_id, nc_id):
        return _manager_car_action(request, record_id, nc_id, "nc.industry_reply", "industry_reply", _answer)


def _table_ready():
    """The answers' table exists. A ledger test that steps the ledger back to an old migration (and with it this app's tables, which
    depend on the ledger) still reads the register: then there are no answers, never an error."""
    from django.db import connection
    with connection.cursor() as cur:
        cur.execute("SELECT to_regclass('register_industryreply') IS NOT NULL")
        return bool(cur.fetchone()[0])


def answers_of(nc):
    """The abattoir's answers to this CAR (in time order); inside the register's bulk read, every CAR's from ONE query."""
    b = car._BULK.get()
    if b is not None and nc.pk in b.ids:
        cache = getattr(b, "industry_answers", None)
        if cache is None:
            cache = defaultdict(list)
            if _table_ready():
                for x in IndustryReply.objects.filter(nc_id__in=list(b.ids)).select_related("entered_by").order_by("recorded_at"):
                    cache[x.nc_id].append(x)
            b.industry_answers = cache
        return cache.get(nc.pk, [])
    if not _table_ready():
        return []
    return list(IndustryReply.objects.filter(nc_id=nc.pk).select_related("entered_by").order_by("recorded_at"))


def register_answers(nc, row, viewer, external):
    """The ledger's register line (and its print) also carries the abattoir's answers (an additive field and one N7 comment)."""
    xs = answers_of(nc)
    row["abattoir_answers"] = [answer_view(x) for x in xs]
    cur = car.current_round_no(nc) if xs else None
    row["abattoir_answered"] = any(x.round_no == cur for x in xs)          # an answer from the abattoir in the CURRENT round
    if xs:
        x = xs[-1]
        row["N7"].append(f"Answer from the abattoir on the website ({x.entered_by.display_name}, {x.recorded_at.astimezone(SA).date().isoformat()}): "
                         f"{x.corrective_action} ({ANSWER_NOTE})")


def ledger_words(rec, out):
    """The ledger view (managers): the abattoir's answer in words, not as its event type."""
    lines = [e for e in out.get("events", []) if e.get("event_type") == "industry_reply"]
    if not lines:
        return
    from ledger.models import LedgerEvent
    refs = dict(LedgerEvent.objects.filter(record_id=rec.pk, event_type="industry_reply").values_list("chain_seq", "ref_id"))
    rows = {x.reply_id: x for x in IndustryReply.objects.filter(pk__in=list(refs.values())).select_related("entered_by", "nc")}
    for e in lines:
        x = rows.get(refs.get(e["chain_seq"]))
        e["what"] = (f"CAR {x.nc.car_number}: answer from the abattoir on the website by {x.entered_by.display_name}, round {x.round_no}: "
                     f"root cause: {x.root_cause}; corrective action: {x.corrective_action}") if x else "abattoir's answer (row missing)"


# ---------------- one CAR for the Non-compliances detail ----------------
def outside_fsa_only(person):
    """The person is industry only (the abattoir's own user): a CAR to FSA staff is internal and never shown to him (2.3.1)."""
    from people.scope import current_assignments
    roles = {a.role_id for a in current_assignments(person)}
    return bool(roles) and roles <= {"industry"}


REVIEW_WORDS = {"accepted": "Accepted: verified and closed", "returned": "Returned (a new round)", "closed_no_reply": "Closed without the recipient's reply"}


def car_history(nc, viewer):
    """Who did what, when, for one CAR (the design's history panel, decision sheet item 13), from the rows the server wrote when it
    happened. The CURRENT wording only (a correction's old wording is never shown here); an FSA staff member's name follows the name rule."""
    from ledger.models import LineHold, NcCheck, NcDetail, NcDueChange, NcReceipt, NcReply, NcReview, NcVetCheck, NcWithdrawal, NcWordingCorrection
    ab = nc.record.abattoir
    staff = car.is_staff_car(nc)
    out = []

    def add(t, who, what):
        out.append({"t": t, "at": when_text(t), "who": who, "what": what})
    det = NcDetail.objects.filter(pk=nc.pk).first()
    add(nc.raised_at, nc.raised_by.display_name, f"Raised on the phone by the inspector: CAR {nc.car_number}."
        + (f" Due date set at the raise: {det.due_on.isoformat()}." if det and det.due_on else ""))
    hold = LineHold.objects.filter(nc=nc).select_related("release__released_by").first()
    if hold is not None:
        add(hold.opened_at, "Platform (automatic)", "Critical: recorded and the regional manager alerted at once.")
        rel = getattr(hold, "release", None)
        if rel is not None:
            add(rel.released_at, rel.released_by.display_name, f"Critical released by the inspector: {rel.reason}")
    for c in NcWordingCorrection.objects.filter(nc=nc).select_related("corrected_by").order_by("correction_no"):
        add(c.recorded_at, c.corrected_by.display_name, f"Wording corrected by the regional manager (correction {c.correction_no})"
            + ("; the issued CAR is re-printed as a revision." if c.after_issue else "."))
    for i in NcIssue.objects.filter(nc=nc).select_related("issued_by", "recipient_person"):
        rname = car.recipient_shown(i.recipient_type, i.recipient, i.recipient_person, viewer, ab)
        add(i.issued_at, i.issued_by.display_name, f"Issued to the {car.RECIPIENT_LABELS[i.recipient_type]} ({rname}), due {i.due_on.isoformat()}; "
            "signed with a finger signature.")
    for x in NcReceipt.objects.filter(nc=nc).select_related("entered_by"):
        by = car.staff_name_field(x.received_by, staff, viewer, ab)
        add(x.recorded_at, car.typed_line_by(x.entered_by.display_name, x.flags, viewer, ab),
            "The recipient took note" + (f" (received by {by})" if by else "") + ("; signed on the paper CAR." if x.signed_on_paper else "; not signed."))
    for r in NcReply.objects.filter(nc=nc).select_related("entered_by"):
        fl = [car.FOLLOW_FLAG_TEXT.get(f, f) for f in r.flags]
        add(r.recorded_at, car.typed_line_by(r.entered_by.display_name, r.flags, viewer, ab),
            f"Reply entered by the inspector for the recipient (round {r.round_no}): root cause: {r.root_cause}; corrective action: "
            f"{r.corrective_action}" + (f"; corrected on {r.corrected_on.isoformat()}" if r.corrected_on else "")
            + ("" if r.counts else " (does not count)") + (f" [{'; '.join(fl)}]" if fl else ""))
    for x in answers_of(nc):
        add(x.recorded_at, f"{x.entered_by.display_name} (industry)",
            f"Answer from the abattoir on the website (round {x.round_no}): root cause: {x.root_cause}; corrective and preventive action: "
            f"{x.corrective_action}" + (f"; responsible: {x.responsible}" if x.responsible else "")
            + (f"; completion date {x.completion_on.isoformat()}" if x.completion_on else "") + f". {ANSWER_NOTE}")
    for c in NcCheck.objects.filter(nc=nc).select_related("entered_by"):
        add(c.recorded_at, car.typed_line_by(c.entered_by.display_name, c.flags, viewer, ab),
            f"Check on site (round {c.round_no}): effective {'Yes' if c.effective else 'No'}"
            + (f", new due date {c.new_due_on.isoformat()}" if c.new_due_on else "") + (f": {c.note}" if c.note else "")
            + ("" if c.counts else " (does not count)"))
    for c in NcVetCheck.objects.filter(nc=nc).select_related("vet"):
        add(c.recorded_at, car.typed_line_by(c.vet.display_name, c.flags, viewer, ab),
            f"Check on site by the vet (round {c.round_no}): effective {'Yes' if c.effective else 'No'}"
            + (f", new due date {c.new_due_on.isoformat()}" if c.new_due_on else "") + (f": {c.note}" if c.note else "")
            + ("" if c.counts else " (does not count)"))
    for x in NcDueChange.objects.filter(nc=nc).select_related("changed_by"):
        add(x.recorded_at, x.changed_by.display_name,
            f"New due date {x.due_on.isoformat()} ({'before the issue' if x.round_no == 0 else f'round {x.round_no}'}): {x.reason}")
    for r in NcReview.objects.filter(nc=nc).select_related("reviewed_by"):
        add(r.recorded_at, r.reviewed_by.display_name, f"Office review: {REVIEW_WORDS[r.outcome]}"
            + (f", new due date {r.new_due_on.isoformat()}" if r.new_due_on else "") + (f": {r.review_text}" if r.review_text else "")
            + (" (accepted without on-site check)" if r.accepted_without_check else "") + " Signed with a finger signature.")
    w = NcWithdrawal.objects.filter(pk=nc.pk).select_related("withdrawn_by").first()
    if w is not None:
        add(w.recorded_at, w.withdrawn_by.display_name,
            f"Withdrawn ({'raised in error' if w.kind == 'raised_in_error' else 'to be replaced'}): {w.reason}. Its text and history stay as evidence.")
    st = car.car_status(nc)
    if "overdue" in st["flags"] and st["due_on"]:              # worked out now (not a stored row): the day after the due date
        due = datetime.date.fromisoformat(st["due_on"])
        t = datetime.datetime.combine(due + datetime.timedelta(days=1), datetime.time(0, 0), tzinfo=SA)
        add(t, "Platform (automatic)", f"Past due date: overdue {st['days_overdue']} day(s), no reply recorded for this round.")
    out.sort(key=lambda h: h["t"])
    for h in out:
        h.pop("t")
    return out


def _shown_reply_view(nc, viewer):
    r = _shown_reply(nc)
    if r is None:
        return None
    ab = nc.record.abattoir
    return {"round_no": r.round_no, "root_cause": r.root_cause, "corrective_action": r.corrective_action,
            "corrected_on": r.corrected_on.isoformat() if r.corrected_on else None,
            "corrected_by": car.staff_name_field(r.corrected_by, car.is_staff_car(nc), viewer, ab),
            "entered_by": car.typed_line_by(r.entered_by.display_name, r.flags, viewer, ab), "signed_on_paper": r.signed_on_paper,
            "mark": car.MARK.format(car.RECIPIENT_LABELS[car.recipient_type_of(nc)[0]])}


class CarDetailView(APIView):
    """GET one CAR (renderNcDetail): the ledger's register line for THIS viewer (current wording, status, flags, bucket), its history, the
    recorded reply, the abattoir's answers, and which of the ledger's actions this viewer may take now (the same rules as the routes)."""
    http_method_names = ["get", "options"]
    required_permission = "record.read"

    def get(self, request, nc_id):
        person = person_of(request)
        try:
            nc = NonConformance.objects.select_related("record__abattoir", "raised_by").get(pk=uuid.UUID(str(nc_id)))
        except (NonConformance.DoesNotExist, ValueError):
            raise Http404
        ab = nc.record.abattoir
        if not in_scope(person, "record.read", ab.pk):
            raise PermissionDenied("this CAR is not in your scope")
        if outside_fsa_only(person) and car.is_staff_car(nc):
            raise Http404                  # a CAR to FSA staff is internal: never handed to the abattoir (2.3.1)
        row = register_row(nc, person)
        perms = permissions_of(person)

        def may(p):
            return p in perms and in_scope(person, p, ab.pk)
        live = row["status"] not in ("withdrawn", "closed")
        issued = bool(row["N1"])
        rtype, _ = car.recipient_type_of(nc)
        outcomes = ([o for o in ("accepted", "returned") if may("nc.review")] + (["closed_no_reply"] if may("nc.close_no_reply") else []))
        can = {"answer": may("nc.industry_reply") and issued and live and rtype == "abattoir",
               "review": bool(outcomes) and issued and live, "outcomes": outcomes,
               "due_change": may("nc.due_change") and issued and live, "withdraw": may("nc.withdraw") and row["status"] != "withdrawn",
               "correct": may("nc.correct_24h") and bool(row.get("correction_open")),
               "check": "check_on_site" in (row.get("needs_reasons") or []) and may("vet.nc_check"),
               "print": True}
        from ledger.carcorrect import CORRECTION_WINDOW_HOURS
        return Response({"row": row, "history": car_history(nc, person), "reply": _shown_reply_view(nc, person),
                         "answers": row.get("abattoir_answers", []), "can": can, "province": ab.province,
                         "abattoir": {"code": ab.code, "name": ab.name, "abattoir_id": str(ab.pk)},
                         "raised_at": nc.raised_at.astimezone(SA).isoformat(timespec="seconds"), "round_no": car.current_round_no(nc),
                         "recipient_type_code": rtype, "correction_window_hours": CORRECTION_WINDOW_HOURS}, headers=NO_STORE)


# ---------------- Reports: the morning card, the staffing-gap and non-compliance reports ----------------
def register_rows(person, province=None, older=False):
    """The ledger's register lines for this person (the same window as GET cars/register: the last 90 days plus every older CAR still
    open; `older` = every CAR), optionally one province."""
    abs_ = abattoirs_in_scope(person, "record.read")
    if province:
        abs_ = abs_.filter(province=province)
    ncs = NonConformance.objects.filter(record__abattoir__in=abs_).select_related("record__abattoir", "raised_by")
    if not older:
        since = today_sa() - datetime.timedelta(days=REGISTER_DAYS)
        ncs = ncs.filter(Q(record__record_date__gte=since) | _still_open())
    ncs = list(ncs.order_by("record__record_date", "raised_at", "car_number"))
    with car.bulk_loaded(ncs):
        rows = [register_row(n, person) for n in ncs]
    if outside_fsa_only(person):
        rows = [r for r in rows if r["recipient_type"] != car.RECIPIENT_LABELS["fsa_staff"]]
    return rows


def design_status(row):
    """The design's status words (Open, Action submitted, Overdue, Closed) for a ledger register line, plus 'Withdrawn'."""
    s = row["status"]
    if s == "closed":
        return "Closed"
    if s == "withdrawn":
        return "Withdrawn"
    if "overdue" in (row.get("flags") or []):
        return "Overdue"
    if s in ("awaiting_check", "awaiting_review"):
        return "Action submitted"
    if s == "issued" and row.get("abattoir_answered"):
        return "Action submitted"
    return "Open"


def morning_card(person, day, province=None):
    from reports.models import DayFact
    abs_ = list(abattoirs_in_scope(person, "record.read").filter(active=True).select_related("register_profile").prefetch_related("lines")
                .order_by("province", "name"))
    if province:
        abs_ = [a for a in abs_ if a.province == province]
    dow = (day.weekday() + 1) % 7
    clients = [a for a in abs_ if profile_of(a).fsa_client]
    expected = [a for a in clients if dow in (profile_of(a).operating_days or [1, 2, 3, 4, 5])]
    have = set(DailyRecord.objects.filter(abattoir__in=abs_, record_date=day).values_list("abattoir_id", flat=True))
    reported = [a for a in expected if a.pk in have] + [a for a in abs_ if a.pk in have and a not in expected]
    missing = [a for a in expected if a.pk not in have]
    head, carc = defaultdict(int), defaultdict(int)
    for f in DayFact.objects.filter(abattoir__in=abs_, day=day).filter(Q(finding="PROD", measure="head") | Q(measure="condemned")):
        (head if f.measure == "head" else carc)[f.species] += f.value
    from ledger.carcorrect import current
    new = []
    outside = outside_fsa_only(person)
    for nc in NonConformance.objects.filter(record__abattoir__in=abs_, record__record_date=day).select_related("record__abattoir"):
        if car.withdrawal_of(nc) or (outside and car.is_staff_car(nc)):
            continue
        new.append(current(nc))
    rank = {"Critical": 0, "Major": 1, "Minor": 2}
    new.sort(key=lambda n: (rank.get(n.level, 3), n.raised_at))
    open_ncs = list(NonConformance.objects.filter(record__abattoir__in=abs_).filter(_still_open()).select_related("record__abattoir"))
    with car.bulk_loaded(open_ncs):
        overdue = sum(1 for n in open_ncs if "overdue" in car.car_status(n)["flags"] and not (outside and car.is_staff_car(n)))
    st = list(staffing_of(clients).values())
    top = new[0] if new else None
    label = province or ("national" if scope_words(person, "record.read")["national"] else
                         ", ".join(sorted({a.province for a in abs_})) if len(abs_) != 1 else abs_[0].name)
    return {
        "date": day.isoformat(), "day_text": nice_day(day), "label": label,
        "reported": len(reported), "expected": len(expected), "missing": [a.name for a in missing],
        "slaughter": [[SPECIES_NAME.get(sp, sp), head[sp]] for sp in SPECIES_ORDER if head.get(sp)],
        "condemned": [[SPECIES_NAME.get(sp, sp), carc[sp]] for sp in SPECIES_ORDER if sp in head or carc.get(sp)],
        "top": {"level": top.level, "abattoir": top.record.abattoir.name, "category": top.category, "area": top.area} if top else None,
        "new": {"total": len(new), **{lv: sum(1 for n in new if n.level == lv) for lv in ("Critical", "Major", "Minor")}},
        "overdue": overdue, "staff": {"red": sum(1 for s in st if s["status"] == "red"), "amber": sum(1 for s in st if s["status"] == "amber")},
    }


def _day_param(q, person=None):
    """The day asked for; by default the last day before today on which an abattoir in the person's view opened a day record (the
    design reads yesterday's slaughter day at 07:00; after a weekend that is Friday), else yesterday."""
    v = q.get("date")
    if not v:
        y = today_sa() - datetime.timedelta(days=1)
        if person is not None:
            last = (DailyRecord.objects.filter(abattoir__in=abattoirs_in_scope(person, "record.read"), record_date__lte=y)
                    .order_by("-record_date").values_list("record_date", flat=True).first())
            if last is not None:
                return last
        return y
    try:
        return datetime.date.fromisoformat(v)
    except ValueError:
        return None


class MorningCardView(APIView):
    """GET the morning report card (the design's morningCard) for one day (default: yesterday, read this morning), the viewer's scope."""
    http_method_names = ["get", "options"]
    required_permission = "record.read"

    def get(self, request):
        person = person_of(request)
        day = _day_param(request.query_params, person)
        if day is None:
            return Response({"detail": "date must be a date (YYYY-MM-DD)"}, status=400, headers=NO_STORE)
        try:
            from reports.refresh import INLINE_LIMIT, refresh
            refresh(limit=INLINE_LIMIT)                     # the daily totals brought up to date for a few changed days (as reports does)
        except Exception:                                   # the card is still made from the totals as they are
            pass
        return Response(morning_card(person, day, request.query_params.get("province") or None), headers=NO_STORE)


def _morning_lines(m):
    out = [f"{m['reported']} of {m['expected']} abattoirs reported" + (f"; not reported: {', '.join(m['missing'])}" if m["missing"] else "") + "."]
    out.append("Slaughtered (head): " + (" · ".join(f"{s} {S.fmt(n)}" for s, n in m["slaughter"]) or "no Production head counts recorded") + ".")
    out.append("Carcasses condemned: " + (" · ".join(f"{s} {S.fmt(n)}" for s, n in m["condemned"]) or "none recorded") + ".")
    if m["top"]:
        out.append(f"{m['top']['level']}: {m['top']['abattoir']}, {m['top']['category'].lower()} at {m['top']['area'].lower()}.")
    n = m["new"]
    out.append(f"New non-compliances: {n['total']} ({n['Critical']} critical, {n['Major']} major, {n['Minor']} minor). "
               f"Overdue corrective actions: {m['overdue']}.")
    out.append(f"Staffing: {m['staff']['red']} short of an inspector, {m['staff']['amber']} short of an examiner or classifier.")
    return out


class ReportExportView(APIView):
    """GET a Reports-tab file: report=staff (staffing-gap), nc (non-compliance) or morning; fmt=pdf, xlsx or docx; optional province.
    Always the caller's own scope."""
    http_method_names = ["get", "options"]
    required_permission = "report.read"

    def get(self, request):
        person = person_of(request)
        q = request.query_params
        kind, fmt = q.get("report"), str(q.get("fmt") or "").lower()
        if kind not in ("staff", "nc", "morning") or fmt not in exports.CONTENT_TYPES:
            return Response({"detail": "report must be staff, nc or morning and fmt pdf, xlsx or docx"}, status=400, headers=NO_STORE)
        province = q.get("province") or None
        made = f"Made {when_text(timezone.now())} by {person.display_name}."
        where = province or "every abattoir in your view"
        if kind == "staff":
            perms = permissions_of(person)
            if "register.read" not in perms:
                raise PermissionDenied("not permitted")
            rows = []
            scope = [a for a in scope_abattoirs(person) if not province or a.province == province]
            sts = staffing_of(scope)
            for a in scope:
                f = abattoir_full(a, sts[a.pk])
                s = f["staffing"]
                if not f["client"] or s["status"] == "green":
                    continue
                req = s.get("total_text") or s["required_text"]
                if s["extra"]:
                    req += f" (incl. Department +{s['extra']['n']})"
                rows.append([f["name"], f["province"], f["tier_name"], f["reg_text"], req, s["actual_text"], s["text"]])
            model = {"title": "Staffing-gap report", "name": f"IMI-staffing-gap-{province or 'all'}-{today_sa().isoformat()}",
                     "lines": [f"Where: {where}.", "Abattoirs where FSA's people are fewer than the guideline baseline plus any Department-required "
                               "extra. Based on REGISTERED units.", made],
                     "columns": ["Abattoir", "Province", "Tier", "Registered", "Required total", "Actual", "Gap"], "rows": rows,
                     "empty": "No gaps in this view.",
                     "notes": ["Guideline applied by the PEO, not a statutory number. A gap is a pointer to check against the PEO's written "
                               "determination first.", f"Source: {S.GUIDELINE_LABEL}. Staffing as on the People and designations tab (designated people on site)."]}
        elif kind == "nc":
            rows = register_rows(person, province, older=q.get("older") == "1")
            by_status, by_cat = defaultdict(int), defaultdict(int)
            for r in rows:
                by_status[design_status(r)] += 1
                by_cat[(r.get("wording") or {}).get("category") or r["N3"]] += 1
            model = {"title": "Non-compliance report", "name": f"IMI-non-compliances-{province or 'all'}-{today_sa().isoformat()}",
                     "lines": [f"Where: {where}.", "All non-compliances in this view, by status and category.",
                               "By status: " + (", ".join(f"{k} {v}" for k, v in by_status.items()) or "none") + f". Total {len(rows)}.",
                               "By category: " + (", ".join(f"{k} {v}" for k, v in sorted(by_cat.items(), key=lambda x: -x[1])) or "none") + ".", made],
                     "columns": ["Ref", "Raised", "Severity", "Category", "Abattoir · location", "Owner", "Due", "Status"],
                     "rows": [[r["N2"], r["date"], r["N5"], (r.get("wording") or {}).get("category", ""), f"{r['abattoir_name']} · {r['N3']}",
                               f"{r['recipient_type']}: {r['recipient']}", r.get("due_on") or "-", design_status(r)]
                              for r in sorted(rows, key=lambda x: ({"Critical": 0, "Major": 1, "Minor": 2}.get(x["N5"], 3), x["date"]))],
                     "empty": "No non-compliances in this view.",
                     "notes": ["Critical = slaughter stopped or an immediate risk; alerts the regional manager and the technical manager at once. "
                               "Major = told the same day. Minor = weekly summary."]}
        else:
            day = _day_param(q, person)
            if day is None:
                return Response({"detail": "date must be a date (YYYY-MM-DD)"}, status=400, headers=NO_STORE)
            m = morning_card(person, day, province)
            model = {"title": f"IMI morning report: {m['day_text']}", "name": f"IMI-morning-report-{m['date']}",
                     "lines": [f"Where: {m['label']}.", made], "columns": ["The morning report"], "rows": [[x] for x in _morning_lines(m)],
                     "notes": ["Built from the platform: day records, Production, non-compliances and the register's staffing."]}
        body, name, ctype = exports.make(model, fmt)
        r = HttpResponse(bytes(body), content_type=ctype)
        r["Content-Disposition"] = f'attachment; filename="{name}"'
        r["Cache-Control"] = "no-store"
        r["X-Content-Type-Options"] = "nosniff"
        return r

