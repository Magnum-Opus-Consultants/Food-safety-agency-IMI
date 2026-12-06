"""Louis's OWN made-up demo data from the office design (IMI website mock-up - DEMO COPY for Department, 6 Nov 2026: ABATTOIRS, the
people built by buildPeople, the vets' map) and the design's own seeded random
numbers (hash, rng), so the seed gives the same "Designated" / "Awaiting PEO designation" pattern, dates and hours as the design.
Every name ends in "(demo)". Nothing here comes from the design's real-register block, and no personnel register is ever read."""
import datetime

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# id, name, province, kind (R red meat, P poultry, G game, O ostrich), registered a day, FSA client, staff placed, slaughter days
ABATTOIRS = [
    ("A01", "Kestrel Red Meat (demo)", "Gauteng", "R", 300, True, {"MI": 2, "ME": 2, "CL": 1}, None),
    ("A02", "Tamboti Pork (demo)", "Gauteng", "R", 120, True, {"MI": 1, "ME": 1}, None),
    ("A03", "Hadeda Poultry (demo)", "Gauteng", "P", 60000, True, {"MI": 1, "PME": 1}, [1, 2, 3, 4, 5, 6]),
    ("A04", "Mopane Meat (demo)", "Gauteng", "R", 18, True, {"MI": 1, "ME": 0}, None),
    ("A05", "Bluegum Beef (demo)", "Mpumalanga", "R", 600, True, {"MI": 2, "ME": 3, "CL": 1}, None),
    ("A06", "Ironwood Poultry (demo)", "Mpumalanga", "P", 9000, True, {"MI": 0, "PME": 1}, [1, 2, 3, 4, 5, 6]),
    ("A07", "Umdoni Abattoir (demo)", "Mpumalanga", "R", 45, False, None, None),
    ("A08", "Marula Meat (demo)", "Limpopo", "R", 45, True, {"MI": 0, "ME": 1}, None),
    ("A09", "Baobab Chickens (demo)", "Limpopo", "P", 30000, True, {"MI": 1, "PME": 1}, [1, 2, 3, 4, 5, 6]),
    ("A10", "Leadwood Game (demo)", "Limpopo", "G", 40, True, {"MI": 1, "ME": 1}, [2, 4, 6]),
    ("A11", "Sekelbos Abattoir (demo)", "North West", "R", 150, True, {"MI": 1, "ME": 2}, None),
    ("A12", "Kameeldoring Poultry (demo)", "North West", "P", 150000, True, {"MI": 1, "PME": 2}, [1, 2, 3, 4, 5, 6]),
    ("A13", "Witgat Meat (demo)", "Free State", "R", 80, True, {"MI": 1, "ME": 1}, None),
    ("A14", "Taaibos Rural Abattoir (demo)", "Free State", "R", 2, True, {"MI": 0, "ME": 1}, [1, 3]),
    ("A15", "Kraanvoel Beef (demo)", "Free State", "R", 250, False, None, None),
    ("A16", "Sandveld Lamb (demo)", "Northern Cape", "R", 40, True, {"MI": 1, "ME": 0}, None),
    ("A17", "Gemsbok Meat (demo)", "Northern Cape", "R", 14, True, {"MI": 1, "ME": 0}, None),
    ("A18", "Hornbill Poultry (demo)", "KwaZulu-Natal", "P", 180000, True, {"MI": 1, "PME": 2}, [1, 2, 3, 4, 5, 6]),
    ("A19", "Umthombo Meat (demo)", "KwaZulu-Natal", "R", 100, True, {"MI": 1, "ME": 1}, None),
    ("A20", "Nyala Game (demo)", "KwaZulu-Natal", "G", 30, False, None, [2, 4, 6]),
    ("A21", "Kiaat Ostrich (demo)", "Eastern Cape", "O", 60, True, {"MI": 1, "ME": 1}, None),
    ("A22", "Fynbos Red Meat (demo)", "Eastern Cape", "R", 400, True, {"MI": 2, "ME": 3, "CL": 1}, None),
    ("A23", "Spekboom Abattoir (demo)", "Eastern Cape", "R", 20, True, {"MI": 1, "ME": 0}, None),
    ("A24", "Weaver Chickens (demo)", "Western Cape", "P", 250000, True, {"MI": 1, "PME": 3}, [1, 2, 3, 4, 5, 6]),
    ("A25", "Renosterbos Ostrich (demo)", "Western Cape", "O", 30, False, None, None),
]
VET_MAP = [("Vet 01 (demo)", ["A01", "A02", "A03", "A04"]), ("Vet 02 (demo)", ["A05", "A06"]), ("Vet 03 (demo)", ["A08", "A09", "A10"]),
           ("Vet 04 (demo)", ["A11", "A12"]), ("Vet 05 (demo)", ["A13", "A14", "A16", "A17"]), ("Vet 06 (demo)", ["A18", "A19"]),
           ("Vet 07 (demo)", ["A21", "A22", "A23", "A24"])]
NEW_VETS = [("A05", "Vet 08 (demo)"), ("A08", "Vet 09 (demo)")]     # the design's two vets awaiting designation (NEWVET01, NEWVET02)
SLUG = {"Eastern Cape": "ec", "Free State": "fs", "Gauteng": "gp", "KwaZulu-Natal": "kzn", "Limpopo": "lp", "Mpumalanga": "mp",
        "North West": "nw", "Northern Cape": "nc", "Western Cape": "wc"}
TITLE = {"MI": "Inspector", "ME": "Examiner", "PME": "PME II", "CL": "Classifier"}


# ------------------------------------------------------------------ the design's seeded random numbers (hash, rng), 32-bit exact

def _i32(x):
    x &= 0xFFFFFFFF
    return x - 0x100000000 if x & 0x80000000 else x


def _imul(a, b):
    return _i32((a & 0xFFFFFFFF) * (b & 0xFFFFFFFF))


def jhash(s):
    h = 2166136261
    for c in s:
        h = _imul((h ^ ord(c)) & 0xFFFFFFFF, 16777619)
    return h & 0xFFFFFFFF


def rng(seed):
    state = [jhash(seed)]

    def nxt():
        a = _i32(_i32(state[0]) + 0x6D2B79F5)
        state[0] = a
        t = _imul(a ^ ((a & 0xFFFFFFFF) >> 15), 1 | a)
        t = _i32(t + _imul(t ^ ((t & 0xFFFFFFFF) >> 7), 61 | t)) ^ t
        return ((t ^ ((t & 0xFFFFFFFF) >> 14)) & 0xFFFFFFFF) / 4294967296
    return nxt


def js_round(x):
    import math
    return math.floor(x + 0.5)


def tier_of(kind, reg):
    if kind == "G":
        return "none"
    lo, mid = (2000, 100000) if kind == "P" else (20, 150)
    return "low" if reg <= lo else "medium" if reg <= mid else "high"


def people():
    """The design's buildPeople(): [{id, name, role, senior, ab, designated, ref, date}] (vets excluded)."""
    cnt = {"MI": 0, "ME": 0, "PME": 0, "CL": 0}
    out = []
    for ab, _name, _prov, kind, reg, client, staff, _days in ABATTOIRS:
        if not client:
            continue
        staff = {"MI": 0, "ME": 0, "PME": 0, "CL": 0, **staff}
        for r in ("MI", "ME", "PME", "CL"):
            for i in range(staff[r]):
                cnt[r] += 1
                R = rng(f"p{ab}{r}{i}")
                x = R()
                senior = r == "MI" and i == 0 and tier_of(kind, reg) == "high"
                day = 1 + int(R() * 27)
                month = int(R() * 9)
                pid = f"{r}{cnt[r]:02d}"
                out.append({"id": pid, "name": f"{TITLE[r]} {cnt[r]:02d} (demo)", "role": r, "senior": senior, "ab": ab,
                            "designated": r != "CL" and x < 0.86, "ref": f"DEMO-DES-{cnt[r]:02d}{r}",
                            "date": datetime.date(2026, month + 1, day)})
    return out


def submitted_before(pid, date):
    """The design's desigSubDate(): 14 to 45 days before the designation."""
    R = rng("sub" + pid)
    return date - datetime.timedelta(days=14 + int(R() * 32))


def register_extras(pid, ab, is_vet):
    """The design's register row: (vet contract version, competency checked)."""
    R = rng("d" + pid + ab)
    contract = ("V-003" if R() < 0.5 else "V-004") if is_vet else ""
    return contract, ("Yes, 2026 (demo)" if R() < 0.8 else "Due")
