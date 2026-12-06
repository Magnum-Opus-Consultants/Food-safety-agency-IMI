"""The rules of 'My visits' (Louis's office design: visReason, visPlan, visDuty, visScore, visReady), on the real data.

- Suggested stops: an overdue or critical non-conformance (the ledger's CARs), staffing below the guideline (designations' staffing()),
  or no formal visit for 90 days (quarterly, Louis 8 Nov 2026: "or sooner when operations require it"); otherwise an open CAR.
- Who was on duty: the attendance register (visits.Attendance) for the abattoir's last slaughter day; where it holds no line for a
  person, the daily records (a message of the person on that abattoir's record of that day = present). Only people the Department has
  DESIGNATED and who were PRESENT count toward the number required by the guideline (Louis, 8 Nov 2026).
- Visit score: Yes = 1, Partial = 0,5, No = 0, N/A left out; the on-duty answer is filled in from the on-duty card. It is NOT an
  evaluation band (two separate scores, Louis). The visit-risk cut-offs are not set yet: none is invented; a Critical finding says so.
"""
import datetime
from collections import defaultdict

from django.db.models import Max
from django.utils import timezone

from designations.models import Designation, VetHours
from designations.staffing import basis_of, role_name, staffing_rows, vet_required_hours
from people.models import Abattoir

from .models import Attendance, PlanRemoval, Visit

QUESTIONS = [
    {"id": "S1", "sec": "Structure and facilities", "q": "Lairage, floors and drains are in sound condition and clean", "legal": False},
    {"id": "S2", "sec": "Structure and facilities", "q": "Hand-wash and tool-sterilising points work and are stocked", "legal": False},
    {"id": "H1", "sec": "Hygiene and sanitation", "q": "Pre-operational inspection record is signed for the day", "legal": False},
    {"id": "H2", "sec": "Hygiene and sanitation", "q": "Potable water and cold-chain readings are within the limits", "legal": True},
    {"id": "M1", "sec": "Meat inspection", "q": "Inspection points are staffed and used as the inspection procedure sets out", "legal": True},
    {"id": "M2", "sec": "Meat inspection", "q": "Condemned material is controlled, marked and recorded", "legal": True},
    {"id": "D1", "sec": "Documentation and records", "q": "Daily record, condemnation record and attendance record are complete", "legal": False},
    {"id": "D2", "sec": "Documentation and records", "q": "Designation and training records are on file for everyone on duty", "legal": False},
]
QIDS = [q["id"] for q in QUESTIONS]
ANSWERS = ["y", "p", "n", "na"]
PREVIOUS = ["Done and effective: close", "Not done: keep open", "Not resolved: escalate to head office"]
SEVERITIES = ["Critical", "Major", "Minor"]
VISIT_TYPES = ["Quarterly visit", "Follow-up", "Non-conformance verification", "Staffing check", "HAS verification", "Investigation (complaint)"]
SIGN_TEXT = "Signing records that the findings were presented, not agreement with the corrective action dates, which are set by FSA."
SLOTS = ["07:30", "10:30", "14:00"]
QUARTER_DAYS = 90
STAFF_ROLES = ("MI", "ME", "PME")
DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
ATT_TEXT = {"present": "Present", "late": "Present, arrived late", "leave": "On leave", "off": "Not slaughtering"}


def today():
    return timezone.localdate()


def js_dow(d):
    return (d.weekday() + 1) % 7


def d_nice(d):
    return f"{DAYS[js_dow(d)]} {d.day} {MONTHS[d.month - 1]} {d.year}"


def d_short(d):
    return f"{d.day} {MONTHS[d.month - 1]}"


# ------------------------------------------------------------------ the abattoirs a visitor plans for

def visit_abattoirs(person):
    """FSA-client abattoirs (not game) in the caller's visits scope (the design's visAbs), with their register basis."""
    from people.scope import abattoirs_in_scope
    abs_ = list(abattoirs_in_scope(person, "visits.read").filter(active=True).order_by("code"))
    basis = basis_of(abs_)
    return [a for a in abs_ if basis[a.pk]["client"] and basis[a.pk]["kind"] != "G"], basis


def last_visits(abattoir_ids):
    return dict(Visit.objects.filter(abattoir_id__in=abattoir_ids, status="submitted").values("abattoir_id")
                .annotate(m=Max("done_on")).values_list("abattoir_id", "m"))


# ------------------------------------------------------------------ the ledger's CARs (non-conformances)

def cars_of(abattoir_ids, now=None):
    """{abattoir pk: [{id, car, level, what, overdue, open}]} for the CARs of these abattoirs that are still open."""
    from ledger import car as C
    from ledger.models import NonConformance
    from ledger.carviews import _still_open      # the register's own test of a CAR still open (read first, so the status runs on few)
    ncs = list(NonConformance.objects.filter(record__abattoir_id__in=list(abattoir_ids)).filter(_still_open()).select_related("record")
               .order_by("record__record_date", "raised_at"))
    out = defaultdict(list)
    if not ncs:
        return out
    with C.bulk_loaded(ncs):
        for nc in ncs:
            st = C.car_status(nc, now)
            if st["status"] in ("withdrawn", "closed"):
                continue
            try:
                level = C._level(nc)
            except Exception:       # a CAR whose wording cannot be read: the level as raised
                level = nc.level
            out[nc.record.abattoir_id].append({"id": str(nc.pk), "car": nc.car_number, "level": level, "what": nc.description,
                                               "overdue": "overdue" in st["flags"], "status": st["status_text"]})
    return out


# ------------------------------------------------------------------ why a stop, and the plan

def reason(a, b, st, cars, last, on=None):
    on = on or today()
    open_ = cars.get(a.pk, [])
    over = [n for n in open_ if n["overdue"] or n["level"] == "Critical"]
    since = (on - last).days if last else None
    why, pri, vtype = [], 9, "Quarterly visit"
    if over:
        pri, vtype = 1, "Non-conformance verification"
        why.append(f"{len(over)} overdue or critical non-conformance{'s' if len(over) > 1 else ''}")
    if st["status"] == "red":
        pri = min(pri, 2)
        if pri == 2:
            vtype = "Staffing check"
        why.append("staffing short: " + st["text"])
    if since is None or since > QUARTER_DAYS:
        pri = min(pri, 3)
        if pri == 3:
            vtype = "Quarterly visit"
        why.append(f"last formal visit {since} days ago (quarterly: 90 days)" if since is not None else
                   "no formal visit recorded (quarterly: 90 days)")
    if not why and open_:
        pri, vtype = 4, "Follow-up"
        why.append(f"{len(open_)} open non-conformance{'s' if len(open_) > 1 else ''}")
    return {"pri": pri, "type": vtype, "why": "; ".join(why), "since": since, "last": last.isoformat() if last else None}


def plan(person, cars=None):
    abs_, _basis = visit_abattoirs(person)
    rows = {a.pk: (b, s) for a, b, s, _c in staffing_rows(abs_)}
    cars = cars if cars is not None else cars_of([a.pk for a in abs_])
    last = last_visits([a.pk for a in abs_])
    removed = set(PlanRemoval.objects.filter(person=person, restored_at__isnull=True).values_list("abattoir_id", flat=True))
    sug = []
    for a in abs_:
        r = reason(a, rows[a.pk][0], rows[a.pk][1], cars, last.get(a.pk))
        if r["pri"] < 9:
            sug.append((a, r))
    by_prov = defaultdict(list)
    for a, r in sug:
        by_prov[a.province].append((a, r))
    provs = sorted(by_prov, key=lambda pv: (min(r["pri"] for _a, r in by_prov[pv]), pv))
    ordered = []
    for pv in provs:
        ordered += sorted(by_prov[pv], key=lambda x: (x[1]["pri"], x[0].name))
    d, k = today() + datetime.timedelta(days=1), 0
    out = []
    for a, r in ordered:
        row = {"code": a.code, "name": a.name, "province": a.province, "type": r["type"], "why": r["why"], "removed": a.pk in removed}
        if not row["removed"]:
            while js_dow(d) in (0, 6):
                d += datetime.timedelta(days=1)
            row["day"], row["day_text"], row["time"] = d.isoformat(), d_nice(d), SLOTS[k]
            k += 1
            if k == len(SLOTS):
                k, d = 0, d + datetime.timedelta(days=1)
        out.append(row)
    return out, abs_, cars


# ------------------------------------------------------------------ who was on duty

def duty_day(a, b, on=None):
    """The abattoir's last slaughter day up to today: the latest day with attendance lines or a daily record; else the last day the
    register says it slaughters, before today."""
    from ledger.models import DailyRecord
    on = on or today()
    cands = [x for x in (Attendance.objects.filter(abattoir=a, day__lte=on).aggregate(m=Max("day"))["m"],
                         DailyRecord.objects.filter(abattoir=a, record_date__lte=on).aggregate(m=Max("record_date"))["m"]) if x]
    if cands:
        return max(cands)
    d = on - datetime.timedelta(days=1)
    for _ in range(14):
        if js_dow(d) in b["days"]:
            return d
        d -= datetime.timedelta(days=1)
    return on


def duty(a, on=None):
    """The design's visDuty(a): the people placed, their designation and attendance on the last slaughter day, who counts."""
    from ledger.models import MessageReceipt
    (a2, b, st, _c), = staffing_rows([a])
    day = duty_day(a, b, on)
    ex = st["ex"]
    desigs = sorted(Designation.objects.filter(abattoir=a, on_site=True, role__in=STAFF_ROLES).select_related("person"),
                    key=lambda d: ({"MI": 0, "ME": 1, "PME": 2}[d.role], d.person.display_name))
    att = {x.person_id: x for x in Attendance.objects.filter(abattoir=a, day=day)}
    present = set(MessageReceipt.objects.filter(record__abattoir=a, record__record_date=day, outcome__in=["accepted", "held"])
                  .values_list("person_id", flat=True))
    rows = []
    for d in desigs:
        x = att.get(d.person_id)
        if x is not None:
            text, source = ATT_TEXT[x.status], "attendance register"
        elif d.person_id in present:
            text, source = "Present", "daily record"
        elif js_dow(day) not in b["days"]:
            text, source = "Not slaughtering", "register"
        else:
            text, source = "No attendance recorded", ""
        des = d.status == "designated"
        rows.append({"name": d.person.display_name, "role": d.role, "role_name": role_name(d), "designated": des, "attendance": text,
                     "source": source, "counts": des and text.startswith("Present")})
    c_mi = sum(1 for r in rows if r["counts"] and r["role"] == "MI")
    c_ex = sum(1 for r in rows if r["counts"] and r["role"] == ex)
    r_mi, r_ex = st["total"].get("MI", 0), st["total"].get(ex, 0)
    gap = max(0, r_mi - c_mi) + max(0, r_ex - c_ex)
    vet = None
    v = Designation.objects.filter(abattoir=a, role="VET", status="designated", on_site=True).select_related("person").first()
    if v is not None:
        req, _per_day = vet_required_hours(b, st)
        monday = today() - datetime.timedelta(days=today().weekday())
        hrs = sum(float(h.hours) for h in VetHours.objects.filter(person=v.person, abattoir=a, week_of__gte=monday - datetime.timedelta(days=28),
                                                                   week_of__lt=monday))
        vet = {"name": v.person.display_name, "delivered": round(hrs / 4, 1), "required": req}
    return {"code": a.code, "name": a.name, "province": a.province, "day": day.isoformat(), "day_text": d_nice(day), "ex": ex,
            "ex_name": "PME II" if ex == "PME" else "examiners", "rows": rows, "counting": {"MI": c_mi, ex: c_ex},
            "required": {"MI": r_mi, ex: r_ex}, "gap": gap, "vet": vet, "staffing_text": st["text"], "status": st["status"]}


# ------------------------------------------------------------------ the score and what is still to do

def score(v, d):
    items = [("ON", "n" if d["gap"] else "y")] + [(q, (v.answers or {}).get(q)) for q in QIDS]
    answered = [x for x in items if x[1] and x[1] != "na"]
    pts = sum(1 if x[1] == "y" else 0.5 if x[1] == "p" else 0 for x in answered)
    crit = any(s == "Critical" for s in (v.findings or {}).values())
    return {"answered": len(answered), "points": pts, "pct": round(pts / len(answered) * 100, 2) if answered else None, "critical": crit,
            "na": sum(1 for x in items if x[1] == "na")}


def problems(v, open_cars):
    ans, notes, finds, prev = v.answers or {}, v.notes or {}, v.findings or {}, v.previous or {}
    out = []
    if any(not ans.get(q) for q in QIDS):
        out.append("answer every question")
    if any(ans.get(q) in ("p", "na") and not str(notes.get(q) or "").strip() for q in QIDS):
        out.append("write a note for each Partial or N/A")
    if any(ans.get(q) == "n" and not finds.get(q) for q in QIDS):
        out.append("choose a severity for each No")
    if any(not (prev.get(n["id"]) or {}).get("answer") for n in open_cars):
        out.append("answer every previous finding")
    if not (v.signed_official_at and v.signed_manager_at):
        out.append("both signatures")
    return out


def attention_counts(person, cars=None):
    """The design's visAttention() rows that this app holds (the missed daily records and the evaluations are read by the page from
    the morning view and the evaluations summary)."""
    from people.scope import abattoirs_in_scope
    abs_ = list(abattoirs_in_scope(person, "visits.read").filter(active=True))
    ids = [a.pk for a in abs_]
    cars = cars if cars is not None else cars_of(ids)
    over = sum(1 for lst in cars.values() for n in lst if n["overdue"])
    wait = Designation.objects.filter(abattoir_id__in=ids, on_site=True, role__in=STAFF_ROLES).exclude(status="designated").count()
    vets = 0
    rows = {a.pk: (b, s) for a, b, s, _c in staffing_rows(abs_)}
    monday = today() - datetime.timedelta(days=today().weekday())
    hours = defaultdict(float)
    for h in VetHours.objects.filter(abattoir_id__in=ids, week_of__gte=monday - datetime.timedelta(days=28), week_of__lt=monday):
        hours[(h.person_id, h.abattoir_id)] += float(h.hours)
    for v in Designation.objects.filter(abattoir_id__in=ids, role="VET", status="designated", on_site=True):
        req, _pd = vet_required_hours(*rows[v.abattoir_id])
        if req and hours[(v.person_id, v.abattoir_id)] / 4 < req:
            vets += 1
    return {"nc_overdue": over, "awaiting_designation": wait, "vets_short": vets}


__all__ = ["Abattoir"]
