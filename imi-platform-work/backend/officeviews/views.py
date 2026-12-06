"""The office design's National morning view, Daily records and Schedule 8 and 9, read from the ledger for the signed-in person.

Routes (under /api/v1/office/, all GET except the staff action):
  views/morning?date=YYYY-MM-DD&province=        one day (default: yesterday, the day the morning report covers)
  views/daily?province=&abattoir=CODE&month=YYYY-MM   one abattoir's day records for a month, per line and species
  views/schedules?mode=s8|s9&province=&abattoir=&month=   the Department's monthly Schedule 8 (red meat) or 9 (poultry)
  views/staff-action  (POST)                      the regional manager's action on a missed daily record

Who sees what: every office role reads with 'record.read', limited to its abattoirs (people.scope): head office, the IMI manager, the
CEO and the NEO the country; a regional manager, an assistant and a PEO their provinces; industry and a vet their abattoirs. A
province outside the caller's view is refused (403). The inspection-staff card (names and missed days, FSA internal) is added only for
'staff.daily.read' (head office, IMI manager, CEO, regional managers), never for the PEO, the NEO or industry; recording an action
needs 'staff.daily.act'. Species are never added together; Schedule 8 and Schedule 9 are never added together (Louis, 5 Nov 2026).
"""
import datetime
from collections import defaultdict

from django.db import connection
from django.db.models import Max
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from core.access import person_permissions
from ledger import proddef as P
from ledger.models import DailyRecord, Decision, Entry, NcWithdrawal, NonConformance
from ledger.sync import SA
from ledger.views import person_of
from people.models import Abattoir, AppRole, Assignment
from people.scope import abattoirs_in_scope, roles_with

from . import data as D
from .models import STAFF_ACTIONS, StaffAction

NO_STORE = {"Cache-Control": "no-store"}
SEVERITY = {"Critical": 0, "Major": 1, "Minor": 2}
STAFF_ESCALATE_AFTER = 2                       # Louis, 7 Nov 2026: two missed working days in a row go to head office
DEADLINE = datetime.time(10, 0)                # the previous day's record is due by 10:00 the next morning (Louis, 7 Nov 2026)


# ---------------- the caller's view ----------------
class Scope:
    """The abattoirs and provinces the caller sees with 'record.read', and the province chosen (refused when outside the view)."""

    def __init__(self, request, province_param=None, permission="record.read"):
        self.person = person_of(request)
        self.perms = person_permissions(request)
        roles = roles_with(self.person, permission)
        self.national = any(a.scope_type == "national" for a in roles)
        self.all = sorted(abattoirs_in_scope(self.person, permission).filter(active=True), key=lambda a: (a.province, a.name))
        register_provinces = set(Abattoir.objects.filter(active=True).values_list("province", flat=True))
        names = D.all_provinces(register_provinces | {a.scope_value for a in roles if a.scope_type == "province"})
        if self.national:
            view = set(names)
        else:
            view = {a.province for a in self.all} | {a.scope_value for a in roles if a.scope_type == "province"}
        self.view = view
        self.provinces = [{"name": p, "in_view": p in view} for p in names]
        self.province = (province_param or "").strip()
        if self.province and self.province not in view:
            raise PermissionDenied("this province is not in your view")
        self.abattoirs = [a for a in self.all if not self.province or a.province == self.province]

    def head(self):
        return {"provinces": self.provinces, "province": self.province, "national": self.national}


def _date_param(raw, default):
    if not raw:
        return default
    try:
        return datetime.date.fromisoformat(raw)
    except ValueError:
        return None


def _ab(a, setup=None):
    out = {"code": a.code, "name": a.name, "province": a.province, "schedule": D.schedule_of(a)}
    if setup is not None:
        out["client"] = setup[a.pk]["client"]
    return out


def _inspectors_at(codes, day):
    """{abattoir code: [display names]} of the inspectors assigned there on that day (the design's 'Inspector' column). The one who
    opened the abattoir's latest day record before it (the one who usually sends it) comes first, while still assigned there."""
    out, ids = defaultdict(list), defaultdict(list)
    for asg in (Assignment.objects.select_related("person").filter(role_id="inspector", scope_type="abattoir", scope_value__in=list(codes),
                                                                   person__active=True).order_by("person__display_name")):
        if _valid_on(asg, day) and asg.person_id not in ids[asg.scope_value]:
            out[asg.scope_value].append(asg.person.display_name)
            ids[asg.scope_value].append(asg.person_id)
    lasts = dict(DailyRecord.objects.filter(abattoir__code__in=list(out), record_date__lte=day).order_by("abattoir_id", "-record_date")
                 .distinct("abattoir_id").values_list("abattoir__code", "opened_by_id"))
    for code in list(out):
        last = lasts.get(code)
        if last in ids[code]:
            i = ids[code].index(last)
            out[code].insert(0, out[code].pop(i))
    return out


def _valid_on(asg, day):
    return (asg.valid_from is None or asg.valid_from <= day) and (asg.valid_to is None or asg.valid_to >= day)


def _species_out(rows):
    return [{"species": r["species"], "schedule": r["schedule"], "head": r["head"], "doa": r["doa"], "carcass": r["carcass"],
             "offal": r["offal"], "kg": r["kg"]} for r in rows]


# ---------------- National morning view ----------------
class MorningView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "record.read"

    def get(self, request):
        today = D.today_sa()
        day = _date_param(request.query_params.get("date"), today - datetime.timedelta(days=1))
        if day is None:
            return Response({"detail": "date must be YYYY-MM-DD"}, status=400)
        sc = Scope(request, request.query_params.get("province"))
        now = datetime.datetime.now(SA)
        regs = sc.all if not sc.national else list(Abattoir.objects.filter(active=True))
        setup = D.expected_days(D.setup_of(regs), regs)
        clients = [a for a in sc.abattoirs if setup[a.pk]["client"]]
        days = D.read_days([a.pk for a in clients], day, day)
        by_ab = defaultdict(list)
        for d in days:
            by_ab[d.rec.abattoir_id].append(d)
        dow = D.js_dow(day)
        expected = [a for a in clients if dow in setup[a.pk]["days"] or by_ab.get(a.pk)]
        reported = [a for a in expected if by_ab.get(a.pk)]
        missing = [a for a in expected if not by_ab.get(a.pk)]
        insp = _inspectors_at([a.code for a in missing], day)
        ncs, overdue = _ncs(sc.abattoirs, day)
        out = {**sc.head(), "date": day.isoformat(), "date_text": D.d_nice(day), "read_date_text": D.d_nice(day + datetime.timedelta(days=1)),
               "today": today.isoformat(), "now": D.hhmm(now), "slaughter_weekday": D.DAY_ABBR[dow],
               "abattoirs_in_view": len(sc.abattoirs), "clients_in_view": len(clients),
               "expected": [_ab(a) for a in expected], "reported": [a.code for a in reported],
               "missing": [{**_ab(a), "inspector": (insp.get(a.code) or [None])[0]} for a in missing],
               "unsigned": sum(1 for d in days if d.close is None), "records": len(days),
               "not_recordable": [_ab(a) for a in clients if not setup[a.pk].get("recordable", True)],
               "species": _species_out(D.split_rows(days)), "ncs": ncs, "overdue": overdue}
        if not days:          # nothing that day (a Sunday): the page offers the last day before it that has records
            last = (DailyRecord.objects.filter(abattoir_id__in=[a.pk for a in clients], record_date__lt=day)
                    .aggregate(m=Max("record_date"))["m"])
            out["last_record_day"] = {"date": last.isoformat(), "text": D.d_nice(last)} if last else None
        out["by_province"] = []
        for p in sc.provinces:
            if not p["in_view"]:
                out["by_province"].append({"province": p["name"], "in_view": False})
                continue
            ex = [a for a in expected if a.province == p["name"]]
            rp_days = [d for a in ex for d in by_ab.get(a.pk, [])]
            out["by_province"].append({"province": p["name"], "in_view": True, "expected": len(ex),
                                       "reported": sum(1 for a in ex if by_ab.get(a.pk)),
                                       "species": [{"species": r["species"], "head": r["head"], "carcass": r["carcass"]} for r in D.split_rows(rp_days)],
                                       "ncs": sum(1 for n in ncs if n["province"] == p["name"])})
        if sc.national and not sc.province:
            out["national_overview"] = _national(sc, setup, expected, by_ab)
        if "staff.daily.read" in sc.perms:
            staff_abs = {a.pk for a in abattoirs_in_scope(sc.person, "staff.daily.read")}
            out["staff"] = staff_card([a for a in clients if a.pk in staff_abs], setup, day, now, sc, "staff.daily.act" in sc.perms)
        return Response(out, headers=NO_STORE)


def _ncs(abattoirs, day):
    """The day's new non-compliances (current wording: a corrected level counts; a withdrawn CAR is left out), most serious first, and
    the corrective actions past their due date (ledger.car.car_status, the same rule the phone and the manager page use)."""
    from alerts.day3 import open_cars
    from ledger.car import bulk_loaded, car_status
    from ledger.carcorrect import wording
    ids = [a.pk for a in abattoirs]
    out = []
    qs = (NonConformance.objects.select_related("record__abattoir").filter(record__record_date=day, record__abattoir_id__in=ids)
          .exclude(pk__in=NcWithdrawal.objects.values("nc_id")))
    for nc in qs:
        w = wording(nc)
        ab = nc.record.abattoir
        out.append({"nc_id": str(nc.pk), "record_id": str(nc.record_id), "car_number": nc.car_number, "level": w["level"],
                    "abattoir_code": ab.code, "abattoir_name": ab.name, "province": ab.province, "category": w["category"],
                    "area": w["area"], "description": w["description"]})
    out.sort(key=lambda n: (SEVERITY.get(n["level"], 9), n["abattoir_name"], n["car_number"]))
    overdue = []
    # only an ISSUED CAR has a due date (a CAR still 'raised' cannot be overdue); their rows are read in a fixed number of queries
    issued = list(open_cars().select_related("record__abattoir").filter(record__abattoir_id__in=ids, issue__isnull=False))
    with bulk_loaded(issued):
        for nc in issued:
            st = car_status(nc)
            if "overdue" in st["flags"]:
                overdue.append({"nc_id": str(nc.pk), "car_number": nc.car_number, "abattoir_name": nc.record.abattoir.name,
                                "days_overdue": st["days_overdue"]})
    return out, overdue


def _national(sc, setup, expected, by_ab):
    """The design's national overview (NEO): every province, Schedule 8 and Schedule 9 in separate columns, every species on its own line,
    nothing added across species or across the two schedules, no grand total."""
    regs = list(Abattoir.objects.filter(active=True))
    rows = []
    for p in sc.provinces:
        here_all = [a for a in regs if a.province == p["name"]]
        row = {"province": p["name"], "abattoirs": len(here_all)}
        for sched in ("8", "9"):
            here = [a for a in here_all if D.schedule_of(a) == sched]
            ex = [a for a in expected if a.province == p["name"] and D.schedule_of(a) == sched]
            rp_days = [d for a in ex for d in by_ab.get(a.pk, [])]
            row["s" + sched] = {"abattoirs": len(here), "expected": len(ex), "reported": sum(1 for a in ex if by_ab.get(a.pk)),
                                "species": [{"species": r["species"], "head": r["head"], "carcass": r["carcass"]}
                                            for r in D.split_rows(rp_days, sched)]}
        rows.append(row)
    return rows


# ---------------- the inspection staff card ----------------
def staff_card(clients, setup, day, now, sc, can_act):
    """Who completed the daily record of `day` (Louis, 7 Nov 2026). Inspection staff = the people assigned as inspector at the client
    abattoirs in view. A person COMPLETED the day when a message of theirs on that abattoir's record of that day reached the server
    (accepted or held). Before 10:00 the next morning a missing one is 'not received yet'; after it, a missed day. Nobody is expected on
    a day the abattoir does not slaughter, nor a person listed without a sign-in (he cannot send from a phone: shown as such). Leave is
    not recorded on this platform yet, so nobody shows as on leave."""
    by_code = {a.code: a for a in clients}
    asgs, seen = [], set()
    for x in Assignment.objects.select_related("person").filter(role_id="inspector", scope_type="abattoir", scope_value__in=list(by_code),
                                                                person__active=True).order_by("person__display_name", "id"):
        if (x.person_id, x.scope_value) not in seen and (x.valid_to is None or x.valid_to >= day):   # not one that ended before the day
            seen.add((x.person_id, x.scope_value))
            asgs.append(x)
    role_name = AppRole.objects.filter(pk="inspector").values_list("label", flat=True).first() or "Inspector"
    start = day - datetime.timedelta(days=40)          # 25 working days back (the last completed day) fit in 40 calendar days
    pids, aids = {x.person_id for x in asgs}, [a.pk for a in clients]
    recs = {rid: (aid, d) for rid, aid, d in DailyRecord.objects.filter(abattoir_id__in=aids, record_date__gte=start, record_date__lte=day)
            .values_list("record_id", "abattoir_id", "record_date")}
    rec_days = set(recs.values())
    done = {}
    if recs and pids:
        with connection.cursor() as cur:        # one grouped read of the receipts of these records (by record, not by date)
            cur.execute("SELECT person_id, record_id, MIN(received_at), MAX(entered_at_device) FROM ledger_messagereceipt "
                        "WHERE record_id = ANY(%s) AND person_id = ANY(%s) AND outcome IN ('accepted', 'held') GROUP BY person_id, record_id",
                        [list(recs), list(pids)])
            for pid, rid, first, last in cur.fetchall():
                aid, d = recs[rid]
                f0, l0 = done.get((pid, aid, d), (None, None))           # a second shift of the same day: the earliest and the latest
                done[(pid, aid, d)] = (min(filter(None, (first, f0)), default=None), max(filter(None, (last, l0)), default=None))

    def working_days(a):
        out, d = [], day
        while d >= start:
            if D.js_dow(d) in setup[a.pk]["days"] or (a.pk, d) in rec_days:
                out.append(d)
            d -= datetime.timedelta(days=1)
        return out

    def status(asg, a, d):
        if not asg.person.has_login:          # listed without a sign-in: cannot send the daily record from a phone, so not expected
            return {"st": "nologin"}
        if not _valid_on(asg, d):
            return {"st": "off"}
        if D.js_dow(d) not in setup[a.pk]["days"] and (a.pk, d) not in rec_days:
            return {"st": "off"}
        hit = done.get((asg.person_id, a.pk, d))
        if hit:
            first, last = hit
            late = first is not None and first.astimezone(SA).date() > d
            return {"st": "done", "time": D.hhmm(last), "late": late, "reached": D.hhmm(first) if late else None,
                    "reached_day": D.d_short(first.astimezone(SA).date()) if late else None}
        if now < datetime.datetime.combine(d + datetime.timedelta(days=1), DEADLINE, tzinfo=SA):
            return {"st": "pending"}
        return {"st": "no"}

    rows = []
    for asg in asgs:
        a = by_code[asg.scope_value]
        wd = working_days(a)
        today = status(asg, a, day)
        missed = sum(1 for d in wd[:5] if status(asg, a, d)["st"] == "no")
        last = next((d for d in wd[:25] if status(asg, a, d)["st"] == "done"), None)
        streak = 0
        for d in wd[:10]:
            s2 = status(asg, a, d)["st"]
            if s2 == "no":
                streak += 1
            elif s2 == "pending":
                continue
            else:
                break
        rows.append({"person_id": str(asg.person_id), "name": asg.person.display_name, "role_name": role_name, "abattoir_code": a.code,
                     "abattoir_name": a.name, "province": a.province, "today": today, "missed5": missed,
                     "last_done": D.d_short(last) if last else None, "streak": streak,
                     "will_escalate": today["st"] == "pending" and streak + 1 >= STAFF_ESCALATE_AFTER})
    exp = [x for x in rows if x["today"]["st"] in ("done", "no", "pending")]
    done_rows = [x for x in exp if x["today"]["st"] == "done"]
    open_rows = sorted([x for x in exp if x["today"]["st"] != "done"],
                       key=lambda x: (x["today"]["st"] != "no", -x["streak"], -x["missed5"], x["province"], x["name"]))
    latest = {}
    for act in (StaffAction.objects.select_related("recorded_by").filter(day=day, person_id__in=[x["person_id"] for x in open_rows])
                .order_by("recorded_at")):
        latest[(str(act.person_id), act.abattoir_id)] = {"action": act.action, "by": act.recorded_by.display_name, "at": D.iso(act.recorded_at)}
    for x in open_rows:
        x["action"] = latest.get((x["person_id"], by_code[x["abattoir_code"]].pk))
    deadline = datetime.datetime.combine(day + datetime.timedelta(days=1), DEADLINE, tzinfo=SA)
    by_prov = []
    for p in sc.provinces:
        if not p["in_view"]:
            continue
        e = [x for x in exp if x["province"] == p["name"]]
        if e:
            by_prov.append({"province": p["name"], "expected": len(e), "done": sum(1 for x in e if x["today"]["st"] == "done"),
                            "open": sum(1 for x in e if x["today"]["st"] != "done")})
    return {"before_deadline": now < deadline, "updated": D.hhmm(now), "deadline_text": f"10:00 on {D.d_nice(day + datetime.timedelta(days=1))}",
            "expected": len(exp), "done": len(done_rows), "pending": sum(1 for x in open_rows if x["today"]["st"] == "pending"),
            "missed": sum(1 for x in open_rows if x["today"]["st"] == "no"),
            "escalate": sum(1 for x in open_rows if x["today"]["st"] == "no" and x["streak"] >= STAFF_ESCALATE_AFTER),
            "will_escalate": sum(1 for x in open_rows if x["will_escalate"]), "off": len(rows) - len(exp),
            "no_login": sum(1 for x in rows if x["today"]["st"] == "nologin"),
            "open": open_rows, "arrived": sorted([x for x in done_rows if x["today"].get("late")], key=lambda x: x["today"]["reached"] or ""),
            "by_province": by_prov,
            "all": sorted(rows, key=lambda x: (x["province"], x["abattoir_name"], x["name"])),
            "actions": STAFF_ACTIONS, "can_act": can_act}


class StaffActionView(APIView):
    """The regional manager's action on a missed daily record: a NEW row each time, with who and when (the latest counts)."""
    http_method_names = ["post", "options"]
    required_permission = "staff.daily.act"

    def post(self, request):
        person = person_of(request)
        body = request.data if isinstance(request.data, dict) else {}
        action, code = body.get("action"), str(body.get("abattoir") or "")
        if action not in STAFF_ACTIONS:
            return Response({"detail": "action must be one of the listed actions"}, status=400)
        day = _date_param(str(body.get("date") or ""), None)
        if day is None or day > D.today_sa():
            return Response({"detail": "date must be YYYY-MM-DD and not in the future"}, status=400)
        ab = abattoirs_in_scope(person, "staff.daily.act").filter(code=code).first()
        if ab is None:
            raise PermissionDenied("this abattoir is not in your scope")
        asg = (Assignment.objects.select_related("person").filter(role_id="inspector", scope_type="abattoir", scope_value=ab.code,
                                                                  person_id=str(body.get("person_id") or "")).first()
               if _is_uuid(body.get("person_id")) else None)
        if asg is None:
            return Response({"detail": "this person is not an inspector at this abattoir"}, status=400)
        act = StaffAction.objects.create(person=asg.person, abattoir=ab, day=day, action=action, recorded_by=person)
        return Response({"action": act.action, "by": person.display_name, "at": D.iso(act.recorded_at)}, status=201)


def _is_uuid(v):
    import uuid
    try:
        uuid.UUID(str(v))
        return True
    except (ValueError, TypeError):
        return False


# ---------------- Daily records ----------------
def _record_history(day, first_prod, decisions, schedule):
    """The design's "History of this record: who did what, when", from what the ledger holds for the day (times are the trusted entry
    times; the platform's own lines say so)."""
    rec = day.rec
    when = lambda t: f"{D.d_short(t.astimezone(SA).date())} {D.hhmm(t)}"   # noqa: E731
    out = [(rec.opened_at, when(rec.opened_at), rec.opened_by.display_name, f"Record opened on the phone ({rec.shift})")]
    if first_prod is not None:
        out.append((first_prod.entered_at, when(first_prod.entered_at), first_prod.author.display_name, "Production capture started"))
    c = day.rows.get(("prod.complete", 1))
    if c is not None:
        out.append((c.entered_at, when(c.entered_at), c.author_name, "Production marked complete"))
    for d in decisions:
        out.append((d.decided_at, when(d.decided_at), d.decided_by.display_name,
                    "Morning decision: slaughter MAY commence" if d.verdict == "may" else "Morning decision: slaughter may NOT commence"))
    if day.close is not None:
        t = day.close.closed_at
        out.append((t, when(t), day.close.closed_by_name, "Signed with a finger signature and submitted from the phone"))
        out.append((t, when(t), "Platform (automatic)", f"Received by FSA; counted in the month's Schedule {schedule}"))
    out.sort(key=lambda x: x[0])
    lines = [{"at": x[1], "who": x[2], "what": x[3]} for x in out]
    if day.close is None:
        lines.append({"at": D.d_short(rec.record_date), "who": "Platform (automatic)", "what": "Not signed yet"})
    return lines


class DailyView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "record.read"

    def get(self, request):
        sc = Scope(request, request.query_params.get("province"))
        today = D.today_sa()
        setup = D.expected_days(D.setup_of(sc.all), sc.all)
        abs_ = sorted([a for a in sc.abattoirs if setup[a.pk]["client"]], key=lambda a: a.name)
        month = D.parse_month(request.query_params.get("month")) or f"{today.year}-{today.month:02d}"
        out = {**sc.head(), "abattoirs": [_ab(a) for a in abs_], "month": month,
               # the design's "Start an inspection" card lists every FSA client in the caller's view, whatever province is chosen
               "all_abattoirs": [_ab(a) for a in sorted((a for a in sc.all if setup[a.pk]["client"]), key=lambda a: a.name)]}
        code = (request.query_params.get("abattoir") or "").strip()
        if code and code not in {a.code for a in sc.all}:
            raise PermissionDenied("this abattoir is not in your view")
        if not abs_:
            out.update(abattoir=None, months=D.month_options(None, today), rows=[], summary=[])
            return Response(out, headers=NO_STORE)
        ab = next((a for a in abs_ if a.code == code), abs_[0])
        first = DailyRecord.objects.filter(abattoir=ab).order_by("record_date").values_list("record_date", flat=True).first()
        a0, b0 = D.month_bounds(month)
        days = D.read_days([ab.pk], a0, min(b0, today), full=True)
        ids = [d.rec.pk for d in days]
        check_ids = D.tier_check_ids(ab)
        first_prod = {e.record_id: e for e in Entry.objects.select_related("author").filter(record_id__in=ids, part="production")
                      .order_by("record_id", "entered_at").distinct("record_id")}
        decisions = defaultdict(list)
        for dc in Decision.objects.select_related("decided_by").filter(record_id__in=ids).order_by("decision_seq"):
            decisions[dc.record_id].append(dc)
        names = {ln.line_no: ln.name for ln in ab.lines.all()}
        order = [ln.line_no for ln in sorted(ab.lines.all(), key=lambda ln: ln.line_no)]
        rows = []
        for day in days:
            lines = D.day_lines(day)
            present = set(D.species_of_day(day))
            lair = D.day_lairage(day, present)
            shown = set()
            out_lines = []
            for n in order + sorted(n for n in lines if n not in order):
                sps = lines.get(n) or {}
                species = []
                for sp in sorted((s for s, f in sps.items() if (f["head"] or 0) > 0 or f["carcass"] or f["offal"]), key=D.sp_key):
                    f = sps[sp]
                    first_here = sp not in shown
                    shown.add(sp)
                    species.append({"species": sp, "head": f["head"] or 0, "carcass": f["carcass"], "offal": f["offal"], "kg": None,
                                    "doa": lair[sp]["doa"] if first_here and sp in lair else (0 if first_here else None),
                                    "carcass_rows": [{"condition": c, "number": k} for c, k in sorted(f["carc_rows"].items())],
                                    "offal_rows": [{"item": i, "condition": c, "number": k} for (i, c), k in sorted(f["offal_rows"].items())]})
                if not species:
                    continue
                done, total = D.line_checks(day, ab, n, check_ids)
                out_lines.append({"line_no": n, "line": names.get(n, f"Line {n}"), "species": species, "checks": [done, total]})
            rows.append({"record_id": str(day.rec.pk), "date": day.rec.record_date.isoformat(), "day": D.DAY_ABBR[D.js_dow(day.rec.record_date)],
                         "date_short": D.d_short(day.rec.record_date), "shift": day.rec.shift, "lines": out_lines,
                         "signed": {"by": day.close.closed_by_name, "at": D.hhmm(day.close.closed_at)} if day.close else None,
                         "history": _record_history(day, first_prod.get(day.rec.pk), decisions.get(day.rec.pk, []), D.schedule_of(ab))})
        y = today - datetime.timedelta(days=1)
        missing_day = None
        if a0 <= y <= b0 and D.js_dow(y) in setup[ab.pk]["days"] and not any(d.rec.record_date == y for d in days):
            missing_day = D.d_nice(y)
        out.update(abattoir={**_ab(ab), "tier": ab.tier}, months=D.month_options(first, today), month_current=(a0.year, a0.month) == (today.year, today.month),
                   rows=rows, slaughter_days=len({d.rec.record_date for d in days}), summary=_species_out(D.split_rows(days)),
                   missing_day=missing_day, definition=_definition(ab))
        return Response(out, headers=NO_STORE)


def _definition(ab):
    d = P.definition(ab.species_group)
    return {"code": d["code"], "version_no": d["version_no"]} if d else None


# ---------------- Schedule 8 and 9 ----------------
class SchedulesView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "record.read"

    def get(self, request):
        mode = request.query_params.get("mode") or "s8"
        if mode not in ("s8", "s9"):
            return Response({"detail": "mode must be s8 or s9"}, status=400)
        sched = mode[1]
        sc = Scope(request, request.query_params.get("province"))
        today = D.today_sa()
        setup = D.expected_days(D.setup_of(sc.all), sc.all)
        group = sorted([a for a in sc.abattoirs if setup[a.pk]["client"] and D.schedule_of(a) == sched], key=lambda a: a.name)
        code = (request.query_params.get("abattoir") or "").strip()
        if code and code not in {a.code for a in sc.all}:
            raise PermissionDenied("this abattoir is not in your view")
        ab = next((a for a in group if a.code == code), None)
        which = [ab] if ab else group
        month = D.parse_month(request.query_params.get("month")) or f"{today.year}-{today.month:02d}"
        a0, b0 = D.month_bounds(month)
        days = D.read_days([a.pk for a in which], a0, min(b0, today))
        first = DailyRecord.objects.filter(abattoir_id__in=[a.pk for a in group]).order_by("record_date").values_list("record_date", flat=True).first()
        split = [r for r in D.split_rows(days, sched)]
        defn = P.definition("poultry" if sched == "9" else "red_meat")
        blocks = [_s8_block(days, r["species"], r) if sched == "8" else _s9_block(days, r["species"], r) for r in split]
        n_days = len({(d.rec.abattoir_id, d.rec.record_date) for d in days})
        signed = sum(1 for d in days if d.close is not None)
        current = (a0.year, a0.month) == (today.year, today.month)
        out = {**sc.head(), "mode": mode, "group": [_ab(a) for a in group], "abattoir": ab.code if ab else "", "abattoir_name": ab.name if ab else "",
               "month": month, "month_name": D.month_name(month, today), "month_current": current, "months": D.month_options(first, today),
               "slaughter_days": n_days, "records": len(days), "signed": signed, "split": _species_out(split), "blocks": blocks,
               "definition": {"code": defn["code"], "version_no": defn["version_no"]} if defn else None,
               "conditions": (defn or {}).get("conditions", {}).get("items", []), "offal_items": (defn or {}).get("offal_items", [])}
        if ab:
            now = datetime.datetime.now(SA)
            if current:
                out["history"] = [{"at": f"{D.d_short(today)} {D.hhmm(now)} (now)", "who": "Platform (automatic)",
                                   "what": f"Month so far: updated as each daily record arrives ({n_days} so far)"}]
            else:
                out["history"] = [{"at": f"{D.d_short(b0)} {b0.year} 23:59", "who": "Platform (automatic)",
                                   "what": f"Schedule {sched} for {D.month_name(month, today)} built from {n_days} daily record(s), {signed} of them signed"},
                                  {"at": "-", "who": "Not done yet", "what": "Confirmed and signed for the PEO"}]
        return Response(out, headers=NO_STORE)


def _s8_block(days, sp, split_row):
    """One species of the Schedule 8: totals, lairage and condemnations by condition (whole carcasses and each offal organ apart)."""
    conds = defaultdict(lambda: {"whole": 0, "off": defaultdict(int)})
    for day in days:
        for sps in D.day_lines(day).values():
            f = sps.get(sp)
            if not f:
                continue
            for c, n in f["carc_rows"].items():
                conds[c]["whole"] += n
            for (item, c), n in f["offal_rows"].items():
                conds[c]["off"][item] += n
    return {"species": sp, "head": split_row["head"], "doa": split_row["doa"], "dip": split_row["dip"],
            "conds": [{"condition": c, "whole": v["whole"], "off": dict(v["off"])} for c, v in sorted(conds.items())]}


def _s9_block(days, sp, split_row):
    """One poultry type of the Schedule 9. No poultry Production definition exists yet (spec 29 Nov 2026), so the phone records no
    poultry condemnation: the block shows what the records hold."""
    conds = defaultdict(lambda: {"n": 0, "kg": None})
    for day in days:
        for sps in D.day_lines(day).values():
            f = sps.get(sp)
            if f:
                for c, n in f["carc_rows"].items():
                    conds[c]["n"] += n
    return {"species": sp, "head": split_row["head"], "doa": split_row["doa"], "avg_mass": None,
            "conds": [{"condition": c, "n": v["n"], "kg": v["kg"]} for c, v in sorted(conds.items())]}
