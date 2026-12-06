"""Load the REAL people (and, if given, the real abattoirs) into a database marked 'real' (real sign-in S5; design 3.3; poultry sizing
file 2.3; Louis 19 Nov 2026: the rehearsal uses real names).

    manage.py pilot_load <folder>                       a DRY RUN: checks every row, prints what it would add, changes nothing
    manage.py pilot_load <folder> --apply --operator "<full name>"     adds, in one go, only if every row is right

The folder holds PRIVATE files (names, and ID numbers as login names): keep it in IMI/Data/ marked PRIVATE, never in the code
repository. Files (UTF-8 CSV, first line the column names, exactly these columns):

  people.csv     login_name,display_name,role,abattoir_codes,province
                 login_name: the login (it may be the person's 13-digit ID number; that is the ONLY column an ID number may be in)
                 abattoir_codes: for inspectors and vets, one or more abattoir codes separated by ';'
                 province: for the assistant regional manager, the regional manager and the PEO (one of the nine, spelled exactly)
                 national roles (imi_manager, ho, ceo, caretaker): both empty
  abattoirs.csv  code,name,province,species_group,tier,chiller_count,line_species        (optional)
                 species_group red_meat or poultry; chiller_count 1 to 20 (never left to a default); line_species e.g. Cattle;Sheep

No password, e-mail or other column is accepted. Every person is made with NO usable password (a manager gives each a set-up code) and
as real (is_invented false). It only ADDS: a row already in the database is reported, and a difference is shown, never applied.
Screens and this command show an ID number only by its last 4 digits.
"""
import csv
import hashlib
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from people.accounts import INVENTED_MARKS, ROLE_SCOPES
from people.dbkind import current_kind
from people.history import account_change
from people.ids import login_name_problem, mask_login, normalise_digits
from people.models import Abattoir, AppRole, Assignment, Person, SlaughterLine

PROVINCES = ("Eastern Cape", "Free State", "Gauteng", "KwaZulu-Natal", "Limpopo", "Mpumalanga", "North West", "Northern Cape",
             "Western Cape")
PEOPLE_COLS = ["login_name", "display_name", "role", "abattoir_codes", "province"]
ABATTOIR_COLS = ["code", "name", "province", "species_group", "tier", "chiller_count", "line_species"]


def read_csv(path, cols):
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    rows = list(csv.reader(text.splitlines()))
    if not rows or [c.strip() for c in rows[0]] != cols:
        raise CommandError(f"refused: {path.name} must have exactly these columns, in this order: {','.join(cols)} "
                           "(no password, e-mail or any other column)")
    out = []
    for n, r in enumerate(rows[1:], start=2):
        if not any(c.strip() for c in r):
            continue
        if len(r) != len(cols):
            out.append((n, None))
            continue
        out.append((n, {c: v.strip() for c, v in zip(cols, r)}))
    return out, hashlib.sha256(raw).hexdigest()


def _name_problem(name):
    if not (2 <= len(name) <= 200):
        return "a name is 2 to 200 characters"
    if any(m in name for m in INVENTED_MARKS):
        return "a name marked (invented) or (practice) does not belong in a real database"
    return None


class Command(BaseCommand):
    help = "Load real people (and abattoirs) from PRIVATE CSV files into a database marked real. Dry run unless --apply."

    def add_arguments(self, parser):
        parser.add_argument("folder")
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--operator", default=None)

    def handle(self, *args, **o):
        if current_kind() != "real":
            raise CommandError("refused: this database is not marked real. Real people go only into a database marked real "
                               "(manage.py set_database_kind real).")
        folder = Path(o["folder"])
        ppath, apath = folder / "people.csv", folder / "abattoirs.csv"
        if not ppath.is_file():
            raise CommandError(f"refused: {ppath} not found")
        problems, plan_ab, plan_people, already, diffs = [], [], [], [], []
        new_codes = {}
        a_sha = None
        if apath.is_file():
            arows, a_sha = read_csv(apath, ABATTOIR_COLS)
            seen = set()
            for n, r in arows:
                where = f"abattoirs.csv line {n}"
                if r is None:
                    problems.append(f"{where}: the wrong number of columns")
                    continue
                bad = []
                if not (1 <= len(r["code"]) <= 32):
                    bad.append("code must be 1 to 32 characters")
                elif r["code"].lower() in seen:
                    bad.append("this code appears twice in the file")
                seen.add(r["code"].lower())
                if _name_problem(r["name"]):
                    bad.append(_name_problem(r["name"]))
                if r["province"] not in PROVINCES:
                    bad.append(f"province must be one of: {', '.join(PROVINCES)} (spelled exactly)")
                if r["species_group"] not in ("red_meat", "poultry"):
                    bad.append("species_group must be red_meat or poultry")
                if len(r["tier"]) > 16:
                    bad.append("tier is at most 16 characters")
                if not r["chiller_count"].isdigit() or not (1 <= int(r["chiller_count"]) <= 20):
                    bad.append("chiller_count must be a number from 1 to 20 (never left empty)")
                species = [s.strip() for s in r["line_species"].split(";") if s.strip()]
                if not species:
                    bad.append("line_species must name at least one species (e.g. Cattle;Sheep)")
                if bad:
                    problems += [f"{where} ({r['code'] or 'no code'}): {b}" for b in bad]
                    continue
                ex = Abattoir.objects.filter(code=r["code"]).first()
                if ex is not None:
                    already.append(f"abattoir {r['code']}")
                    for f, v in (("name", r["name"]), ("province", r["province"]), ("species_group", r["species_group"]),
                                 ("chiller_count", int(r["chiller_count"]))):
                        if getattr(ex, f) != v:
                            diffs.append(f"abattoir {r['code']}: {f} in the database is {getattr(ex, f)!r}, the file says {v!r} (not changed)")
                    continue
                new_codes[r["code"]] = r["province"]
                plan_ab.append((r, species))
        prows, p_sha = read_csv(ppath, PEOPLE_COLS)
        roles = set(AppRole.objects.values_list("role_code", flat=True))
        seen = set()
        for n, r in prows:
            where = f"people.csv line {n}"
            if r is None:
                problems.append(f"{where}: the wrong number of columns")
                continue
            r["login_name"] = normalise_digits(r["login_name"])       # fix batch 7 (P2-2): "8001 0150 0908 7" is the ID number
            who = mask_login(r["login_name"]) or "no login name"
            bad = []
            lp = login_name_problem(r["login_name"])
            if lp:
                bad.append(lp)
            elif r["login_name"].lower() in seen:
                bad.append("this login name appears twice in the file")
            seen.add(r["login_name"].lower())
            if _name_problem(r["display_name"]):
                bad.append(_name_problem(r["display_name"]))
            codes = [c.strip() for c in r["abattoir_codes"].split(";") if c.strip()]
            role = r["role"]
            scopes = ROLE_SCOPES.get(role, set())
            places = []
            if role not in roles or not scopes:
                bad.append(f"role must be one of: {', '.join(sorted(x for x in roles if x in ROLE_SCOPES))}")
            elif "abattoir" in scopes:
                if not codes or r["province"]:
                    bad.append(f"a {role} is given at abattoirs only: fill abattoir_codes, leave province empty")
                for c in codes:
                    if c not in new_codes and not Abattoir.objects.filter(code=c).exists():
                        bad.append(f"abattoir code {c} is not in the database or in abattoirs.csv")
                places = [("abattoir", c) for c in codes]
            elif "province" in scopes:
                if codes or r["province"] not in PROVINCES:
                    bad.append(f"a {role} is given for one province: fill province (one of the nine, spelled exactly), leave abattoir_codes empty")
                places = [("province", r["province"])]
            else:
                if codes or r["province"]:
                    bad.append(f"a {role} is national: leave abattoir_codes and province empty")
                places = [("national", "")]
            if bad:
                problems += [f"{where} ({who}): {b}" for b in bad]
                continue
            ex = Person.objects.filter(login_name__iexact=r["login_name"]).first()
            if ex is not None:
                already.append(f"person {who}")
                if ex.display_name != r["display_name"]:
                    diffs.append(f"person {who}: the name in the database differs from the file (not changed)")
                have = set(Assignment.objects.filter(person=ex, valid_to__isnull=True).values_list("role_id", "scope_type", "scope_value"))
                missing = {(role, st, sv) for st, sv in places} - have
                if missing:
                    diffs.append(f"person {who}: the file gives {len(missing)} role(s) the database does not have (not added)")
                continue
            plan_people.append((n, r, places))
        w = self.stdout.write
        w(f"people.csv sha256 {p_sha}" + (f"; abattoirs.csv sha256 {a_sha}" if a_sha else ""))
        w(f"Would add {len(plan_ab)} abattoir(s) and {len(plan_people)} person(s) with "
          f"{sum(len(p) for _, _, p in plan_people)} role(s); {len(already)} already in the database; {len(problems)} problem(s).")
        for x in problems:
            w("PROBLEM " + x)
        for x in diffs:
            w("DIFFERENT " + x)
        for _, r, places in plan_people:
            w(f"  + {r['display_name']} ({mask_login(r['login_name'])}): {r['role']} " + ", ".join(sv or "national" for _, sv in places))
        if problems:
            raise CommandError(f"refused: {len(problems)} problem(s). Fix the file(s) and run the dry run again. Nothing was changed.")
        if not o["apply"]:
            w("DRY RUN: nothing was changed. Run again with --apply --operator \"<full name>\" to add.")
            return
        operator = o["operator"] if o["operator"] is not None else input("Full name of the person at the keyboard: ")
        operator = " ".join((operator or "").split())
        if len(operator) < 3:
            raise CommandError("refused: type the FULL NAME of the person at the keyboard")
        why = f"pilot_load people.csv sha256 {p_sha}" + (f", abattoirs.csv sha256 {a_sha}" if a_sha else "")
        with account_change(None, why, f"{operator} (pilot_load)"):
            for r, species in plan_ab:
                ab = Abattoir.objects.create(code=r["code"], name=r["name"], province=r["province"], species_group=r["species_group"],
                                             tier=r["tier"], chiller_count=int(r["chiller_count"]), is_invented=False)
                SlaughterLine.objects.create(abattoir=ab, name="Line 1", species=species)
            for n, r, places in plan_people:
                p = Person.create_with_user(r["login_name"], r["display_name"], password=None, is_invented=False)
                for st, sv in places:
                    Assignment.objects.create(person=p, role_id=r["role"], scope_type=st, scope_value=sv)
                with connection.cursor() as cur:
                    cur.execute("SELECT imi_write_account_event(%s, 'preload', %s::jsonb)",
                                [p.pk, json.dumps({"file_sha256": p_sha, "line": n, "operator": operator})])
        w(f"Added {len(plan_ab)} abattoir(s) and {len(plan_people)} person(s), none with a password. "
          "Next: on the office page a manager gives each person a set-up code.")
