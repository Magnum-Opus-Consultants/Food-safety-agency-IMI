"""Seed the abattoir register with MADE-UP data only (Louis's office design, 6 Nov 2026: its 25 invented "(demo)" abattoirs, the ABATTOIRS
array), as people.Abattoir rows with their lines and register profiles, and register profiles for the practice abattoirs PR-ALPHA,
PR-BRAVO and PR-CHARLIE when they exist.

The design's `<script id="real-register">` block holds REAL abattoir names: it is NOT loaded and nothing is copied from it (Louis's rule:
no real abattoir or person data in the made-up database without his word).

Safe to run twice: an existing abattoir, line or profile is left as it is. Refuses a database that is not marked 'invented'
(people.DatabaseKind) or that holds any row not marked invented.
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from people.dbkind import current_kind
from people.guards import NotInventedError, assert_all_invented
from people.models import Abattoir, SlaughterLine
from register import staffing as S
from register.models import AbattoirProfile

NOTE = "seed_register (made-up data)"

# The design's ABATTOIRS, field for field: id, name, province, species (R/P/G/O), registered a day, average a day, legal grade, FSA client,
# line types, staff placed {MI, ME, PME, CL}, slaughter days (0 Sun .. 6 Sat; default Mon-Fri), and the extras some rows carry.
DEMO = [
    ("A01", "Kestrel Red Meat (demo)", "Gauteng", "R", 300, 248, "high", True, ["cattle", "sheep"], {"MI": 2, "ME": 2, "CL": 1}, None, {}),
    ("A02", "Tamboti Pork (demo)", "Gauteng", "R", 120, 96, "high", True, ["pig"], {"MI": 1, "ME": 1}, None, {}),
    ("A03", "Hadeda Poultry (demo)", "Gauteng", "P", 60000, 48200, "high", True, ["broil1", "broil2"], {"MI": 1, "PME": 1}, [1, 2, 3, 4, 5, 6], {}),
    ("A04", "Mopane Meat (demo)", "Gauteng", "R", 18, 11, "low", True, ["cattle", "sheep", "pig"], {"MI": 1, "ME": 0}, None, {}),
    ("A05", "Bluegum Beef (demo)", "Mpumalanga", "R", 600, 512, "high", True, ["cattle", "sheep"], {"MI": 2, "ME": 3, "CL": 1}, None, {}),
    ("A06", "Ironwood Poultry (demo)", "Mpumalanga", "P", 9000, 7300, "high", True, ["broil1"], {"MI": 0, "PME": 1}, [1, 2, 3, 4, 5, 6], {}),
    ("A07", "Umdoni Abattoir (demo)", "Mpumalanga", "R", 45, 38, "high", False, ["cattle", "sheep", "pig"], None, None, {}),
    ("A08", "Marula Meat (demo)", "Limpopo", "R", 45, 41, "high", True, ["cattle", "sheep", "pig"], {"MI": 0, "ME": 1}, None, {}),
    ("A09", "Baobab Chickens (demo)", "Limpopo", "P", 30000, 26400, "high", True, ["broil1"], {"MI": 1, "PME": 1}, [1, 2, 3, 4, 5, 6], {}),
    ("A10", "Leadwood Game (demo)", "Limpopo", "G", 40, 22, "high", True, ["game"], {"MI": 1, "ME": 1}, [2, 4, 6],
     {"peo": (1, 1, "PEO letter DEMO-PEO-014 (made-up), 12 Mar 2026")}),
    ("A11", "Sekelbos Abattoir (demo)", "North West", "R", 150, 118, "high", True, ["cattle", "sheep"], {"MI": 1, "ME": 2}, None,
     {"extra": ("ME", 1, "Department letter DEMO-001 (made-up)", "14 Aug 2026", "PEO North West (demo)", "Hygiene findings on the sheep line", "Mar 2027")}),
    ("A12", "Kameeldoring Poultry (demo)", "North West", "P", 150000, 132000, "high", True, ["broil1", "broil2"], {"MI": 1, "PME": 2}, [1, 2, 3, 4, 5, 6], {}),
    ("A13", "Witgat Meat (demo)", "Free State", "R", 80, 63, "high", True, ["cattle", "sheep", "pig"], {"MI": 1, "ME": 1}, None, {}),
    ("A14", "Taaibos Rural Abattoir (demo)", "Free State", "R", 2, 2, "rural", True, ["cattle", "sheep", "pig"], {"MI": 0, "ME": 1}, [1, 3], {}),
    ("A15", "Kraanvoel Beef (demo)", "Free State", "R", 250, 204, "high", False, ["cattle"], None, None, {}),
    ("A16", "Sandveld Lamb (demo)", "Northern Cape", "R", 40, 31, "low", True, ["sheep"], {"MI": 1, "ME": 0}, None,
     {"legal_note": "Low throughput on the certificate: red meat reg 5(a) lets a low throughput abattoir that slaughters only sheep or goats "
                    "that day slaughter up to 40 units (pigs only: 30 units). Working tier is still Medium (40 registered units); the PEO may set less."}),
    ("A17", "Gemsbok Meat (demo)", "Northern Cape", "R", 14, 9, "low", True, ["cattle", "sheep", "pig"], {"MI": 1, "ME": 0}, None, {}),
    ("A18", "Hornbill Poultry (demo)", "KwaZulu-Natal", "P", 180000, 151000, "high", True, ["broil1", "broil2"], {"MI": 1, "PME": 2}, [1, 2, 3, 4, 5, 6],
     {"extra": ("PME", 1, "Department letter DEMO-002 (made-up)", "2 Sep 2026", "PEO KwaZulu-Natal (demo)", "Second evisceration line added", "Mar 2027")}),
    ("A19", "Umthombo Meat (demo)", "KwaZulu-Natal", "R", 100, 74, "high", True, ["cattle", "sheep"], {"MI": 1, "ME": 1}, None, {}),
    ("A20", "Nyala Game (demo)", "KwaZulu-Natal", "G", 30, 15, "high", False, ["game"], None, [2, 4, 6], {}),
    ("A21", "Kiaat Ostrich (demo)", "Eastern Cape", "O", 60, 44, "high", True, ["ostrich"], {"MI": 1, "ME": 1}, None, {}),
    ("A22", "Fynbos Red Meat (demo)", "Eastern Cape", "R", 400, 336, "high", True, ["cattle", "pig"], {"MI": 2, "ME": 3, "CL": 1}, None, {}),
    ("A23", "Spekboom Abattoir (demo)", "Eastern Cape", "R", 20, 12, "low", True, ["cattle", "sheep", "pig"], {"MI": 1, "ME": 0}, None, {}),
    ("A24", "Weaver Chickens (demo)", "Western Cape", "P", 250000, 221000, "high", True, ["broil1", "broil2"], {"MI": 1, "PME": 3}, [1, 2, 3, 4, 5, 6], {}),
    ("A25", "Renosterbos Ostrich (demo)", "Western Cape", "O", 30, 24, "high", False, ["ostrich"], None, None, {}),
]

# The practice abattoirs (people.seed / practice seed): made-up register details so every tab has something to show.
PRACTICE = {
    "PR-ALPHA": dict(kind="R", registration_no="PRACTICE-ALPHA (made-up)", registered_capacity=60, average_throughput=44, legal_grade="high",
                     staff_mi=1, staff_me=1),
    "PR-BRAVO": dict(kind="R", registration_no="PRACTICE-BRAVO (made-up)", registered_capacity=120, average_throughput=95, legal_grade="high",
                     staff_mi=1, staff_me=0),
    "PR-CHARLIE": dict(kind="R", registration_no="PRACTICE-CHARLIE (made-up)", registered_capacity=18, average_throughput=12, legal_grade="low",
                       staff_mi=0, staff_me=1),
}


def demo_profile(row):
    code, _name, _prov, kind, reg, avg, legal, client, _lines, staff, days, more = row
    staff = staff or {}
    p = dict(registration_no=f"DEMO-{code} (made-up)", kind=kind, fsa_client=client, registered_capacity=reg, average_throughput=avg,
             legal_grade=legal, operating_days=days or [1, 2, 3, 4, 5], staff_mi=staff.get("MI", 0), staff_me=staff.get("ME", 0),
             staff_pme=staff.get("PME", 0), staff_cl=staff.get("CL", 0), legal_note=more.get("legal_note", ""), updated_note=NOTE)
    if "extra" in more:
        role, n, ref, date, by, reason, review = more["extra"]
        p.update(extra_role=role, extra_n=n, extra_ref=ref, extra_date=date, extra_by=by, extra_reason=reason, extra_review=review)
    if "peo" in more:
        p.update(peo_mi=more["peo"][0], peo_me=more["peo"][1], peo_ref=more["peo"][2])
    return p


class Command(BaseCommand):
    help = "Seed the abattoir register with the design's made-up (demo) abattoirs and the practice abattoirs' register details."

    def handle(self, *args, **opts):
        if current_kind() != "invented":
            raise CommandError("refusing: this database is not marked 'invented' (people.DatabaseKind). Made-up data only goes into a "
                               "made-up database.")
        try:
            assert_all_invented()
        except NotInventedError as e:
            raise CommandError(str(e))
        made_ab = made_lines = made_prof = 0
        with transaction.atomic():
            for row in DEMO:
                code, name, prov, kind, reg, *_ = row
                tier = S.tier_of(kind, reg)
                ab, new = Abattoir.objects.get_or_create(code=code, defaults=dict(
                    name=name, species_group="poultry" if kind == "P" else "red_meat", province=prov,
                    tier=tier if tier in ("low", "medium", "high") else "low", chiller_count=2, is_invented=True))
                made_ab += new
                for lt in row[8]:
                    ln, sp = S.LINE_TYPES[lt]
                    _, new = SlaughterLine.objects.get_or_create(abattoir=ab, name=ln, defaults=dict(species=sp))
                    made_lines += new
                _, new = AbattoirProfile.objects.get_or_create(abattoir=ab, defaults=demo_profile(row))
                made_prof += new
            for code, p in PRACTICE.items():
                ab = Abattoir.objects.filter(code=code).first()
                if ab is None:
                    continue
                _, new = AbattoirProfile.objects.get_or_create(abattoir=ab, defaults=dict(fsa_client=True, operating_days=[1, 2, 3, 4, 5],
                                                                                          updated_note=NOTE, **p))
                made_prof += new
            assert_all_invented()
        self.stdout.write(f"Register (made-up data): {made_ab} new abattoir(s), {made_lines} new line(s), {made_prof} new register profile(s). "
                          f"Now {Abattoir.objects.count()} abattoirs, {AbattoirProfile.objects.count()} register profiles.")
