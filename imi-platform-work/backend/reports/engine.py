"""The report: WHAT (a finding and a measure, a species), WHERE (the country, a province, an abattoir), WHEN (a day, week, month,
quarter, year or from-to dates), HOW MUCH (provinces only, or every abattoir; optionally the period split by day, week or month).

Read ONLY from the daily totals (reports.models), never from the raw ledger, with a time limit on the database statement. Rules:
- An abattoir that sent nothing of the kind in the period shows "no report" (None), never 0. 0 means it reported and there were none.
- Abattoirs add up to their province, provinces to the total; the days of a week add up to the week (all sums of the same day facts).
- Every report says "X of Y abattoirs reported", when the data was last updated, and when it was made.
- Scope: the person's own abattoirs for 'report.read' (a regional manager his province, head office and the IMI manager the country, a
  vet his abattoirs). A province or abattoir outside it is refused (403).
"""
import calendar
import datetime
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from django.db import connection, transaction
from django.db.models import Q, Sum
from django.utils import timezone

from people.models import Abattoir
from people.scope import abattoirs_in_scope, roles_with

from .findings import (AM_MEASURES, BUILT_SOURCES, CONDEMN_MEASURES, MEASURE_SYNONYMS, MEASURES, MORNING_MEASURES, NC_MEASURES, NO_SPECIES,
                       PROD_MEASURES, SCHEDULES, SOURCE_GROUPS, SPECIES_BY_CODE, norm, registry, species_code)
from .models import DayFact, DayReported

PERMISSION = "report.read"
FSA = "Food Safety Agency"
SYSTEM = "Independent Meat Inspection (IMI)"
PERIODS = ["day", "week", "month", "quarter", "year", "range"]
AREAS = ["country", "province", "abattoir"]
BREAKDOWNS = ["none", "day", "week", "month"]
DETAILS = ["abattoirs", "provinces"]
MAX_RANGE_DAYS = 3 * 366 + 1
SYNC_LIMIT = 31 * 250            # abattoir-days: a larger report is made in the background (reports.jobs), never inside a web request
STATEMENT_TIMEOUT_MS = 20000
NO_REPORT = "no report"
NOT_GIVEN = "not given"
SPECIES_WORDS = {"Bovine": "cattle", "Sheep": "sheep", "Pig": "pigs", "Goat": "goats", "Horse": "horses", "Other": "other species"}
# the '%' column: per 100 animals inspected at ante-mortem, or (condemnations, Production) per 100 animals slaughtered
RATE_WORDS = {"inspected": ("% of inspected", "per 100 animals inspected at ante-mortem", "antemortem", "inspected"),
              "head": ("% of slaughtered", "per 100 animals slaughtered (Production head counts)", "postmortem", "slaughtered")}
# Production condemnations (29 Nov 2026): TWO '%' columns, whole carcasses and offal, each per 100 animals slaughtered, so a condition
# found only in offal (liver fluke) does not read as 0.00 %.
CONDEMN_RATE_WORDS = {"condemned": ("Carcasses, % of slaughtered", "whole carcasses condemned per 100 animals slaughtered (Production head counts)"),
                      "offal_condemned": ("Offal, % of slaughtered", "offal condemned per 100 animals slaughtered (Production head counts)")}


def rate_words(srate):
    """(label, help, source, base word) of a '%' column (srate = (measure, base))."""
    rl, rh, rs, rw = RATE_WORDS.get(srate[1], RATE_WORDS["inspected"])
    if srate[1] == "head" and srate[0] in CONDEMN_RATE_WORDS:
        rl, rh = CONDEMN_RATE_WORDS[srate[0]]
    return rl, rh, rs, rw


def rate_note(srate):
    rl, rh, _, _ = rate_words(srate)
    if srate[1] == "head" and srate[0] in CONDEMN_RATE_WORDS:
        return f"'{rl}' = {rh} (same species, same abattoirs, same days)."
    return f"'{rl}' = {MEASURES[srate[0]]['label'].lower()} {rh} (same species, same abattoirs, same days)."


class ReportError(Exception):
    def __init__(self, text, status=400):
        super().__init__(text)
        self.text, self.status = text, status


def today_sa():
    return timezone.localdate()


def fmt_day(d):
    return f"{d.day} {calendar.month_name[d.month]} {d.year}"


def fmt_short(d):
    return f"{d.day} {calendar.month_abbr[d.month]} {d.year}"


def period_bounds(period, anchor=None, date_from=None, date_to=None):
    """(first day, last day, label) of the period that holds the anchor date (weeks run Monday to Sunday, ISO numbering)."""
    if period not in PERIODS:
        raise ReportError(f"period must be one of: {', '.join(PERIODS)}")
    if period == "range":
        if date_from is None or date_to is None:
            raise ReportError("from and to dates are needed for a from-to report")
        if date_to < date_from:
            raise ReportError("the 'to' date is before the 'from' date")
        if (date_to - date_from).days + 1 > MAX_RANGE_DAYS:
            raise ReportError("a from-to report covers at most 3 years")
        return date_from, date_to, f"{fmt_short(date_from)} to {fmt_short(date_to)}"
    d = anchor or today_sa()
    if period == "day":
        return d, d, f"{calendar.day_name[d.weekday()]} {fmt_day(d)}"
    if period == "week":
        a = d - datetime.timedelta(days=d.weekday())
        b = a + datetime.timedelta(days=6)
        y, w, _ = a.isocalendar()
        return a, b, f"Week {w} of {y} ({fmt_short(a)} to {fmt_short(b)})"
    if period == "month":
        a = d.replace(day=1)
        b = d.replace(day=calendar.monthrange(d.year, d.month)[1])
        return a, b, f"{calendar.month_name[d.month]} {d.year}"
    if period == "quarter":
        q = (d.month - 1) // 3
        a = datetime.date(d.year, 3 * q + 1, 1)
        last_m = 3 * q + 3
        b = datetime.date(d.year, last_m, calendar.monthrange(d.year, last_m)[1])
        return a, b, f"Quarter {q + 1} of {d.year} ({calendar.month_abbr[a.month]} to {calendar.month_abbr[b.month]})"
    return datetime.date(d.year, 1, 1), datetime.date(d.year, 12, 31), f"The year {d.year}"


def buckets(a, b, unit):
    """The period split into days, weeks (Monday to Sunday, cut to the period) or calendar months (cut to the period)."""
    out, d = [], a
    while d <= b:
        if unit == "day":
            e = d
            label = f"{calendar.day_abbr[d.weekday()]} {fmt_short(d)}"
        elif unit == "week":
            e = min(b, d + datetime.timedelta(days=6 - d.weekday()))
            y, w, _ = d.isocalendar()
            label = f"Week {w} ({fmt_short(d)} to {fmt_short(e)})" if e != d else f"Week {w} ({fmt_short(d)})"
        else:
            e = min(b, d.replace(day=calendar.monthrange(d.year, d.month)[1]))
            label = f"{calendar.month_name[d.month]} {d.year}" + ("" if d.day == 1 and e.day == calendar.monthrange(e.year, e.month)[1] else
                                                                  f" ({fmt_short(d)} to {fmt_short(e)})")
        out.append((d, e, label))
        d = e + datetime.timedelta(days=1)
    return out


def _date(params, key):
    raw = (params.get(key) or "").strip()
    if not raw:
        return None
    try:
        return datetime.date.fromisoformat(raw)
    except ValueError:
        raise ReportError(f"{key} must be a date YYYY-MM-DD")


def fact_finding(f, measure):
    if measure in AM_MEASURES:
        return "AM"
    if measure in NC_MEASURES:
        return "NC"
    if measure in MORNING_MEASURES:
        return "MORNING"
    if measure in PROD_MEASURES:
        return "PROD"
    return f.code


@dataclass
class Query:
    finding: object
    measure: str
    species: str
    area: str
    province: str
    abattoir: str
    period: str
    date_from: datetime.date
    date_to: datetime.date
    when_label: str
    breakdown: str
    detail: str
    abattoirs: list
    where_label: str
    national: bool
    person: object = None
    anchor: str = ""
    notes: list = field(default_factory=list)

    @property
    def days_counted(self):
        last = min(self.date_to, today_sa())
        return max(0, (last - self.date_from).days + 1)

    @property
    def size(self):
        return len(self.abattoirs) * max(1, (self.date_to - self.date_from).days + 1)

    @property
    def big(self):
        return self.size > SYNC_LIMIT

    def params(self):
        """The query as plain text parameters (stored with a background job; read again with parse_query when the job runs)."""
        out = {"finding": self.finding.code, "measure": self.measure, "species": self.species, "area": self.area, "period": self.period,
               "breakdown": self.breakdown, "detail": self.detail}
        if self.area == "province":
            out["province"] = self.province
        if self.area == "abattoir":
            out["abattoir"] = self.abattoir
        if self.period == "range":
            out["from"], out["to"] = self.date_from.isoformat(), self.date_to.isoformat()
        else:
            out["date"] = self.date_from.isoformat()
        return out


def parse_query(params, person):
    reg = registry()
    raw_f = str(params.get("finding") or "").strip()
    measure = str(params.get("measure") or "").strip()
    if not raw_f:
        raise ReportError("choose what the report is about (finding)")
    sp_raw = str(params.get("species") or "").strip()
    species = NO_SPECIES
    if sp_raw and sp_raw.lower() not in ("all", "*", "any"):
        species = species_code(sp_raw, unknown=None)
        if species is None:
            raise ReportError(f"unknown species: {sp_raw[:40]}")
    ms = MEASURE_SYNONYMS.get(norm(raw_f))
    if ms and (not measure or measure == ms[1]):
        f, measure = reg.by_code[ms[0]], ms[1]
    else:
        f = reg.resolve(raw_f, species or None)
    if f is None:
        raise ReportError(f"not on the list of findings: {raw_f[:60]}", 404)
    measure = measure or f.default_measure
    if measure not in f.measures:
        raise ReportError(f"measure must be one of: {', '.join(f.measures)}")
    notes = []
    if species and f.species and species not in f.species:
        notes.append(f"{f.name} is listed for {', '.join(SPECIES_WORDS.get(s, s) for s in f.species)}; this report is for "
                     f"{SPECIES_WORDS.get(species, species)}.")

    area = str(params.get("area") or "country").strip()
    if area not in AREAS:
        raise ReportError(f"area must be one of: {', '.join(AREAS)}")
    scope = abattoirs_in_scope(person, PERMISSION)
    national = any(a.scope_type == "national" for a in roles_with(person, PERMISSION))
    abs_ = scope
    province = abattoir = ""
    if area == "province":
        province = str(params.get("province") or "").strip()
        if not province:
            raise ReportError("choose the province")
        if not scope.filter(province=province).exists():
            raise ReportError("that province is not in your area", 403)
        abs_ = abs_.filter(province=province)
        where_label = province
    elif area == "abattoir":
        abattoir = str(params.get("abattoir") or "").strip()
        if not abattoir:
            raise ReportError("choose the abattoir")
        one = scope.filter(code=abattoir).first()
        if one is None:
            raise ReportError("that abattoir is not in your area", 403 if Abattoir.objects.filter(code=abattoir).exists() else 404)
        abs_ = abs_.filter(code=abattoir)
        where_label = f"{one.code} {one.name} ({one.province})"
    else:
        if national:
            where_label = "South Africa"
        else:
            provs = sorted(set(scope.values_list("province", flat=True)))
            codes = sorted(scope.values_list("code", flat=True))
            where_label = ("Your area: " + ", ".join(provs)) if len(codes) > 3 else ("Your abattoirs: " + ", ".join(codes) if codes else "Your area")

    period = str(params.get("period") or "month").strip()
    a, b, when_label = period_bounds(period, _date(params, "date"), _date(params, "from"), _date(params, "to"))
    breakdown = str(params.get("breakdown") or "none").strip()
    if breakdown not in BREAKDOWNS:
        raise ReportError(f"breakdown must be one of: {', '.join(BREAKDOWNS)}")
    detail = str(params.get("detail") or "abattoirs").strip()
    if detail not in DETAILS:
        raise ReportError(f"detail must be one of: {', '.join(DETAILS)}")

    main_source = MEASURES[measure]["source"]
    groups = set(SOURCE_GROUPS.get(main_source, ["red_meat", "poultry"]))
    if species and species in SPECIES_BY_CODE:
        groups &= {SPECIES_BY_CODE[species]["group"]}
    reporting = set(DayReported.objects.filter(abattoir__in=abs_, day__gte=a, day__lte=b).values_list("abattoir_id", flat=True).distinct())
    chosen = [x for x in abs_.order_by("province", "code") if x.species_group in groups and (x.active or x.pk in reporting)]
    return Query(finding=f, measure=measure, species=species, area=area, province=province, abattoir=abattoir, period=period,
                 date_from=a, date_to=b, when_label=when_label, breakdown=breakdown, detail=detail, abattoirs=chosen,
                 where_label=where_label, national=national, person=person, notes=notes)


def _rate(num, base):
    if num is None or base in (None, 0):
        return None
    return str((Decimal(num) * 100 / Decimal(base)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _sum(vals):
    known = [v for v in vals if v is not None]
    return sum(known) if known else None


def title_of(q):
    f = q.finding
    sp = f" in {SPECIES_WORDS.get(q.species, q.species)}" if q.species else ""
    if f.kind in ("antemortem", "nc", "morning", "production"):
        what = f"{f.name}: {MEASURES[q.measure]['label']}{sp}"
    else:
        what = f"{f.name}{sp}" + ("" if q.measure == f.default_measure else f": {MEASURES[q.measure]['label']}")
    return f"{what}, {q.where_label}, {q.when_label}"


def _iso(t):
    return timezone.localtime(t).isoformat(timespec="seconds") if t else None


def _species_label(sp):
    if sp is None:
        return "All species (not split: the Morning's disease answer names no species)"
    if sp == NO_SPECIES:
        return "Species not recorded (lots of the first form version)"
    return SPECIES_BY_CODE[sp]["label"] if sp in SPECIES_BY_CODE else sp


def _species_order(sp):
    codes = list(SPECIES_BY_CODE)
    return (codes.index(sp) if sp in codes else len(codes), sp)


def _num(v):
    return f"{v:,}".replace(",", " ")


def run_report(q, freshness=None):
    """The report as data. Every figure is a sum of DayFact rows; 'no report' is the absence of a DayReported row.

    NOTHING IS ADDED ACROSS SPECIES (Louis, 5 Nov 2026): with "All species", every species gets its own section (its own rows and totals);
    numbers that have no species (records noting a disease, non-conformances, the Morning) are one section of their own."""
    f = q.finding
    cols, rate_of = f.columns(q.measure)
    rate2_of = None                                           # a condemnation report: the other '%' (offal next to carcasses, or back)
    if rate_of and rate_of[1] == "head" and rate_of[0] in CONDEMN_MEASURES:
        other = next(m for m in CONDEMN_MEASURES if m != rate_of[0])
        rate2_of = (other, "head") if other in cols else None
    need = list(dict.fromkeys(cols + (["notified", "case_reports"] if f.kind == "disease" else [])))
    sources = {m: MEASURES[m]["source"] for m in need}
    main_source = sources[q.measure]
    ids = [x.pk for x in q.abattoirs]
    a, b = q.date_from, q.date_to
    days_counted = q.days_counted
    split = not q.species and any(MEASURES[m]["by_species"] for m in cols)

    cond = Q(pk__in=[])
    for m in need:
        c = Q(finding=fact_finding(f, m), measure=m)
        if MEASURES[m]["by_species"]:
            if q.species and m != "case_reports":
                c &= Q(species=q.species)
        else:
            c &= Q(species=NO_SPECIES)
        cond |= c
    by_ab, by_day = defaultdict(int), defaultdict(int)       # (species, abattoir | day, measure) -> sum
    case_total = defaultdict(int)                             # abattoir -> C015 case lines, all species ("were numbers given at all?")
    present = set()                                           # species that have a number in the period
    rep_days = defaultdict(set)                               # (abattoir, source) -> days reported
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute(f"SET LOCAL statement_timeout = {int(STATEMENT_TIMEOUT_MS)}")
        facts = DayFact.objects.filter(abattoir_id__in=ids, day__gte=a, day__lte=b).filter(cond)
        for ab, day, sp, m, v in (facts.values("abattoir_id", "day", "species", "measure").annotate(v=Sum("value"))
                                  .values_list("abattoir_id", "day", "species", "measure", "v")):
            if m == "case_reports":
                case_total[ab] += v
                if q.species and sp != q.species:
                    continue
            by_ab[(sp, ab, m)] += v
            by_day[(sp, day, m)] += v
            if MEASURES[m]["by_species"] and m in cols:
                present.add(sp)
        for ab, day, src in DayReported.objects.filter(abattoir_id__in=ids, day__gte=a, day__lte=b, source__in=set(sources.values())) \
                .values_list("abattoir_id", "day", "source"):
            rep_days[(ab, src)].add(day)

    def key_species(sec_sp, m):
        return (sec_sp or NO_SPECIES) if MEASURES[m]["by_species"] else NO_SPECIES

    def section(sec_sp, scols, srate, srate2=None):
        """One table: rows by province and abattoir, totals that add up, the period split by day / week / month."""
        def cells(get, reported_src, notified, case_lines):
            vals, not_given = {}, []
            for m in scols:
                if not reported_src(sources[m]):
                    vals[m] = None
                elif (sources[m] == "notifiable" and MEASURES[m].get("animals") and f.kind == "disease" and (notified or 0) > 0
                      and (case_lines or 0) == 0):
                    vals[m] = None                            # the disease was noted but no C015 numbers were given
                    not_given.append(m)
                else:
                    vals[m] = get(m)
            return vals, not_given

        def rate(vals):
            return _rate(vals.get(srate[0]), vals.get(srate[1])) if srate else None

        def rates(vals):
            out = {"rate": rate(vals)}
            if srate2:
                out["rate2"] = _rate(vals.get(srate2[0]), vals.get(srate2[1]))
            return out

        rows_by_prov = defaultdict(list)
        for x in q.abattoirs:
            main_days = rep_days.get((x.pk, main_source), set())
            vals, ng = cells(lambda m: by_ab.get((key_species(sec_sp, m), x.pk, m), 0), lambda s: bool(rep_days.get((x.pk, s))),
                             by_ab.get((NO_SPECIES, x.pk, "notified"), 0), case_total.get(x.pk, 0))
            rows_by_prov[x.province].append({
                "code": x.code, "name": x.name, "province": x.province, "status": "reported" if main_days else "no_report",
                "days_reported": len(main_days), "days_possible": days_counted, "values": vals, "not_given": ng, **rates(vals)})

        def total_of(rows, label):
            vals = {m: _sum([r["values"][m] for r in rows]) for m in scols}
            return {"label": label, "reported": sum(1 for r in rows if r["status"] == "reported"), "of": len(rows),
                    "days_reported": sum(r["days_reported"] for r in rows), "days_possible": days_counted * len(rows), "values": vals,
                    "not_given": sorted({m for r in rows for m in r["not_given"]}), **rates(vals)}

        provinces = []
        for prov in sorted(rows_by_prov):
            rows = rows_by_prov[prov]
            provinces.append({"province": prov, **total_of(rows, f"{prov} total"), "abattoirs": rows if q.detail == "abattoirs" else []})
        all_rows = [r for p in sorted(rows_by_prov) for r in rows_by_prov[p]]
        total = total_of(all_rows, "South Africa total" if (q.national and q.area == "country") else "Total")

        time_table = None
        if q.breakdown != "none":
            reporters_on = defaultdict(set)                   # (source, day) -> abattoirs that reported that kind that day
            for (ab, src), days in rep_days.items():
                for d in days:
                    reporters_on[(src, d)].add(ab)
            trows, today = [], today_sa()
            for s, e, label in buckets(a, b, q.breakdown):
                span = [s + datetime.timedelta(days=i) for i in range((e - s).days + 1)]
                reporters = set().union(*[reporters_on.get((main_source, d), set()) for d in span])
                vals = {}
                for m in scols:
                    sent = any(reporters_on.get((sources[m], d)) for d in span)
                    vals[m] = sum(by_day.get((key_species(sec_sp, m), d, m), 0) for d in span) if sent else None
                trows.append({"label": label, "from": s.isoformat(), "to": e.isoformat(), "future": s > today, "reported": len(reporters),
                              "of": len(q.abattoirs), "values": vals, **rates(vals)})
            tvals = {m: _sum([r["values"][m] for r in trows]) for m in scols}
            time_table = {"unit": q.breakdown, "rows": trows,
                          "total": {"label": "Total of the period", "values": tvals, "reported": total["reported"], "of": total["of"],
                                    **rates(tvals)}}
        columns = [{"key": m, "label": MEASURES[m]["label"], "help": MEASURES[m]["help"], "source": sources[m]} for m in scols]
        for key, sr in (("rate", srate), ("rate2", srate2)):
            if sr:
                rl, rh, rs, _ = rate_words(sr)
                columns.append({"key": key, "label": rl, "help": rh, "source": rs})
        return {"species": sec_sp, "label": _species_label(sec_sp) if (split or q.species) else "", "columns": columns,
                "provinces": provinces, "total": total, "time": time_table}

    if not split:
        sections = [section(q.species, cols, rate_of, rate2_of)]
    else:
        sections = []
        flat = [m for m in cols if not MEASURES[m]["by_species"]]
        per = [m for m in cols if MEASURES[m]["by_species"]]
        if flat:
            sections.append(section(None, flat, None))
        species = sorted(present, key=_species_order) or (list(f.species) if f.species else [NO_SPECIES])
        srate = rate_of if rate_of and rate_of[0] in per and rate_of[1] in per else None
        srate2 = rate2_of if rate2_of and rate2_of[0] in per and rate2_of[1] in per else None
        for sp in species:
            sections.append(section(sp, per, srate, srate2))

    first = sections[0]["total"]
    did_not = [{"code": x.code, "name": x.name, "province": x.province} for x in q.abattoirs if not rep_days.get((x.pk, main_source))]

    notes = list(q.notes)
    if main_source not in BUILT_SOURCES:
        notes.insert(0, f"{f.name} is found at post-mortem. Post-mortem / condemnation recording is not in the system yet, so no abattoir "
                        f"can report it and every abattoir shows '{NO_REPORT}'. The report fills itself once post-mortem recording is added "
                        f"(the totals are kept by the finding's code).")
    reg = registry()
    if f.kind in ("disease", "condemnation") and not f.official:
        notes.append(f"Finding list: {f.note or 'not on the official list'}.")
    if split:
        notes.append("Nothing is added across species: every species has its own table and its own totals.")
    if any(s["species"] is None for s in sections) or (q.species and any(m in ("notified", "confirmed", "suspected") for m in cols)):
        notes.append("Records noting the disease are not split by species (the Morning's disease answer names no species); the C015 case "
                     "numbers are.")
    if any(s["species"] == NO_SPECIES and split for s in sections):
        notes.append("Lots recorded on the first form version have no species: they have their own table.")
    ng = len({r["code"] for s in sections for p in s["provinces"] for r in p["abattoirs"] if r["not_given"]})
    if ng:
        notes.append(f"Case numbers were not given at {ng} abattoir(s) that noted the disease ('{NOT_GIVEN}'); the totals hold only "
                     f"the numbers given.")
    if b > today_sa():
        notes.append(f"The period runs to {fmt_short(b)}: days after today are not counted as missed reports.")
    for sr in (rate_of, rate2_of):
        if sr:
            notes.append(rate_note(sr))
    sent = {"morning": "Morning record", "notifiable": "answer to the notifiable-disease question", "antemortem": "ante-mortem lots",
            "postmortem": "Production record (head counts or condemnations)"}.get(main_source, "data of this kind")
    notes.append(f"'{NO_REPORT}': the abattoir sent no {sent} in the period. 0: it reported, and there were none.")
    fr = freshness or {}
    if fr.get("pending_days"):
        notes.append(f"{fr['pending_days']} changed abattoir-day(s) are still being added to the totals; they appear within a minute or two.")
    if fr.get("lists_changed"):
        notes.append("The finding list has changed: the totals are being rebuilt with the new codes.")

    # the tiles at the top (as Louis's national view): reported, the chosen measure per species, % of inspected, did not report
    sched = SCHEDULES.get(next(iter(SOURCE_GROUPS.get(main_source, ["red_meat"]))), "")
    kpis = [{"key": "reported", "label": "Abattoirs reported", "value": f"{first['reported']} of {first['of']}",
             "sub": f"expected: the {sched} abattoirs in this report", "tone": "ok" if first["of"] and first["reported"] == first["of"] else "warn"}]
    lines = [(s["label"] or MEASURES[q.measure]["label"], s["total"]["values"].get(q.measure)) for s in sections if q.measure in s["total"]["values"]]
    if q.measure in CONDEMN_MEASURES:
        # a condemnation report: carcasses AND offal on the tile, so a condition found only in offal never reads as "0"
        def both(v):
            c, o = v.get("condemned"), v.get("offal_condemned")
            return NO_REPORT if c is None and o is None else f"{_num(c or 0)} carcasses, {_num(o or 0)} offal"
        secs = [s for s in sections if q.measure in s["total"]["values"]]
        if len(secs) == 1:
            kpis.append({"key": "main", "label": "Condemned", "value": both(secs[0]["total"]["values"]), "sub": q.when_label, "tone": "plain"})
        elif secs:
            kpis.append({"key": "main", "label": "Condemned", "value": f"{len(secs)} species",
                         "sub": "; ".join(f"{(s['label'] or '').split(' (')[0]}: {both(s['total']['values'])}" for s in secs) + ". Not added together.",
                         "tone": "plain"})
    elif len(lines) == 1:
        kpis.append({"key": "main", "label": MEASURES[q.measure]["label"], "value": NO_REPORT if lines[0][1] is None else _num(lines[0][1]),
                     "sub": q.when_label, "tone": "plain"})
    elif lines:
        kpis.append({"key": "main", "label": MEASURES[q.measure]["label"], "value": f"{len(lines)} species",
                     "sub": "; ".join(f"{lab.split(' (')[0]}: {NO_REPORT if v is None else _num(v)}" for lab, v in lines) + ". Not added together.",
                     "tone": "plain"})
    for key, sr in (("rate", rate_of), ("rate2", rate2_of)):
        if sr and len(sections) == 1 and sections[0]["total"].get(key) is not None:
            rl, rh, _, rw = rate_words(sr)
            sub = rh if sr[1] == "head" and sr[0] in CONDEMN_RATE_WORDS else f"{MEASURES[sr[0]]['label'].lower()} per 100 {rw}"
            kpis.append({"key": key, "label": rl, "value": sections[0]["total"][key].replace(".", ",") + " %", "sub": sub, "tone": "plain"})
    if f.kind == "nc":
        tv = sections[0]["total"]["values"]
        if all(k in tv for k in ("raised", "minor", "major", "critical")):
            kpis.append({"key": "nc", "label": "New non-conformances", "value": NO_REPORT if tv["raised"] is None else _num(tv["raised"]),
                         "sub": f"{tv['critical'] or 0} critical, {tv['major'] or 0} major, {tv['minor'] or 0} minor",
                         "tone": "bad" if (tv["critical"] or 0) else "plain"})
    kpis.append({"key": "did_not_report", "label": "Did not report", "value": str(len(did_not)),
                 "sub": (", ".join(d["code"] for d in did_not[:6]) + (" ..." if len(did_not) > 6 else "")) if did_not else "every expected abattoir reported",
                 "tone": "bad" if did_not else "ok"})

    sp_label = SPECIES_BY_CODE[q.species]["label"] if q.species in SPECIES_BY_CODE else (
        "All species, each on its own" if split else "All species")
    filters = [["What", f.name + (f" ({f.code})" if f.kind in ("disease", "condemnation") else "")],
               ["Measure", MEASURES[q.measure]["label"]], ["Species", sp_label], ["Where", q.where_label], ["When", q.when_label],
               ["Abattoirs", f"{sched}; Schedule 8 and Schedule 9 are never added together"],
               ["Detail", "Provinces and abattoirs" if q.detail == "abattoirs" else "Provinces only"]]
    if q.breakdown != "none":
        filters.append(["Split by", q.breakdown])
    now = timezone.now()
    return {
        "fsa": FSA, "system": SYSTEM, "title": title_of(q), "filters": filters, "params": q.params(),
        "what": {"finding": f.as_dict(), "measure": q.measure, "measure_label": MEASURES[q.measure]["label"], "species": q.species,
                 "species_label": sp_label, "source": main_source, "has_source": main_source in BUILT_SOURCES},
        "where": {"area": q.area, "province": q.province, "abattoir": q.abattoir, "label": q.where_label},
        "when": {"period": q.period, "from": a.isoformat(), "to": b.isoformat(), "label": q.when_label, "days": (b - a).days + 1,
                 "days_counted": days_counted},
        "detail": q.detail, "main": q.measure, "split_by_species": split, "sections": sections,
        "reported": first["reported"], "expected": first["of"],
        "reported_line": f"{first['reported']} of {first['of']} reported",
        "days_line": f"{first['days_reported']} of {first['days_possible']} abattoir-days reported",
        "did_not_report": did_not, "kpis": kpis,
        "data_updated_at": _iso(fr.get("last_updated")), "newest_data_at": _iso(fr.get("newest_data")), "pending_days": fr.get("pending_days", 0),
        "generated_at": _iso(now), "generated_by": getattr(q.person, "display_name", ""),
        "notes": notes, "finding_list": reg.source,
    }
