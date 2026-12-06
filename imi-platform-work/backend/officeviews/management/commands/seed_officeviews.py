"""Made-up daily records for the office design's National morning view, Daily records and Schedule 8 and 9 (development only).

For every red-meat abattoir on this platform (with its slaughter lines) and every slaughter day in the period, it plays what the
inspector's phone sends, through the REAL sync code (ledger.sync.process_call: the same checks, the same ledger, the same database
rules): open the day, the Morning answers and the decision "may commence", the Production head counts per line and species, the whole-
carcass and offal condemnations by condition, the line's checks, "Production complete", and the close with a finger signature. The
clock is set to the day being played (06:30 to 15:40 South African time), so every row carries that day's times as if it had been sent
on the day. A few days are left out (did not report) and a few are left unsigned, so the views show both. Numbers follow the design's
made-up averages (renderMorning, dayRecords) where the abattoir is one of its demo abattoirs, else a size by tier.

Made-up data only: refuses a database that is not marked 'invented', and any real (not invented) abattoir or person. Safe to run twice:
a day that already has a record is left alone. Poultry is not played: no poultry Production definition exists yet (spec 29 Nov 2026).

  python manage.py seed_officeviews                       # from the first day of last month to yesterday
  python manage.py seed_officeviews --from 2026-11-01 --to 2026-11-29 --abattoir PR-ALPHA
"""
import base64
import copy
import datetime
import json
import random
import uuid
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from formdefs.loader import accepted_versions
from ledger import proddef as P
from ledger.ids import record_id as make_record_id
from ledger.state import record_state
from ledger.sync import SA, process_call
from people.dbkind import current_kind
from people.guards import NotInventedError, assert_all_invented
from people.models import Abattoir, Assignment, Device, Person

from officeviews.data import setup_of, js_dow

VECTORS = Path(settings.BASE_DIR).parent / "shared" / "rules-vectors.json"
SIG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"made-up signature (seed_officeviews) " * 4).decode()
# the design's demo abattoirs (ABATTOIRS: name -> average units a day, slaughter lines); others get a size by tier
DESIGN_AVG = {"Kestrel Red Meat (demo)": 248, "Tamboti Pork (demo)": 96, "Mopane Meat (demo)": 11, "Bluegum Beef (demo)": 512,
              "Umdoni Abattoir (demo)": 38, "Marula Meat (demo)": 41, "Sekelbos Abattoir (demo)": 118, "Witgat Meat (demo)": 63,
              "Taaibos Rural Abattoir (demo)": 2, "Kraanvoel Beef (demo)": 204, "Sandveld Lamb (demo)": 31, "Gemsbok Meat (demo)": 9,
              "Umthombo Meat (demo)": 74, "Fynbos Red Meat (demo)": 336, "Spekboom Abattoir (demo)": 12}
TIER_AVG = {"low": 12, "medium": 80, "high": 250}
# the design's LINE_TYPES mixes (share of a line's units)
MIX = {"Cattle": 0.92, "Calves": 0.08, "Sheep": 0.85, "Goats": 0.15, "Pigs (porkers)": 1.0, "Horses": 1.0}
# the design's made-up condition weights (RM_CARC, RM_OFFAL); never a notifiable-trigger condition (no alert is raised by the seed)
CARC = [("Cysticercosis", 5), ("Bruising/Injuries", 6), ("Abscessation", 5), ("Contamination", 4), ("Jaundice/Icterus", 2),
        ("Septicaemia/toxaemia", 2), ("Cachexia (emaciation)", 2), ("Pneumonia", 2), ("Oedema", 1)]
OFFAL = [(("Livers", "Fascioliasis"), 8), (("Lungs", "Pneumonia"), 7), (("Livers", "Abscessation"), 4), (("Hearts", "Pericarditis"), 2),
         (("Kidneys", "Nephritis/Nephrosis"), 2), (("Lungs", "Emphysema"), 1), (("Tripes", "Contamination"), 2), (("Heads", "Abscessation"), 1.5),
         (("Livers", "Telangiectasis"), 2), (("Spleens", "Degeneration"), 1), (("Tongues", "Abscessation"), 1)]
NC_SAMPLES = [("Minor", "Slaughter floor", "Hygiene", "Hand wash basin at the evisceration point without soap at 09:10 (made-up)."),
              ("Major", "Chiller", "Temperature", "Chiller 2 at 9 °C at 11:00; product held until it was back in range (made-up)."),
              ("Minor", "Lairage", "Animal welfare", "Water trough in pen 3 empty on arrival of the second load (made-up)."),
              ("Major", "Carcass wash", "Hygiene", "Visible contamination on two carcasses after the final wash (made-up)."),
              ("Minor", "Dispatch", "Records", "Dispatch register not signed for the 13:00 load (made-up).")]
AM_SPECIES = {"Cattle": "Bovine", "Calves": "Bovine", "Sheep": "Sheep", "Goats": "Goat", "Pigs (porkers)": "Pig", "Horses": "Other"}


def pick(R, weighted):
    t = sum(w for _, w in weighted)
    r = R.random() * t
    for v, w in weighted:
        r -= w
        if r <= 0:
            return v
    return weighted[-1][0]


class Command(BaseCommand):
    help = "Made-up daily records (Morning, Production, close) for the office views, through the real sync code (development only)."

    def add_arguments(self, parser):
        parser.add_argument("--from", dest="date_from", help="first day (YYYY-MM-DD); default: the first day of last month")
        parser.add_argument("--to", dest="date_to", help="last day (YYYY-MM-DD); default: yesterday")
        parser.add_argument("--abattoir", action="append", default=[], help="only this abattoir code (may be given more than once)")

    def handle(self, *args, **opts):
        if current_kind() != "invented":
            raise CommandError("refusing: this database is not marked 'invented'. Made-up data goes only into an invented database.")
        try:
            assert_all_invented()
        except NotInventedError as e:
            raise CommandError(str(e))
        today = datetime.datetime.now(SA).date()
        try:
            d_to = datetime.date.fromisoformat(opts["date_to"]) if opts["date_to"] else today - datetime.timedelta(days=1)
            d_from = (datetime.date.fromisoformat(opts["date_from"]) if opts["date_from"]
                      else (today.replace(day=1) - datetime.timedelta(days=1)).replace(day=1))
        except ValueError:
            raise CommandError("dates must be YYYY-MM-DD")
        if d_to >= today:
            raise CommandError("--to must be before today (today's record is the phone's to open)")
        fvs = accepted_versions("RM-MORNING")
        if not fvs:
            raise CommandError("no published Morning form: load the forms first")
        self.fv = fvs[0]
        vec = json.loads(VECTORS.read_text(encoding="utf-8"))
        self.base = vec["v2"]["base_day"]["values"] if self.fv.version_no >= 2 else vec["base_day"]["values"]
        self.defn = P.definition("red_meat")
        abs_ = Abattoir.objects.filter(active=True, species_group="red_meat", is_invented=True).order_by("code")
        if opts["abattoir"]:
            abs_ = abs_.filter(code__in=opts["abattoir"])
        abs_ = list(abs_)
        setup = setup_of(abs_)
        totals = {"days": 0, "closed": 0, "skipped": 0, "refused": 0}
        for ab in abs_:
            if not setup[ab.pk]["client"]:
                continue
            lines = sorted(ab.lines.all(), key=lambda ln: ln.line_no)
            if not lines:
                self.stdout.write(f"{ab.code}: no slaughter line set up, left out")
                continue
            staff = self.staff(ab)
            self.avg = self.register_avg(ab)
            d = d_from
            while d <= d_to:
                if js_dow(d) in setup[ab.pk]["days"]:
                    r = self.play_day(ab, lines, staff, d, totals, last=(d == d_to))
                    totals[r] = totals.get(r, 0) + 1
                d += datetime.timedelta(days=1)
            self.stdout.write(f"{ab.code}: done")
        self.stdout.write(f"Made-up daily records: {totals['days']} day(s) played ({totals['closed']} closed and signed), "
                          f"{totals.get('exists', 0)} already there, {totals.get('left_out', 0)} left out (did not report), "
                          f"{totals['refused']} message(s) refused.")

    # ---------------- who sends ----------------
    def staff(self, ab):
        """[(person, phone)]: the abattoir's inspection staff (its people with an inspector assignment; the inspectors first), else one
        made-up 'Inspector, <abattoir> (seed, invented)'. Each gets a phone of their own for the seed."""
        people, seen = [], set()
        for asg in (Assignment.objects.select_related("person").filter(role_id="inspector", scope_type="abattoir", scope_value=ab.code,
                                                                       person__active=True, person__has_login=True, valid_to__isnull=True)
                    .order_by("person__display_name")):
            if asg.person_id not in seen:
                seen.add(asg.person_id)
                people.append(asg.person)
        people.sort(key=lambda p: (not p.display_name.lower().startswith("inspector"), p.display_name))
        if not people:
            with transaction.atomic():
                login = f"seed-insp-{ab.code.lower()}"[:150]
                p = Person.objects.filter(login_name__iexact=login).first()
                if p is None:
                    short = ab.name.replace(" (demo)", "").replace(" (practice, invented)", "")
                    p = Person.create_with_user(login, f"Inspector, {short} (seed, invented)", password=None, is_invented=True)
                Assignment.objects.get_or_create(person=p, role_id="inspector", scope_type="abattoir", scope_value=ab.code)
                people = [p]
        out = []
        for p in people:
            dev = Device.objects.filter(person=p, label="seed_officeviews phone", revoked_at__isnull=True).first()
            if dev is None:
                dev = Device.objects.create(person=p, label="seed_officeviews phone", token_hash=uuid.uuid4().hex + uuid.uuid4().hex)
            out.append((p, dev))
        return out

    def register_avg(self, ab):
        """The average kill a day (units): the register's figure when it has one, else the design's, else a size by tier."""
        prof = getattr(ab, "register_profile", None)
        avg = getattr(prof, "average_throughput", None) if prof is not None else None
        return avg or DESIGN_AVG.get(ab.name) or TIER_AVG.get(ab.tier, 40)

    # ---------------- one day ----------------
    def send(self, person, dev, at, messages, totals):
        """Send messages as the phone would, with the clock set to `at` (the day being played)."""
        with mock.patch("django.utils.timezone.now", return_value=at.astimezone(datetime.timezone.utc)):
            body = {"device_id": str(dev.device_id), "device_time": at.isoformat(timespec="seconds"), "app_version": "seed",
                    "messages": messages}
            res = process_call(person, dev, body)["results"]
        bad = [r for r in res if r.get("outcome") != "accepted"]
        totals["refused"] += len(bad)
        return res

    def msg(self, mtype, rid, payload, at):
        return {"message_id": str(uuid.uuid4()), "type": mtype, "record_id": rid, "entered_at": at.isoformat(timespec="seconds"),
                "base_chain_seq": None, "urgent": False, "payload": payload, "form_version_id": str(self.fv.pk)}

    def play_day(self, ab, lines, staff, day, totals, last=False):
        R = random.Random(f"{ab.code}|{day.isoformat()}")
        insp, dev = staff[0]
        rid = str(make_record_id(ab.abattoir_id, day, "Shift 1"))
        from ledger.models import DailyRecord
        if DailyRecord.objects.filter(abattoir=ab, record_date=day).exists():
            return "exists"
        if R.random() < 0.04:
            return "left_out"                                                   # the abattoir did not report that day (made-up)
        at = lambda h, m: datetime.datetime.combine(day, datetime.time(h, m), tzinfo=SA)   # noqa: E731
        self.send(insp, dev, at(6, 30), [self.msg("day.open", rid, {"abattoir_id": str(ab.abattoir_id), "record_date": day.isoformat(),
                                                                     "shift": "Shift 1"}, at(6, 30))], totals)
        rec = DailyRecord.objects.filter(pk=rid).first()
        if rec is None:
            return "refused_open"
        totals["days"] += 1
        # how many of each species, per line (the design's dayRecords: the line's share of the average, 82 % to 118 %)
        avg = self.avg
        shares = {1: [1], 2: [0.6, 0.4], 3: [0.5, 0.3, 0.2]}.get(len(lines), [1 / len(lines)] * len(lines))
        codes = P.species_codes(self.defn)
        heads = {}
        for ln, share in zip(lines, shares):
            sps = [s for s in (ln.species or []) if s in codes]       # ostrich and game are not on the Production list yet: not counted
            if not sps:
                continue
            mix = {s: MIX.get(s, 1.0) for s in sps}
            tot = sum(mix.values())
            units = avg * share * (0.82 + R.random() * 0.36)
            for s in sps:
                f = P.unit_factor(self.defn, s) or 1
                heads[(ln.line_no, s)] = max(0, round(units * mix[s] / tot / f))
        # the Morning: the base day of the rule vectors, with this abattoir's chillers and site numbers, and one lot per species
        vals = copy.deepcopy(self.base)
        for k in [k for k in vals if k.startswith("pre.chiller.clean#") or k.startswith("pre.chiller.empty#") or k.startswith("am.lot#")]:
            del vals[k]
        for i in range(1, ab.chiller_count + 1):
            vals[f"pre.chiller.clean#{i}"] = {"answer": "yes"}
            vals[f"pre.chiller.empty#{i}"] = {"answer": "yes"}
        snap = rec.settings_snapshot or {}
        for key, base_v in (("pre.ster", 83), ("pre.hw", 41)):
            if key in snap:
                for k in [k for k in vals if k.startswith(key + "#")]:
                    del vals[k]
                for i in range(1, int(snap[key]) + 1):
                    vals[f"{key}#{i}"] = {"number": str(i), "value": str(base_v + i)}
        by_am = {}
        for (_, s), n in heads.items():
            by_am[AM_SPECIES.get(s, "Other")] = by_am.get(AM_SPECIES.get(s, "Other"), 0) + n
        other_name = ", ".join(sorted({s for ln in lines for s in (ln.species or []) if s not in codes})) or "Horses"
        if not by_am:                                       # ostrich or game: the ante-mortem lot is kept, Production cannot count them yet
            by_am = {"Other": max(1, round(avg * (0.82 + R.random() * 0.36)))}
        for i, (am, n) in enumerate(sorted(by_am.items()), start=1):
            doa = 1 if R.random() < 0.25 else 0
            lot = {"lot": f"Lot {i}", "insp": str(n + doa), "doa": str(doa), "dip": "0", "em": "0", "fit": str(n)}
            if self.fv.version_no >= 2:
                lot.update({"species": am, "species_other": other_name if am == "Other" else "", "permits": "yes", "procedures": "yes",
                            "lk": "0", "defects": "One animal dead on arrival (made-up)" if doa else "",
                            "action": "Removed to the condemned area and recorded (made-up)" if doa else ""})
            vals[f"am.lot#{i}"] = lot
        msgs = [self.msg("entry.set", rid, {"item_key": k.rpartition("#")[0], "slot": int(k.rpartition("#")[2]), **v}, at(6, 45))
                for k, v in vals.items() if v is not None]
        for i in range(0, len(msgs), 40):
            self.send(insp, dev, at(6, 45), msgs[i:i + 40], totals)
        st = record_state(rec)
        decided = False
        if st.get("complete"):
            r = self.send(insp, dev, at(6, 55), [self.msg("decision.record", rid, {"verdict": "may", "reasons": "",
                                                                                     "phone_facts_hash": st["facts_hash"]}, at(6, 55))], totals)
            decided = r and r[0].get("outcome") == "accepted"
        # Production: counts, condemnations by condition, the line's checks, complete
        prod = []
        for (line_no, s), n in heads.items():
            prod.append(("prod.count", line_no * 100 + P.species_index(self.defn, s), {"line": line_no, "species": s, "head": n}))
        carc_slot, offal_slot = 0, 0
        for (line_no, s), n in heads.items():
            k = round(n * 0.004 * (0.4 + R.random() * 1.2) + (1 if R.random() < 0.3 else 0))
            conds = {}
            while k > 0:
                c = pick(R, CARC)
                x = min(k, 1 + int(R.random() * 3))
                conds[c] = conds.get(c, 0) + x
                k -= x
            if conds:
                for c, x in conds.items():
                    carc_slot += 1
                    prod.append(("prod.carcass_condemnation", carc_slot, {"line": line_no, "species": s, "condition": c, "number": x}))
            else:
                carc_slot += 1
                prod.append(("prod.carcass_condemnation", carc_slot, {"line": line_no, "species": s, "none": True}))
            o = round(n * 0.035 * (0.5 + R.random()))
            orows = {}
            while o > 0:
                item_cond = pick(R, OFFAL)
                x = min(o, 1 + int(R.random() * 6))
                orows[item_cond] = orows.get(item_cond, 0) + x
                o -= x
            if orows:
                for (item, c), x in orows.items():
                    offal_slot += 1
                    prod.append(("prod.offal_condemnation", offal_slot, {"line": line_no, "species": s, "item": item, "condition": c, "number": x}))
            else:
                offal_slot += 1
                prod.append(("prod.offal_condemnation", offal_slot, {"line": line_no, "species": s, "none": True}))
        checks = P.checks_for(self.defn, ab.tier)
        for ln in lines:
            if checks:
                skip = R.random() < 0.08                                                  # now and then one check is not answered
                for i, c in enumerate(checks, start=1):
                    if skip and i == len(checks):
                        continue
                    prod.append(("prod.scheduled_check", ln.line_no * 100 + i,
                                 {"line": ln.line_no, "check": c["id"], "ok": "yes", "value": (84.0 if "ster" in c["id"] else 6.5) if c["unit"] else None}))
            else:
                prod.append(("prod.post_mortem_done", ln.line_no, {"line": ln.line_no, "answer": "yes"}))
        prod.append(("prod.notifiable", 1, {"status": "none", "disease": ""}))
        # every member of the inspection staff who works that day sends part of it from their own phone (the design: each person
        # completes the daily record); now and then one does not (5 %; a made-up few often miss it, 45 %)
        working = [(p, dv) for i, (p, dv) in enumerate(staff)
                   if i == 0 or R.random() >= (0.45 if int(uuid.UUID(str(p.person_id))) % 13 == 0 else 0.05)]
        by = {}
        for i, item in enumerate(prod):
            by.setdefault(working[i % len(working)], []).append((i, item))
        late = last and len(working) > 1 and R.random() < 0.5            # the last day: one phone finds signal only the next morning
        late_sent = False
        for j, ((p, dv), items) in enumerate(by.items()):
            pm = [self.msg("entry.set", rid, {"item_key": k, "slot": s, "data": d}, at(10 + i % 5, (i * 7) % 60)) for i, (k, s, d) in items]
            when = at(15, 0)
            if late and j == len(by) - 1:
                nxt = datetime.datetime.combine(day + datetime.timedelta(days=1), datetime.time(7, 5 + int(R.random() * 50)), tzinfo=SA)
                if nxt < datetime.datetime.now(SA):
                    when, late_sent = nxt, True
            for i in range(0, len(pm), 40):
                self.send(p, dv, when, pm[i:i + 40], totals)
        # now and then a non-conformance (made-up wording)
        if R.random() < 0.06:
            lvl, area, cat, desc = NC_SAMPLES[int(R.random() * len(NC_SAMPLES))]
            p = {"area": area, "category": cat, "level": lvl, "description": desc}
            if lvl != "Minor":
                p["immediate_action"] = "Stopped and put right on the spot (made-up)."
            self.send(insp, dev, at(11, 20), [self.msg("nc.raise", rid, p, at(11, 20))], totals)
        self.send(insp, dev, at(15, 30), [self.msg("entry.set", rid, {"item_key": "prod.complete", "slot": 1, "data": {"done": True}}, at(15, 30))], totals)
        # the close with a finger signature (a few days are left unsigned, made-up; a day whose last phone has not sent is not closed)
        if decided and not late_sent and R.random() >= 0.04:
            st = record_state(rec)
            r = self.send(insp, dev, at(15, 40), [self.msg("morning.close", rid, {"signature_png": SIG, "facts_hash": st["facts_hash"]}, at(15, 40))], totals)
            if r and r[0].get("outcome") == "accepted":
                totals["closed"] += 1
        return "played"
