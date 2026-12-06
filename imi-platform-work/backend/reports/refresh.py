"""The daily totals, kept up to date from the ledger, OUTSIDE the inspector's path.

Nothing here runs when a phone sends: the sync path is not touched. The totals are refreshed
  - by `manage.py report_worker` (every minute; it also makes the large reports in the background), and
  - just before a report is shown, for at most INLINE_LIMIT changed abattoir-days (a report reads the totals, never the raw ledger
    for a range; a long backlog is left to the worker and the report says so).

How a change is found: every ledger line has a gap-free chain number per day record, and a day record's lines are written one at a
time (the chain trigger locks the record), so "the record's newest chain number is higher than the one the totals were built from"
is an exact test. The job reads the ledger lines added since its last run (by id, re-reading OVERLAP_IDS lines before that, because
lines of DIFFERENT records may become visible slightly out of id order), plus day records opened since its last run (opening a day
writes no ledger line), compares chain numbers with DayStatus.seqs and rebuilds only the abattoir-days that changed.
"""
import datetime
from collections import defaultdict

from django.db import connection, transaction
from django.db.models import Max
from django.utils import timezone

from ledger.models import DailyRecord, Decision, DiseaseReport, LedgerEvent, MorningClose, NcWithdrawal, NonConformance

from .findings import NO_SPECIES, registry, species_code
from .models import DayFact, DayReported, DayStatus, RefreshState

OVERLAP_IDS = 2000
OPENED_MARGIN = datetime.timedelta(minutes=15)
INLINE_LIMIT = 200
LOCK_KEYS = (1229800786, 7)            # pg_try_advisory_lock(int, int): "IMIR", 7 = the totals job (its own key space)
CASE_NUMBERS = ("batch_size", "cases", "deaths", "destroyed", "slaughtered")
LOT_NUMBERS = (("inspected", "insp"), ("fit", "fit"), ("doa", "doa"), ("dip", "dip"), ("em", "em"), ("lk", "lk"))


def _whole(v):
    s = str(v if v is not None else "").strip()
    return int(s) if s.isdigit() and s.isascii() else 0


# Production species (ledger/data/RM-PRODUCTION-v1.json) -> the report's species code. Calves are cattle (the official list's Bovine).
PRODUCTION_SPECIES = {"Cattle": "Bovine", "Calves": "Bovine", "Sheep": "Sheep", "Goats": "Goat", "Pigs (porkers)": "Pig", "Horses": "Horse"}


def production_species(code):
    return PRODUCTION_SPECIES.get(code) or species_code(code)


def production_facts(rec, facts, reg):
    """Adds the record's Production numbers to `facts`; True when it holds a count or a condemnation row (the abattoir reported Production).
    A condition is kept under its code on the finding list (resolved with the carcass species, so 'Cysticercosis' in pigs is pork measles);
    a condition on no list keeps its own code (UNLISTED:...), never lost."""
    from ledger.production import current_rows
    any_row = False
    for (key, _), e in current_rows(rec).items():
        v = e.value_json or {}
        if key not in ("prod.count", "prod.carcass_condemnation", "prod.offal_condemnation") or not isinstance(v.get("species"), str):
            continue
        any_row = True
        sp = production_species(v["species"])
        if key == "prod.count":
            facts[("PROD", sp, "head")] += _whole(v.get("head"))
        elif not v.get("none") and v.get("condition"):
            f = reg.resolve_or_unlisted(v["condition"], species=sp if sp != NO_SPECIES else None)
            facts[(f.code, sp, "condemned" if key == "prod.carcass_condemnation" else "offal_condemned")] += _whole(v.get("number"))
    return any_row


def compute_day(abattoir_id, day, reg=None):
    """(facts, reported, seqs) for one abattoir and one day, from the ledger's CURRENT values (applied lines; corrections included;
    held changes left out). facts: {(finding, species, measure): number}, zeros left out. reported: the kinds of data sent that day."""
    from ledger.carcorrect import level_of
    from ledger.state import findings_of, morning_evaluation

    reg = reg or registry()
    recs = list(DailyRecord.objects.select_related("abattoir", "form_version").filter(abattoir_id=abattoir_id, record_date=day).order_by("shift"))
    facts, reported, seqs = defaultdict(int), set(), {}
    if not recs:
        return {}, reported, seqs
    tops = dict(LedgerEvent.objects.filter(record_id__in=[r.pk for r in recs]).values("record_id").annotate(m=Max("chain_seq"))
                .values_list("record_id", "m"))
    reported.add("morning")
    for rec in recs:
        seqs[str(rec.pk)] = tops.get(rec.pk) or 0
        form, values, ev = morning_evaluation(rec)
        facts[("MORNING", NO_SPECIES, "opened")] += 1
        facts[("MORNING", NO_SPECIES, "preop_fails")] += len(ev.get("fails") or [])
        facts[("MORNING", NO_SPECIES, "am_findings")] += len(findings_of(form, ev))
        if Decision.objects.filter(record=rec, verdict="not").exists():
            facts[("MORNING", NO_SPECIES, "not_commence")] += 1
        if MorningClose.objects.filter(record=rec).exists():
            facts[("MORNING", NO_SPECIES, "closed")] += 1
        # ante-mortem lots (the form's 'lot' items; a removed lot does not count; a v1 lot has no species)
        lot_species = []
        for item in (i for i in form["items"] if i["kind"] == "lot"):
            for k, v in values.items():
                base, _, slot = k.rpartition("#")
                if base != item["item_key"] or not slot.isdigit() or not isinstance(v, dict) or v.get("removed"):
                    continue
                reported.add("antemortem")
                sp = species_code(v.get("species")) if "species" in v else NO_SPECIES
                lot_species.append(sp)
                facts[("AM", sp, "lots")] += 1
                for measure, fld in LOT_NUMBERS:
                    facts[("AM", sp, measure)] += _whole(v.get(fld))
        # the notifiable-disease answer and its C015 case numbers
        for item in (i for i in form["items"] if i["kind"] == "notifiable"):
            v = values.get(f"{item['item_key']}#1") or {}
            status = str(v.get("status") or "")
            if not status:
                continue
            reported.add("notifiable")
            if status not in ("suspected", "confirmed"):
                continue
            only = set(lot_species) - {NO_SPECIES}
            f = reg.resolve_or_unlisted(v.get("disease"), species=next(iter(only)) if len(only) == 1 else None)
            facts[(f.code, NO_SPECIES, "notified")] += 1
            facts[(f.code, NO_SPECIES, status)] += 1
            for r in DiseaseReport.objects.filter(record=rec):
                sp = species_code(r.species)
                if sp == NO_SPECIES and len(only) == 1:          # no species typed: the day's only species, when there is one
                    sp = next(iter(only))
                facts[(f.code, sp, "case_reports")] += 1
                for m in CASE_NUMBERS:
                    if getattr(r, m) is not None:
                        facts[(f.code, sp, m)] += getattr(r, m)
        # Production (spec 29 Nov 2026): the head counts per species and the whole-carcass and offal condemnations by condition, from the
        # rows that count now (latest per row; a removed row does not count). "No ... condemned today" reports a 0.
        if production_facts(rec, facts, reg):
            reported.add("postmortem")
        # non-conformances raised that day: the current level (after a correction); a withdrawn CAR is not counted
        withdrawn = set(NcWithdrawal.objects.filter(record=rec).values_list("nc_id", flat=True))
        for nc in NonConformance.objects.filter(record=rec):
            if nc.pk in withdrawn:
                continue
            facts[("NC", NO_SPECIES, "raised")] += 1
            facts[("NC", NO_SPECIES, str(level_of(nc)).lower())] += 1
    return {k: v for k, v in facts.items() if v}, reported, seqs


def write_day(abattoir_id, day, facts, reported, seqs, now=None):
    now = now or timezone.now()
    with transaction.atomic():
        DayFact.objects.filter(abattoir_id=abattoir_id, day=day).delete()
        DayReported.objects.filter(abattoir_id=abattoir_id, day=day).delete()
        DayFact.objects.bulk_create([DayFact(abattoir_id=abattoir_id, day=day, finding=f, species=s, measure=m, value=v)
                                     for (f, s, m), v in sorted(facts.items())])
        DayReported.objects.bulk_create([DayReported(abattoir_id=abattoir_id, day=day, source=s) for s in sorted(reported)])
        if seqs:
            DayStatus.objects.update_or_create(abattoir_id=abattoir_id, day=day, defaults={"seqs": seqs, "refreshed_at": now})
        else:
            DayStatus.objects.filter(abattoir_id=abattoir_id, day=day).delete()


def rebuild_day(abattoir_id, day, reg=None):
    facts, reported, seqs = compute_day(abattoir_id, day, reg)
    write_day(abattoir_id, day, facts, reported, seqs)
    return facts, reported


class _Lock:
    """One refresh at a time (the worker, a rebuild, a report's small catch-up). Not blocking: a busy lock means 'someone is on it'."""

    def __enter__(self):
        with connection.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_lock(%s, %s)", LOCK_KEYS)
            self.got = bool(cur.fetchone()[0])
        return self.got

    def __exit__(self, *exc):
        if self.got:
            with connection.cursor() as cur:
                cur.execute("SELECT pg_advisory_unlock(%s, %s)", LOCK_KEYS)
        return False


def state():
    st, _ = RefreshState.objects.get_or_create(id=1)
    return st


def lists_changed():
    st = state()
    return bool(st.lists_hash) and st.lists_hash != registry().lists_hash


def _changed_days(st):
    """The abattoir-days whose ledger moved past what their totals were built from; and the highest ledger id seen."""
    floor = max(0, st.last_event_id - OVERLAP_IDS)
    cand = {r: s for r, s in LedgerEvent.objects.filter(id__gt=floor).values("record_id").annotate(s=Max("chain_seq")).values_list("record_id", "s")}
    top_id = LedgerEvent.objects.filter(id__gt=floor).aggregate(m=Max("id"))["m"] or st.last_event_id
    opened = DailyRecord.objects.all()
    if st.last_run_started_at is not None:
        opened = opened.filter(opened_at__gte=st.last_run_started_at - OPENED_MARGIN)
    new_ids = [pk for pk in opened.values_list("pk", flat=True) if pk not in cand]
    if new_ids:
        cand.update({pk: 0 for pk in new_ids})
        cand.update(dict(LedgerEvent.objects.filter(record_id__in=new_ids).values("record_id").annotate(s=Max("chain_seq")).values_list("record_id", "s")))
    recs = list(DailyRecord.objects.filter(pk__in=list(cand)).values_list("pk", "abattoir_id", "record_date"))
    pairs = {(a, d) for _, a, d in recs}
    stored = {}
    for a, d, seqs in DayStatus.objects.filter(abattoir_id__in={a for a, _ in pairs}, day__in={d for _, d in pairs}).values_list("abattoir_id", "day", "seqs"):
        stored[(a, d)] = seqs or {}
    dirty = set()
    for pk, a, d in recs:
        have = stored.get((a, d), {}).get(str(pk))
        if have is None or have < (cand.get(pk) or 0):
            dirty.add((a, d))
    return sorted(dirty, key=lambda x: (x[1], str(x[0]))), top_id


def refresh(limit=None, allow_rebuild=False):
    """Rebuild the changed abattoir-days (at most `limit`). Returns what was done; {'busy': True} when another refresh is running."""
    with _Lock() as got:
        if not got:
            return {"busy": True, "days": 0}
        st = state()
        reg = registry()
        if allow_rebuild and st.lists_hash and st.lists_hash != reg.lists_hash:
            return {**_rebuild_locked(reg), "lists_changed": True}
        started = timezone.now()
        dirty, top_id = _changed_days(st)
        todo = dirty if limit is None else dirty[:limit]
        for a, d in todo:
            rebuild_day(a, d, reg)
        complete = len(todo) == len(dirty)
        if complete:
            st.last_event_id = max(st.last_event_id, top_id)
            st.last_run_started_at = started
        st.pending_days = len(dirty) - len(todo)
        st.last_run_at = timezone.now()
        newest = LedgerEvent.objects.filter(id=st.last_event_id).values_list("recorded_at", flat=True).first()
        st.newest_event_at = newest or st.newest_event_at
        if not st.lists_hash:
            st.lists_hash = reg.lists_hash
        st.save()
        return {"busy": False, "days": len(todo), "pending": st.pending_days}


def _rebuild_locked(reg, date_from=None, date_to=None):
    started = timezone.now()
    top_id = LedgerEvent.objects.aggregate(m=Max("id"))["m"] or 0
    recs = DailyRecord.objects.all()
    facts_q, rep_q, st_q = DayFact.objects.all(), DayReported.objects.all(), DayStatus.objects.all()
    if date_from:
        recs, facts_q, rep_q, st_q = recs.filter(record_date__gte=date_from), facts_q.filter(day__gte=date_from), rep_q.filter(day__gte=date_from), st_q.filter(day__gte=date_from)
    if date_to:
        recs, facts_q, rep_q, st_q = recs.filter(record_date__lte=date_to), facts_q.filter(day__lte=date_to), rep_q.filter(day__lte=date_to), st_q.filter(day__lte=date_to)
    with transaction.atomic():
        facts_q.delete()
        rep_q.delete()
        st_q.delete()
    pairs = sorted(set(recs.values_list("abattoir_id", "record_date")), key=lambda x: (x[1], str(x[0])))
    for a, d in pairs:
        rebuild_day(a, d, reg)
    st = state()
    if not date_from and not date_to:
        st.last_event_id = max(st.last_event_id, top_id)
        st.last_run_started_at = started
        st.lists_hash = reg.lists_hash
        st.last_rebuild_at = timezone.now()
        st.pending_days = 0
    st.last_run_at = timezone.now()
    newest = LedgerEvent.objects.filter(id=top_id).values_list("recorded_at", flat=True).first()
    st.newest_event_at = newest or st.newest_event_at
    st.save()
    return {"busy": False, "days": len(pairs), "pending": st.pending_days}


def rebuild(date_from=None, date_to=None):
    """Throw the totals away and make them again from the ledger (all days, or a date range)."""
    with _Lock() as got:
        if not got:
            return {"busy": True, "days": 0}
        return _rebuild_locked(registry(), date_from, date_to)


def freshness():
    """What a report says about its data: when the totals were last brought up to date, what they include, what is still waiting."""
    st = state()
    return {"last_updated": st.last_run_at, "newest_data": st.newest_event_at, "pending_days": st.pending_days,
            "lists_changed": bool(st.lists_hash) and st.lists_hash != registry().lists_hash}
