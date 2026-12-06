"""The numbers of the three views, read from the LEDGER as it stands now (nothing is copied or cached).

Where they come from:
- a day record = ledger.DailyRecord (one per abattoir, day and shift, opened on the inspector's phone);
- slaughter and condemnations = its Production rows (ledger/production.py: the latest row per item and slot counts, a removed row does
  not): prod.count (head per line and species), prod.carcass_condemnation (whole carcasses by condition), prod.offal_condemnation
  (offal by organ and condition), prod.scheduled_check / prod.post_mortem_done (the line's checks), prod.complete;
- dead on arrival and dead in pen = the Morning's ante-mortem lots (am.lot: doa, dip; v2 and later name the species);
- signed = the day's close with the inspector's finger signature (ledger.MorningClose).

Louis (3 and 5 Nov 2026): species are NEVER added together, and Schedule 8 (red meat) and Schedule 9 (poultry) are kept apart. Every
number here is per species. The daily totals of the reports app (reports.DayFact) count calves as cattle (the official list's
'Bovine'), so these views read the ledger itself, where cattle and calves are two lines as in the design.
"""
import calendar
import datetime
import json
from collections import defaultdict

from django.apps import apps
from django.db import connection

from ledger import proddef as P
from ledger.models import DailyRecord
from ledger.sync import SA
from people.models import Person

# the design's PROVINCES (all nine always listed) and its species order (SP_ORDER)
PROVINCES = ["Eastern Cape", "Free State", "Gauteng", "KwaZulu-Natal", "Limpopo", "Mpumalanga", "North West", "Northern Cape",
             "Western Cape"]
SP_ORDER = ["Cattle", "Calves", "Sheep", "Goats", "Pigs (porkers)", "Horses", "Broilers", "Spent hens", "Ostriches", "Game, category A",
            "Game, category B"]
S9_SPECIES = {"Broilers", "Spent hens"}                 # Schedule 9: poultry types; everything else is Schedule 8
# the ante-mortem lot's species (form v2 and later, A002 V3) -> the Production species its dead-on-arrival figure is shown on. The
# ante-mortem form has ONE bovine species (cattle and calves together): it is shown on the Cattle line (said under each table).
AM_TO_PROD = {"Bovine": "Cattle", "Sheep": "Sheep", "Goat": "Goats", "Pig": "Pigs (porkers)"}
DEFAULT_DAYS = {1, 2, 3, 4, 5}                          # the design's default slaughter days, Monday to Friday (0 = Sunday)
DAY_ABBR = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
MON_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
PROD_KEYS = ("prod.count", "prod.carcass_condemnation", "prod.offal_condemnation", "prod.scheduled_check", "prod.post_mortem_done",
             "prod.complete")


def today_sa():
    return datetime.datetime.now(SA).date()


def js_dow(d):
    """0 = Sunday .. 6 = Saturday (the design's dow)."""
    return (d.weekday() + 1) % 7


def d_nice(d):
    return f"{DAY_ABBR[js_dow(d)]} {d.day} {MON_ABBR[d.month - 1]} {d.year}"


def d_short(d):
    return f"{d.day} {MON_ABBR[d.month - 1]}"


def hhmm(t):
    return t.astimezone(SA).strftime("%H:%M") if t else None


def iso(t):
    return t.astimezone(SA).isoformat(timespec="seconds") if t else None


def sp_key(sp):
    return (SP_ORDER.index(sp), "") if sp in SP_ORDER else (len(SP_ORDER), sp)


def schedule_of_species(sp):
    return "9" if sp in S9_SPECIES else "8"


def schedule_of(abattoir):
    return "9" if abattoir.species_group == "poultry" else "8"


def all_provinces(extra=()):
    """The nine provinces, then any other province name the register holds (the practice abattoirs' made-up provinces)."""
    return PROVINCES + sorted({p for p in extra if p and p not in PROVINCES})


# ---------------- set-up: FSA client and slaughter days ----------------
def _register_profile():
    """The register app's per-abattoir profile, when it has one (the Abattoirs tab owns the FSA-client flag and the slaughter days).
    Found by its shape, so this app never needs the register's model name: a model of the 'register' app with a one-to-one to
    people.Abattoir. None when the register has no such model (yet)."""
    try:
        cfg = apps.get_app_config("register")
    except LookupError:
        return None
    from people.models import Abattoir
    for m in cfg.get_models():
        for f in m._meta.get_fields():
            if getattr(f, "one_to_one", False) and getattr(f, "related_model", None) is Abattoir and getattr(f, "concrete", False):
                return m, f.name
    return None


def _days_value(v):
    """A slaughter-day list in any of the shapes a register may keep: [1, 2, 3] (0 = Sunday), ["Mon", ...] or "1,2,3"."""
    if v is None or v == "":
        return None
    if isinstance(v, str):
        v = [x.strip() for x in v.replace(";", ",").split(",") if x.strip()]
    out = set()
    for x in v if isinstance(v, (list, tuple, set)) else []:
        if isinstance(x, int) and 0 <= x <= 6:
            out.add(x)
        elif isinstance(x, str) and x.isdigit() and 0 <= int(x) <= 6:
            out.add(int(x))
        elif isinstance(x, str) and x[:3].title() in DAY_ABBR:
            out.add(DAY_ABBR.index(x[:3].title()))
    return out or None


def setup_of(abattoirs):
    """{abattoir_id: {"client": bool, "days": {0..6}}}. From the register's profile when it holds a client flag and slaughter days;
    otherwise every abattoir on this platform is taken as an FSA client that slaughters Monday to Friday (the design's default)."""
    out = {a.pk: {"client": True, "days": set(DEFAULT_DAYS)} for a in abattoirs}
    prof = _register_profile()
    if prof is None or not out:
        return out
    model, fk = prof
    names = {f.name for f in model._meta.get_fields() if getattr(f, "concrete", False)}
    client_f = next((n for n in ("client", "is_client", "fsa_client") if n in names), None)
    days_f = next((n for n in ("operating_days", "days", "slaughter_days", "kill_days") if n in names), None)
    if not client_f and not days_f:
        return out
    try:
        for row in model.objects.filter(**{f"{fk}__in": list(out)}):
            aid = getattr(row, f"{fk}_id")
            if client_f:
                out[aid]["client"] = bool(getattr(row, client_f))
            if days_f:
                d = _days_value(getattr(row, days_f))
                if d is not None:
                    out[aid]["days"] = d
    except Exception:                      # the register is built at the same time: a half-made table never breaks these views
        return {a.pk: {"client": True, "days": set(DEFAULT_DAYS)} for a in abattoirs}
    return out


def recordable(abattoir):
    """True when the phone can record this abattoir's day: its species group has a Production definition (red meat today; poultry
    has none yet, spec 29 Nov 2026)."""
    return P.definition(abattoir.species_group) is not None


def expected_days(setup, abattoirs):
    """The slaughter days on which a day record is EXPECTED: none for an abattoir the phone cannot record yet (poultry), so it is never
    counted as 'did not report' and its staff are never counted as missing (said on the page)."""
    groups = {g: P.definition(g) is not None for g in {a.species_group for a in abattoirs}}
    for a in abattoirs:
        if a.pk in setup and not groups[a.species_group]:
            setup[a.pk]["days"] = set()
            setup[a.pk]["recordable"] = False
        elif a.pk in setup:
            setup[a.pk]["recordable"] = True
    return setup


# ---------------- reading many day records at once ----------------
class Row:
    """One entry, as read (no model instance: a month of every abattoir is thousands of rows)."""
    __slots__ = ("entry_id", "record_id", "part", "item_key", "slot", "value_json", "entered_at", "author_id", "author_name")

    def __init__(self, entry_id, record_id, part, item_key, slot, value_json, entered_at, author_id):
        self.entry_id, self.record_id, self.part, self.item_key, self.slot = entry_id, record_id, part, item_key, slot
        if isinstance(value_json, str):        # Django's database connection hands jsonb over as text
            value_json = json.loads(value_json)
        self.value_json, self.entered_at, self.author_id, self.author_name = value_json, entered_at, author_id, ""


class Day:
    """One day record with the rows that count now."""

    def __init__(self, rec):
        self.rec = rec
        self.rows = {}           # (item_key, slot) -> Entry (Production; latest per row; a removed row is left out)
        self.lots = {}           # slot -> the ante-mortem lot's value (a removed or cleared lot is left out)
        self.close = None        # MorningClose
        self._lines = None


COUNT_KEYS = ("prod.count", "prod.carcass_condemnation", "prod.offal_condemnation")


class Close:
    """The day's close with the finger signature: when and by whom (the signature image itself is not read here)."""
    __slots__ = ("closed_at", "closed_by_name")

    def __init__(self, closed_at, closed_by_name):
        self.closed_at, self.closed_by_name = closed_at, closed_by_name


def read_days(abattoir_ids, date_from, date_to, full=False):
    """[Day] for these abattoirs and dates, oldest first, in a fixed number of queries whatever the number of records: the records, their
    entries in ledger order (one join, array parameters), and the closes. full=True (one abattoir's month, the Daily records tab) also
    reads the line's checks, "Production complete", the entry times and the authors' names, and who opened each record."""
    qs = DailyRecord.objects.select_related("abattoir", "opened_by") if full else DailyRecord.objects.select_related("abattoir")
    recs = list(qs.filter(abattoir_id__in=list(abattoir_ids), record_date__gte=date_from, record_date__lte=date_to)
                .order_by("record_date", "abattoir__code", "shift"))
    days = {r.pk: Day(r) for r in recs}
    if not days:
        return []
    ids = list(days)
    with connection.cursor() as cur:
        cur.execute("SELECT e.entry_id, e.record_id, e.part, e.item_key, e.slot, e.value_json, "
                    + ("e.entered_at, e.author_id " if full else "NULL, NULL ")
                    + "FROM ledger_entry e JOIN ledger_ledgerevent l ON l.record_id = e.record_id AND l.event_type = 'entry' "
                    "AND l.ref_id = e.entry_id WHERE e.record_id = ANY(%s) AND e.status = 'applied' "
                    "AND ((e.part = 'production' AND e.item_key = ANY(%s)) OR (e.part = 'morning' AND e.item_key = 'am.lot')) "
                    "ORDER BY e.record_id, l.chain_seq", [ids, list(PROD_KEYS if full else COUNT_KEYS)])
        ents = [Row(*t) for t in cur.fetchall()]
        cur.execute("SELECT c.record_id, c.closed_at, p.display_name FROM ledger_morningclose c JOIN people_person p "
                    "ON p.person_id = c.closed_by_id WHERE c.record_id = ANY(%s)", [ids])
        for rid, at, name in cur.fetchall():
            days[rid].close = Close(at, name)
    if full:
        names = dict(Person.objects.filter(pk__in={e.author_id for e in ents}).values_list("pk", "display_name"))
        for e in ents:
            e.author_name = names.get(e.author_id, "")
    for e in ents:
        d = days[e.record_id]
        vj = e.value_json or {}
        if e.part == "production":            # as ledger.production.current_rows
            if vj.get("cleared"):
                d.rows.pop((e.item_key, e.slot), None)
            else:
                d.rows[(e.item_key, e.slot)] = e
        else:                                 # as ledger.state.current_values (a lot's value is its JSON)
            if vj.get("cleared") or not isinstance(e.value_json, dict) or vj.get("removed"):
                d.lots.pop(e.slot, None)
            else:
                d.lots[e.slot] = vj
    return [days[r.pk] for r in recs]


def _whole(v):
    s = str(v if v is not None else "").strip()
    return int(s) if s.isdigit() and s.isascii() else 0


def _blank_sp():
    return {"head": None, "carcass": 0, "offal": 0, "carc_rows": defaultdict(int), "offal_rows": defaultdict(int),
            "none_carcass": False, "none_offal": False}


def day_lines(day):
    """{line_no: {species: figures}} of one record, from its Production rows (worked out once per record)."""
    if day._lines is not None:
        return day._lines
    out = defaultdict(lambda: defaultdict(_blank_sp))
    for (key, _), e in day.rows.items():
        v = e.value_json or {}
        if key not in ("prod.count", "prod.carcass_condemnation", "prod.offal_condemnation"):
            continue
        if not isinstance(v.get("line"), int) or not isinstance(v.get("species"), str):
            continue
        s = out[v["line"]][v["species"]]
        if key == "prod.count":
            s["head"] = _whole(v.get("head"))
        elif v.get("none"):
            s["none_carcass" if key == "prod.carcass_condemnation" else "none_offal"] = True
        elif key == "prod.carcass_condemnation" and v.get("condition"):
            s["carcass"] += _whole(v.get("number"))
            s["carc_rows"][v["condition"]] += _whole(v.get("number"))
        elif key == "prod.offal_condemnation" and v.get("condition"):
            s["offal"] += _whole(v.get("number"))
            s["offal_rows"][(v.get("item") or "", v["condition"])] += _whole(v.get("number"))
    day._lines = out
    return out


def day_lairage(day, species_present):
    """{production species: {"doa": n, "dip": n}} from the ante-mortem lots. A v1 lot names no species: it is shown on the day's only
    species when there is one, otherwise it is left out (said under the tables)."""
    out = defaultdict(lambda: {"doa": 0, "dip": 0})
    only = list(species_present)[0] if len(species_present) == 1 else None
    for v in day.lots.values():
        if "species" in v:
            sp = AM_TO_PROD.get(str(v.get("species") or ""))
        else:
            sp = only
        if not sp:
            continue
        out[sp]["doa"] += _whole(v.get("doa"))
        out[sp]["dip"] += _whole(v.get("dip"))
    return out


def tier_check_ids(abattoir):
    d = P.definition(abattoir.species_group)
    return {c["id"] for c in (P.checks_for(d, abattoir.tier) if d else [])}


def line_checks(day, abattoir, line_no, ids=None):
    """(done, total) for one line: the tier's scheduled checks (Medium and High), or for a Low abattoir the post-mortem question."""
    ids = tier_check_ids(abattoir) if ids is None else ids
    if ids:
        done = {(e.value_json or {}).get("check") for (key, _), e in day.rows.items()
                if key == "prod.scheduled_check" and (e.value_json or {}).get("line") == line_no
                and (e.value_json or {}).get("ok") in ("yes", "no")}
        return len(done & ids), len(ids)
    pm = [e for (key, _), e in day.rows.items() if key == "prod.post_mortem_done" and (e.value_json or {}).get("line") == line_no]
    return (1 if pm and (pm[0].value_json or {}).get("answer") in ("yes", "no") else 0), 1


def species_of_day(day):
    """The species of a record with a head count or a condemnation, in the design's order."""
    found = set()
    for sps in day_lines(day).values():
        for sp, s in sps.items():
            if (s["head"] or 0) > 0 or s["carcass"] or s["offal"]:
                found.add(sp)
    return sorted(found, key=sp_key)


def split_rows(days, schedule=None):
    """The design's splitData: one row per species over these records, nothing added across species.
    [{species, schedule, head, doa, carcass, offal, kg}]; kg (poultry portions) is None: no poultry Production definition yet."""
    m = {}
    for day in days:
        lines = day_lines(day)
        present = set()
        for sps in lines.values():
            for sp, s in sps.items():
                if not ((s["head"] or 0) > 0 or s["carcass"] or s["offal"]):
                    continue
                present.add(sp)
                o = m.setdefault(sp, {"species": sp, "schedule": schedule_of_species(sp), "head": 0, "doa": 0, "dip": 0, "carcass": 0,
                                      "offal": 0, "kg": None})
                o["head"] += s["head"] or 0
                o["carcass"] += s["carcass"]
                o["offal"] += s["offal"]
        for sp, lv in day_lairage(day, present).items():
            if sp in m:
                m[sp]["doa"] += lv["doa"]
                m[sp]["dip"] += lv["dip"]
    rows = [m[sp] for sp in sorted(m, key=sp_key)]
    return [r for r in rows if schedule is None or r["schedule"] == schedule]


# ---------------- months ----------------
def month_bounds(ym):
    y, m = int(ym[:4]), int(ym[5:7])
    return datetime.date(y, m, 1), datetime.date(y, m, calendar.monthrange(y, m)[1])


def parse_month(raw):
    raw = (raw or "").strip()
    if len(raw) == 7 and raw[4] == "-" and raw[:4].isdigit() and raw[5:].isdigit() and 1 <= int(raw[5:]) <= 12:
        return raw
    return None


def month_options(first_record_day, today=None):
    """[{value, label}] from the month of the first record (or last month) to this month, at most 12, oldest first, as the design's
    monthOpts: "October 2026 (complete month)", "November 2026 (so far: 1 to 30 Nov)"."""
    today = today or today_sa()
    cur = today.replace(day=1)
    start = (first_record_day or today).replace(day=1)
    prev = (cur - datetime.timedelta(days=1)).replace(day=1)
    start = min(start, prev)
    months = []
    d = cur
    while d >= start and len(months) < 12:
        months.append(d)
        d = (d - datetime.timedelta(days=1)).replace(day=1)
    out = []
    for d in reversed(months):
        ym = f"{d.year}-{d.month:02d}"
        name = f"{calendar.month_name[d.month]} {d.year}"
        if d == cur:
            out.append({"value": ym, "label": f"{name} (so far: 1 to {today.day} {MON_ABBR[d.month - 1]})", "current": True})
        else:
            out.append({"value": ym, "label": f"{name} (complete month)", "current": False})
    return out


def month_name(ym, today=None):
    today = today or today_sa()
    a, _ = month_bounds(ym)
    name = f"{calendar.month_name[a.month]} {a.year}"
    return f"{name} so far" if (a.year, a.month) == (today.year, today.month) else name
