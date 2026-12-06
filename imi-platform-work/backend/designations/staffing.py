"""The staffing guideline and the design's staffing() (IMI website mock-up - DEMO COPY for Department, 6 Nov 2026: GUIDELINE, tierOf,
staffing, reqText), on the real data: the number REQUIRED comes from the guideline (applied with the PEO) plus the Department's extra;
it is compared with the people the Department has DESIGNATED and who are placed on site (Louis: people are designated, not registered).

The abattoir's registered capacity, species kind (red meat, poultry, game, ostrich), FSA-client flag and slaughter days are the
register's (the register app); `basis_of` reads them from there and falls back to people.Abattoir when the register holds nothing.
"""
from collections import defaultdict
from types import SimpleNamespace

GUIDELINE_LABEL = ('Guideline "Roles and number of registered inspectors required at abattoirs", file dated 7 Feb 2022 '
                   '(as labelled by the sender); apply with PEO')
TIERS = {"redmeat": {"lowMax": 20, "mediumMax": 150, "word": "units"}, "poultry": {"lowMax": 2000, "mediumMax": 100000, "word": "birds"}}
INF = float("inf")
GUIDELINE = {
    "redmeat": [
        {"max": 2, "vet": "state vet", "vh": 0, "MI": 0, "ME": 1},
        {"max": 20, "vet": "vet on call", "vh": 0, "MI": 1, "ME": 0},
        {"max": 50, "vet": "vet 1 h/week", "vh": 1, "MI": 1, "ME": 1},
        {"max": 100, "vet": "vet 2 h/week", "vh": 2, "MI": 1, "ME": 1},
        {"max": 150, "vet": "vet 3 h/week", "vh": 3, "MI": 1, "ME": 2, "rot": 1},
        {"max": 300, "vet": "vet 4 h/week", "vh": 4, "MI": 2, "ME": 2, "rot": 1, "cl": True},
        {"max": 500, "vet": "vet 2 h/day", "vh": -2, "MI": 2, "ME": 3, "rot": 1, "cl": True},
        {"max": INF, "vet": "vet 3 h/day", "vh": -3, "MI": 2, "ME": 4, "rot": 1, "cl": True},
    ],
    "poultry": [
        {"max": 50, "vet": "state vet", "vh": 0, "MI": 0, "PME": 0},
        {"max": 2000, "vet": "vet on call", "vh": 0, "MI": 0, "PME": 1},
        {"max": 10000, "vet": "vet 1 h/week", "vh": 1, "MI": 0, "PME": 2},
        {"max": 100000, "vet": "vet 4 h/week", "vh": 4, "MI": 1, "PME": 1},
        {"max": 200000, "vet": "vet 2 h/day", "vh": -2, "MI": 1, "PME": 2},
        {"max": INF, "vet": "vet 3 h/day", "vh": -3, "MI": 2, "PME": 2},
    ],
}
TIER_NAME = {"low": "Low", "medium": "Medium", "high": "High", "none": "Not banded"}
ROLE_NAME = {"MI": "Meat inspector", "ME": "Meat examiner", "PME": "Poultry meat examiner Level II", "CL": "Classifier",
             "VET": "Veterinarian (contracted)"}
DAY_NAMES = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]


def word(kind):
    return "birds" if kind == "P" else "head" if kind == "G" else "units"


def role_name(d):
    return "Senior meat inspector" if d.role == "MI" and d.senior else ROLE_NAME[d.role]


# ------------------------------------------------------------------ the register's facts about an abattoir

def _days_of(value):
    out = sorted({d for d in (value or []) if isinstance(d, int) and 0 <= d <= 6})
    return out or [1, 2, 3, 4, 5]


def basis_of(abattoirs):
    """{abattoir pk: {kind, registered, client, days, extra, peo, source}} from the register (register.AbattoirProfile, one row per
    abattoir). An abattoir the register holds nothing for: its species group, FSA client, registered capacity not known."""
    from register.models import AbattoirProfile
    abattoirs = list(abattoirs)
    profiles = {p.abattoir_id: p for p in AbattoirProfile.objects.filter(abattoir_id__in=[a.pk for a in abattoirs])}
    out = {}
    for a in abattoirs:
        p = profiles.get(a.pk)
        if p is None:
            out[a.pk] = {"kind": "P" if a.species_group == "poultry" else "R", "registered": None, "client": True,
                         "days": [1, 2, 3, 4, 5], "extra": None, "peo": None, "source": "abattoir"}
            continue
        extra = None
        if p.extra_role and p.extra_n:
            extra = SimpleNamespace(role=p.extra_role, number=p.extra_n, reference=p.extra_ref, date=p.extra_date, by=p.extra_by,
                                    reason=p.extra_reason, review=p.extra_review)
        peo = None
        if p.peo_mi is not None or p.peo_me is not None:
            peo = SimpleNamespace(inspectors=p.peo_mi or 0, examiners=p.peo_me or 0, reference=p.peo_ref)
        out[a.pk] = {"kind": p.kind if p.kind in ("R", "P", "G", "O") else "R",
                     "registered": float(p.registered_capacity) if p.registered_capacity is not None else None,
                     "client": bool(p.fsa_client), "days": _days_of(p.operating_days), "extra": extra, "peo": peo, "source": "register"}
    return out


# ------------------------------------------------------------------ the guideline

def tier_of(b, abattoir=None):
    if b["kind"] == "G":
        return "none"
    if b["registered"] is None:
        return (abattoir.tier if abattoir is not None and abattoir.tier in TIER_NAME else "none")
    e = TIERS["poultry" if b["kind"] == "P" else "redmeat"]
    reg = b["registered"]
    return "low" if reg <= e["lowMax"] else "medium" if reg <= e["mediumMax"] else "high"


def req_text(o, with_vet=False):
    p = []
    if o.get("MI"):
        p.append(f"{o['MI']} MI")
    if o.get("ME"):
        p.append(f"{o['ME']} ME")
    if o.get("PME"):
        p.append(f"{o['PME']} PME II")
    if not p:
        p.append("0")
    return " + ".join(p) + (f" · {o['vet']}" if with_vet and o.get("vet") else "")


def staffing(b, actual, extra=None, peo=None):
    """The design's staffing(a). b: basis_of(...)[pk]; actual: {MI, ME, PME, CL} DESIGNATED people on site (CL: classifiers placed);
    extra: the register's Department-required extra or None; peo: the register's PEO determination (game) or None."""
    kind = b["kind"]
    ex = "PME" if kind == "P" else "ME"
    band = None
    if kind == "G":
        base = {"MI": peo.inspectors if peo else 0, ex: peo.examiners if peo else 0, "vet": "set by the PEO", "vh": 0}
        basis = (f"PEO determination: {peo.reference}. No unit is defined for game in the texts read, so the guideline table is not "
                 "applied.") if peo else "PEO determination not yet captured."
    elif b["registered"] is None:
        base = {"MI": 0, ex: 0, "vet": "not known", "vh": 0}
        basis = "Registered capacity not on the register yet: the guideline cannot be applied."
    else:
        band = next(x for x in GUIDELINE["poultry" if kind == "P" else "redmeat"] if b["registered"] <= x["max"])
        base = {"MI": band["MI"], ex: band[ex], "vet": band["vet"], "vh": band["vh"]}
        basis = (f"Guideline baseline from REGISTERED {word(kind)} a day"
                 + (" (Table 1 applied to ostrich: FSA's reading, to confirm with the Department)" if kind == "O" else "") + ".")
    total = {"MI": base["MI"], ex: base[ex]}
    if extra is not None and extra.role in total:
        total[extra.role] += extra.number
    out = {"ex": ex, "base": base, "band": band, "basis": basis, "total": total, "extra": extra, "status": "na",
           "text": "Other assignee", "short": 0}
    if not b["client"]:
        return out
    if kind != "G" and b["registered"] is None:
        out["text"] = "Registered capacity not known"
        return out
    act = defaultdict(int, actual or {})
    mi_short = max(0, total["MI"] - act["MI"])
    all_short = max(0, (total["MI"] + total[ex]) - (act["MI"] + act[ex]))
    above = max(0, (act["MI"] + act[ex]) - (total["MI"] + total[ex]))
    ex_word = "PME Level II" if ex == "PME" else "examiner"
    need_cl = bool(band and band.get("cl") and not act["CL"])
    if mi_short > 0:
        out["status"], out["short"] = "red", all_short
        out["text"] = f"Short {mi_short} inspector{'s' if mi_short > 1 else ''}" + (
            f", {all_short - mi_short} {ex_word}" if all_short > mi_short else "")
    elif all_short > 0:
        out["status"], out["short"] = "amber", all_short
        out["text"] = f"Short {all_short} {ex_word}{'s' if all_short > 1 else ''}"
    elif need_cl:
        out["status"], out["text"] = "amber", "Dedicated classifier needed"
    else:
        out["status"] = "green"
        out["text"] = f"Meets (+{above} above)" if above else "Meets"
    return out


def vet_required_hours(b, s):
    """Required vet hours a week: h/week from the guideline, or h/day x slaughter days a week."""
    vh = s["base"].get("vh") or 0
    return (-vh * len(b["days"]), True) if vh < 0 else (vh, False)


# ------------------------------------------------------------------ the abattoirs in a caller's scope, with their staffing

def staffing_rows(abattoirs):
    """[(abattoir, basis, staffing dict, designated counts)] for the abattoirs, in a fixed number of queries."""
    from .models import Designation
    abattoirs = list(abattoirs)
    ids = [a.pk for a in abattoirs]
    basis = basis_of(abattoirs)
    counts = defaultdict(lambda: defaultdict(int))
    for d in Designation.objects.filter(abattoir_id__in=ids, on_site=True).only("abattoir_id", "role", "status"):
        if d.role == "CL" or d.status == "designated":
            counts[d.abattoir_id][d.role] += 1
    out = []
    for a in abattoirs:
        b = basis[a.pk]
        c = {k: counts[a.pk][k] for k in ("MI", "ME", "PME", "CL")}
        out.append((a, b, staffing(b, c, b["extra"], b["peo"]), c))
    return out


def day_text(d):
    return f"{d.day} {d.strftime('%b %Y')}" if d else ""


def extra_json(e):
    if e is None:
        return None
    return {"role": e.role, "n": e.number, "ref": e.reference, "date": e.date, "by": e.by, "reason": e.reason, "review": e.review}


def staffing_json(a, b, s, c):
    """One abattoir in the shared route's shape (office/designations/staffing), plus the design's own words for the other tabs."""
    band = s["band"] or {}
    return {
        "code": a.code, "name": a.name, "province": a.province, "status": s["status"],
        "required": {"MI": s["total"].get("MI", 0), "ME": s["total"].get("ME", 0), "PME": s["total"].get("PME", 0),
                     "CL": 1 if band.get("cl") else 0},
        "designated": {k: c.get(k, 0) for k in ("MI", "ME", "PME", "CL")},
        "gap": s["short"],
        # additive (the design's staffing() fields the Abattoirs and morning tabs show):
        "text": s["text"], "client": b["client"], "kind": b["kind"], "tier": tier_of(b, a),
        "registered": b["registered"], "base": {"MI": s["base"].get("MI", 0), s["ex"]: s["base"].get(s["ex"], 0), "vet": s["base"]["vet"]},
        "extra": extra_json(s["extra"]), "basis": s["basis"], "required_text": req_text(s["total"]),
        "rotation": bool(band.get("rot")), "classifier_needed": bool(band.get("cl")),
    }
