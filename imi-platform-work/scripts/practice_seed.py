"""PRACTICE COPY seed (scripts/practice-reset.sh runs it): INVENTED abattoirs, people and a few days of history in imi_practice.

Everything here is made up: three practice abattoirs (Alpha, Bravo, Charlie), ten practice people with short practice passwords (this Mac
only), and the history a tester should see. Abattoir Charlie is left CLEAN (no history) so a tester can raise from scratch.

HOW THE HISTORY IS MADE (the chain and its hashes stay valid; no SQL writes a ledger row):
- The set-up rows (abattoirs, lines, people, assignments) are made the way seed_invented makes them (Django objects, all is_invented).
- Every Morning, decision, close and CAR step goes through the program's OWN routes (/api/v1/auth/login, /api/v1/sync, the manager
  routes), inside this process (Django's test client: the same URLs, middleware, sign-in, permission wall and database rules).
- History days are sent AS IF the phone synced on that day: for those calls only, this process's clock (django.utils.timezone.now) is set
  to that day, so the message's arrival time is that day (the correction window (72 hours since 19 Nov 2026) and the "arrived late" marks then read true).
  The database's own clock still stamps the ledger lines and the office's actions with today's time.
- The office steps that close, withdraw or correct are done at TODAY's real time.

Refuses unless the database is imi_practice and every abattoir and person is invented.
"""
import base64
import datetime
import json
import os
import struct
import sys
import uuid
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))
os.chdir(os.path.join(ROOT, "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "imi.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.db import transaction  # noqa: E402
from django.test import Client  # noqa: E402
from django.utils import timezone as djtz  # noqa: E402

if settings.DATABASES["default"]["NAME"] != "imi_practice" or settings.DATABASES["default"]["PORT"] != 5434:
    sys.exit("practice_seed: refusing: this is not the practice database (imi_practice on port 5434)")
if settings.IMI_ENV != "development":
    sys.exit("practice_seed: refusing: IMI_ENV must be development")

from ledger.ids import record_id  # noqa: E402
from people.dbkind import current_kind  # noqa: E402
from people.guards import assert_all_invented  # noqa: E402
from people.models import Abattoir, Assignment, DatabaseKind, Person, SlaughterLine  # noqa: E402

SA = datetime.timezone(datetime.timedelta(hours=2))
VEC = json.load(open(os.path.join(ROOT, "shared", "rules-vectors.json"), encoding="utf-8"))

# ---------------- the practice set-up (all invented) ----------------
PN, PS = "Province North (practice)", "Province South (practice)"
ABATTOIRS = [
    # code, name, province, tier, chillers, lines
    ("PR-ALPHA", "Abattoir Alpha (practice, invented)", PN, "medium", 2, [("Line 1", ["Cattle", "Sheep"])]),
    ("PR-BRAVO", "Abattoir Bravo (practice, invented)", PN, "medium", 2, [("Line 1", ["Cattle"])]),
    ("PR-CHARLIE", "Abattoir Charlie (practice, invented)", PS, "low", 2, [("Line 1", ["Cattle", "Sheep"])]),
]
# login, password (practice only, this Mac only), display name, [(role, scope type, scope value)]
PEOPLE = [
    ("anna", "anna1", "Anna Inspector (practice)", [("inspector", "abattoir", "PR-ALPHA")]),
    ("ben", "ben1", "Ben Inspector (practice)", [("inspector", "abattoir", "PR-ALPHA")]),
    ("carl", "carl1", "Carl Inspector (practice)", [("inspector", "abattoir", "PR-BRAVO")]),
    ("dina", "dina1", "Dina Inspector (practice)", [("inspector", "abattoir", "PR-CHARLIE")]),
    ("erik", "erik1", "Erik Vet (practice)", [("veterinarian", "abattoir", "PR-ALPHA"), ("veterinarian", "abattoir", "PR-CHARLIE")]),
    ("fiona", "fiona1", "Fiona Assistant Regional Manager (practice)", [("arm", "province", PN)]),
    ("gert", "gert1", "Gert Regional Manager North (practice)", [("rm", "province", PN)]),
    ("hanna", "hanna1", "Hanna Regional Manager South (practice)", [("rm", "province", PS)]),
    ("ivan", "ivan1", "Ivan Head Office (practice)", [("ho", "national", "")]),
    ("jana", "jana1", "Jana IMI Manager (practice)", [("imi_manager", "national", "")]),
]
PASSWORDS = {login: pw for login, pw, _, _ in PEOPLE}


def setup_people():
    if current_kind() == "real":                    # real sign-in S5: never on a real database; marks an unmarked one 'invented'
        sys.exit("practice_seed: refusing: this database is marked real")
    if current_kind() is None:
        DatabaseKind.objects.create(id=1, kind="invented", set_by="practice_seed (made-up data only)")
    with transaction.atomic():
        for code, name, prov, tier, chillers, lines in ABATTOIRS:
            ab, _ = Abattoir.objects.get_or_create(code=code, defaults=dict(
                name=name, species_group="red_meat", province=prov, tier=tier, chiller_count=chillers, is_invented=True))
            for ln, sp in lines:
                SlaughterLine.objects.get_or_create(abattoir=ab, name=ln, defaults=dict(species=sp))
        for login, pw, display, roles in PEOPLE:
            p = Person.objects.filter(login_name__iexact=login).first() or Person.create_with_user(login, display, password=pw, is_invented=True)
            for role, st, sv in roles:
                Assignment.objects.get_or_create(person=p, role_id=role, scope_type=st, scope_value=sv)
        assert_all_invented()


# ---------------- the clock (history days only) ----------------
_real_now = djtz.now
_offset = [datetime.timedelta(0)]


def _now():
    return _real_now() + _offset[0]


djtz.now = _now


def at(day_offset, hh, mm=0):
    """Set this process's clock to day `day_offset` (0 = today, -3 = three days ago), hh:mm South African time; never later than now."""
    today = _real_now().astimezone(SA).date()
    t = datetime.datetime.combine(today + datetime.timedelta(days=day_offset), datetime.time(hh, mm), SA)
    t = min(t, _real_now() - datetime.timedelta(minutes=1))
    _offset[0] = t - _real_now()


def real_time():
    _offset[0] = datetime.timedelta(0)


def day(n):
    return (_real_now().astimezone(SA).date() + datetime.timedelta(days=n)).isoformat()


def tiny_png():
    w = h = 24
    raw = b"".join(b"\x00" + b"\xff\xff\xff" * w for _ in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    return "data:image/png;base64," + base64.b64encode(png).decode()


SIG = tiny_png()


def _json(r):
    try:
        return json.loads(r.content or b"{}")
    except ValueError:
        return {}


class Fail(SystemExit):
    pass


def must(cond, what):
    if not cond:
        raise Fail(f"practice_seed: FAILED at: {what}")


# ---------------- an inspector's phone, through /api/v1/sync ----------------
class Phone:
    def __init__(self, login):
        self.login = login
        self.c = Client(HTTP_HOST="127.0.0.1")
        r = self.c.post("/api/v1/auth/login", {"login_name": login, "password": PASSWORDS[login], "client": "phone",
                                               "device_label": "practice seed"}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
        b = _json(r)
        must(r.status_code == 200, f"phone sign-in of {login}: {r.status_code} {b}")
        self.tok, self.dev, self.person_id = b["token"], b["device_id"], b["person_id"]
        su = self.get("setup")
        self.abs = {a["code"]: a for a in su["abattoirs"]}
        self.fv = su["forms"]["RM-MORNING"]["form_version_id"]

    def get(self, path):
        r = self.c.get("/api/v1/" + path, HTTP_AUTHORIZATION="Bearer " + self.tok, HTTP_X_IMI_PHONE_PAGE="2")
        must(r.status_code == 200, f"{self.login} GET {path}: {r.status_code}")
        return _json(r)

    def send(self, rid, mtype, payload, ok=True):
        now = djtz.now().astimezone(SA).isoformat(timespec="seconds")
        m = {"message_id": str(uuid.uuid4()), "type": mtype, "record_id": rid, "form_version_id": self.fv, "entered_at": now,
             "payload": payload, "base_chain_seq": None}
        r = self.c.post("/api/v1/sync", {"device_id": self.dev, "device_time": now, "messages": [m]}, content_type="application/json",
                        HTTP_AUTHORIZATION="Bearer " + self.tok, HTTP_X_IMI_PHONE_PAGE="2")
        must(r.status_code == 200, f"{self.login} sync {mtype}: HTTP {r.status_code}")
        res = _json(r)["results"][0]
        if ok:
            must(res["outcome"] == "accepted", f"{self.login} {mtype}: {res.get('reason_code')} {res}")
        res["_message_id"] = m["message_id"]
        return res

    def state(self, rid):
        return self.get(f"records/{rid}/state")

    # -- a whole Morning
    def open_day(self, code, date, shift="Shift 1"):
        ab = self.abs[code]
        rid = str(record_id(uuid.UUID(ab["abattoir_id"]), datetime.date.fromisoformat(date), shift))
        self.send(rid, "day.open", {"abattoir_id": ab["abattoir_id"], "record_date": date, "shift": shift})
        return rid

    def fill(self, rid, overrides=None):
        st = self.state(rid)
        vals = dict(VEC["v2"]["base_day"]["values"] if st.get("form_version_no") == 2 else VEC["base_day"]["values"])
        vals.update(overrides or {})
        for k, v in vals.items():
            item, _, slot = k.rpartition("#")
            self.send(rid, "entry.set", {"item_key": item, "slot": int(slot), **v})
        st = self.state(rid)
        must(st.get("complete"), f"the Morning of {rid} is complete after filling: missing {st.get('missing')}")

    def decide_may(self, rid):
        self.send(rid, "decision.record", {"verdict": "may", "reasons": "", "phone_facts_hash": self.state(rid)["facts_hash"]})

    def close(self, rid):
        self.send(rid, "morning.close", {"signature_png": SIG, "facts_hash": self.state(rid)["facts_hash"]})

    # -- CAR steps
    def raise_nc(self, rid, level, desc, area="Slaughter floor", cat="Hygiene", imm=None, due=None, rtype="abattoir", recipient=None,
                 person=None, replaces=None, clause=None):
        p = {"area": area, "category": cat, "level": level, "description": desc, "recipient_type": rtype}
        if imm:
            p["immediate_action"] = imm
        if due:
            p["due_on"] = due
        if recipient:
            p["recipient"] = recipient
        if person:
            p["recipient_person_id"] = person
        if replaces:
            p["replaces_car_ref"] = replaces
        if clause:
            p["clause"] = clause
        res = self.send(rid, "nc.raise", p)
        return {"rid": rid, "nc_id": res["nc_id"], "num": res["car_number"]}

    def car(self, c):
        for x in self.state(c["rid"])["cars"]:
            if x["car_number"] == c["num"]:
                return x
        raise Fail(f"practice_seed: CAR {c['num']} not in its record state")

    def issue(self, c, due=None, rtype="abattoir", recipient=None, on=None):
        x = self.car(c)
        p = {"nc_id": c["nc_id"], "recipient_type": rtype, "signature_png": SIG, "car_hash": x["car_hash"]}
        if due:
            p["due_on"] = due
        if recipient:
            p["recipient"] = recipient
        if on:
            p["done_on_record_id"] = on
        return self.send(c["rid"], "nc.issue", p)

    def reply(self, c, rc, ca, corrected_on, by, round_no=1, on=None):
        p = {"nc_id": c["nc_id"], "root_cause": rc, "corrective_action": ca, "corrected_on": corrected_on, "corrected_by": by,
             "signed_on_paper": True, "round_no": round_no}
        if on:
            p["done_on_record_id"] = on
        r = self.send(c["rid"], "nc.reply", p)
        must(r["counts"], f"reply to {c['num']} counts")
        return r

    def check(self, c, effective, note, new_due=None, round_no=1, on=None):
        p = {"nc_id": c["nc_id"], "effective": effective, "note": note, "round_no": round_no}
        if new_due:
            p["new_due_on"] = new_due
        if on:
            p["done_on_record_id"] = on
        r = self.send(c["rid"], "nc.check", p)
        must(r["counts"], f"check of {c['num']} counts")
        return r


# ---------------- a manager on the website, through the manager routes ----------------
class Office:
    def __init__(self, login):
        self.login = login
        self.c = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
        self.c.get("/api/v1/auth/csrf")
        r = self.c.post("/api/v1/auth/login", {"login_name": login, "password": PASSWORDS[login], "client": "web"},
                        content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2", HTTP_X_CSRFTOKEN=self.c.cookies["csrftoken"].value)
        must(r.status_code == 200, f"web sign-in of {login}: {r.status_code} {_json(r)}")

    def post(self, path, data):
        self.c.get("/api/v1/auth/csrf")
        r = self.c.post("/api/v1/" + path, data, content_type="application/json", HTTP_X_CSRFTOKEN=self.c.cookies["csrftoken"].value)
        b = _json(r)
        must(r.status_code == 200, f"{self.login} POST {path}: {r.status_code} {b}")
        return b

    def review(self, c, outcome, text="", new_due=None):
        d = {"outcome": outcome, "text": text, "signature_png": SIG}
        if new_due:
            d["new_due_on"] = new_due
        return self.post(f"records/{c['rid']}/cars/{c['nc_id']}/review", d)

    def withdraw(self, c, kind, reason):
        return self.post(f"records/{c['rid']}/cars/{c['nc_id']}/withdraw", {"kind": kind, "reason": reason})

    def correct(self, c, reason, **new):
        return self.post(f"records/{c['rid']}/cars/{c['nc_id']}/correct", {"reason": reason, **new})


def main():
    setup_people()
    ben_id = str(Person.objects.get(login_name="ben").person_id)
    out = {}

    # ===== Abattoir Bravo (Carl): 4 days ago, a CAR issued with a due date that has passed -> OVERDUE
    at(-4, 6, 30)
    carl = Phone("carl")
    b4 = carl.open_day("PR-BRAVO", day(-4))
    carl.fill(b4)
    at(-4, 7, 5)
    carl.decide_may(b4)
    at(-4, 9, 40)
    out["overdue"] = carl.raise_nc(b4, "Major", "Carcass splitting saw not sterilised between carcasses (practice, invented).",
                                   area="Evisceration", imm="Saw sterilised; the last two carcasses re-inspected.", due=day(-1))
    carl.issue(out["overdue"])
    at(-4, 15, 0)
    carl.close(b4)

    # ===== Abattoir Alpha (Anna and Ben): four days of history
    # day -4: the CAR that is closed after TWO rounds
    at(-4, 6, 15)
    anna = Phone("anna")
    a4 = anna.open_day("PR-ALPHA", day(-4))
    anna.fill(a4)
    at(-4, 7, 0)
    anna.decide_may(a4)
    at(-4, 10, 20)
    two = out["two_rounds"] = anna.raise_nc(a4, "Major", "Hand-wash basin at the evisceration table without soap (practice, invented).",
                                            area="Evisceration", imm="Soap put in; the workers washed their hands again.", due=day(-3))
    anna.issue(two)
    at(-4, 15, 30)
    anna.close(a4)

    # day -3: reply to round 1; the Major awaiting a reply is raised and issued
    at(-3, 6, 20)
    a3 = anna.open_day("PR-ALPHA", day(-3))
    anna.fill(a3)
    at(-3, 7, 0)
    anna.decide_may(a3)
    at(-3, 8, 0)
    anna.reply(two, "The soap dispenser was not on the cleaning team's refill list.", "Soap dispenser added to the refill list.",
               day(-3), "Floor supervisor (practice)", round_no=1, on=a3)
    at(-3, 11, 15)
    out["major_waiting"] = anna.raise_nc(a3, "Major", "Condensation dripping onto carcasses in chiller 2 (practice, invented).",
                                         area="Chiller", cat="Structure", imm="Carcasses under the drip trimmed; the drip area cordoned off.",
                                         due=day(3))
    anna.issue(out["major_waiting"])
    at(-3, 15, 0)
    anna.close(a3)

    # day -2: the check on site finds round 1 NOT effective (round 2 starts); a Minor raised and NOT issued (red reminder)
    at(-2, 6, 25)
    a2 = anna.open_day("PR-ALPHA", day(-2))
    anna.fill(a2)
    at(-2, 7, 0)
    anna.decide_may(a2)
    at(-2, 8, 30)
    anna.check(two, False, "Dispenser empty again this morning.", new_due=day(-1), round_no=1, on=a2)
    at(-2, 10, 0)
    out["not_issued"] = anna.raise_nc(a2, "Minor", "Boot wash at the entrance to the slaughter floor not working (practice, invented).",
                                      area="Slaughter floor", cat="Hygiene")
    at(-2, 10, 30)
    out["to_withdraw"] = anna.raise_nc(a2, "Minor", "Apron rack placed too close to the inedible bin (practice, invented).",
                                       area="Slaughter floor", cat="Hygiene", due=day(5))
    at(-2, 11, 0)
    out["for_vet"] = anna.raise_nc(a2, "Major", "Carcass hooks returned to the line without washing (practice, invented).",
                                   area="Slaughter floor", cat="Hygiene", imm="Hooks taken off and washed; the carcasses checked.", due=day(1))
    anna.issue(out["for_vet"])
    at(-2, 15, 0)
    anna.close(a2)

    # day -1: round 2 reply and an effective check; the CAR against an FSA staff member (Ben, picked from the list)
    at(-1, 6, 20)
    a1 = anna.open_day("PR-ALPHA", day(-1))
    anna.fill(a1)
    at(-1, 7, 0)
    anna.decide_may(a1)
    at(-1, 8, 0)
    anna.reply(two, "Refills done only once a day.", "Refills now at every break; the supervisor signs the refill sheet.",
               day(-1), "Floor supervisor (practice)", round_no=2, on=a1)
    at(-1, 9, 0)
    anna.check(two, True, "Soap present at every basin; refill sheet signed.", round_no=2, on=a1)
    at(-1, 10, 0)
    anna.reply(out["for_vet"], "No hook-washing step at the end of the line.", "Hook washer installed; hooks washed before they return.",
               day(-1), "Line manager (practice)", round_no=1, on=a1)
    at(-1, 11, 0)
    out["fsa_staff"] = anna.raise_nc(a1, "Minor", "Ante-mortem inspection sheet left incomplete at the end of the shift (practice, invented).",
                                     area="Lairage", cat="Records", rtype="fsa_staff", person=ben_id, due=day(4))
    anna.issue(out["fsa_staff"], rtype="fsa_staff")
    at(-1, 15, 0)
    anna.close(a1)

    # ===== TODAY at Alpha (Ben opens and fills; no decision yet, so a tester can decide with a Critical open)
    at(0, 6, 10)
    ben = Phone("ben")
    a0 = ben.open_day("PR-ALPHA", day(0))
    ben.fill(a0)
    at(0, 6, 40)
    out["critical"] = ben.raise_nc(a0, "Critical", "Faecal contamination on a carcass passed the final inspection point (practice, invented).",
                                   area="Evisceration", cat="Contamination", imm="Carcass detained and trimmed; line slowed down.")
    real_time()
    out["to_correct"] = ben.raise_nc(a0, "Minor", "Knife steriliser at the head table too cool (practice, invented).",
                                     area="Slaughter floor", cat="Hygiene", due=day(2))

    # ===== TODAY at Bravo (Carl): a suspected notifiable disease at ante-mortem, so the C015 print exists for today
    at(0, 6, 5)
    carl = Phone("carl")
    b0 = carl.open_day("PR-BRAVO", day(0))
    carl.fill(b0, {"am.notifiable#1": {"status": "suspected", "disease": "Lumpy Skin Disease"}})
    at(0, 6, 35)
    t = djtz.now().astimezone(SA).isoformat(timespec="seconds")
    carl.send(b0, "disease.notify", {"step": "rm_phoned", "notified_at": t, "how": "phone"})
    carl.send(b0, "disease.notify", {"step": "state_vet", "notified": True, "notified_at": t, "how": "phone"})
    carl.send(b0, "disease.report", {"species": "Bovine", "lot": "Lot 1", "clinical_signs": "Skin nodules on three animals (practice, invented).",
                                     "action_taken": "Lot isolated in the suspect pen; State vet called (practice).", "batch_size": 12,
                                     "cases": 3, "deaths": 0, "destroyed": 0, "slaughtered": 0})
    at(0, 6, 45)
    carl.send(b0, "decision.record", {"verdict": "not", "reasons": "Suspected Lumpy Skin Disease in Lot 1: waiting for the State vet (practice)."})
    out["_bravo_today"] = b0

    # ===== the office, at today's real time
    gert = Office("gert")
    gert.review(two, "accepted", "Two rounds; effective on the second check. Closed.")
    gert.withdraw(out["to_withdraw"], "to_be_replaced", "Wrong area: the rack is in the dispatch passage (practice).")
    out["replacement"] = ben.raise_nc(a0, "Minor", "Apron rack placed too close to the inedible bin in the dispatch passage (practice, invented).",
                                      area="Dispatch", cat="Hygiene", due=day(5), replaces=out["to_withdraw"]["num"])
    gert.correct(out["to_correct"], "The temperature was far too low for a Minor (practice).", level="Major",
                 immediate_action="Knives changed to the second steriliser until it is repaired.",
                 description="Knife steriliser at the head table at 62 degrees, far below the limit (practice, invented).")

    # ===== what came out (checked, not assumed)
    rows = {}
    for key, c in out.items():
        if key.startswith("_"):
            continue
        st = anna.car(c) if c["rid"] != b4 else carl.car(c)
        rows[key] = (c["num"], st.get("status"), st.get("flags"))
    expect = {"overdue": ("issued", "overdue"), "two_rounds": ("closed", None), "major_waiting": ("issued", None),
              "not_issued": ("raised", "not_issued_reminder"), "to_withdraw": ("withdrawn", None), "fsa_staff": ("issued", None), "for_vet": ("awaiting_check", None),
              "critical": ("raised", None), "to_correct": ("raised", None), "replacement": ("raised", None)}
    bad = []
    for key, (status, flag) in expect.items():
        num, st, flags = rows[key]
        ok = st == status and (flag is None or flag in (flags or []))
        print(f"  {'ok ' if ok else 'BAD'} {key:14s} CAR {num}: {st} {flags}")
        if not ok:
            bad.append(key)
    must(not bad, f"the seeded CARs are not in the states expected: {bad}")
    print("practice_seed: done. Abattoir Charlie has no history (for raising from scratch).")


if __name__ == "__main__":
    main()
