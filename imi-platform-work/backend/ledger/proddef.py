"""The Production definition (spec "Production build spec (29 Nov 2026)"): DATA, versioned, one file per species group and version in
ledger/data (`RM-PRODUCTION-v1.json` is red meat version 1). The newest version of a species group is the one served and the one every
Production entry is checked against. A new list (McAuley's official Schedule 8 list, poultry) is a NEW file with a higher version_no:
no code changes. Keys that start with "_" are notes in the file and are not served.

GET /api/v1/production/definition?species_group=red_meat  (permission form.read; phone pass or office session, like the forms)
"""
import json
import re
from pathlib import Path

from rest_framework.response import Response
from rest_framework.views import APIView

DATA_DIR = Path(__file__).resolve().parent / "data"
_FILE = re.compile(r"^[A-Z]+-PRODUCTION-v(\d+)\.json$")
_CACHE = {}


def _load_all():
    key = tuple(sorted((p.name, p.stat().st_mtime_ns) for p in DATA_DIR.glob("*-PRODUCTION-v*.json")))
    if _CACHE.get("key") != key:
        newest = {}
        for p in sorted(DATA_DIR.glob("*-PRODUCTION-v*.json")):
            m = _FILE.match(p.name)
            if not m:
                continue
            d = json.loads(p.read_text(encoding="utf-8"))
            if int(d["version_no"]) != int(m.group(1)):
                raise ValueError(f"{p.name}: version_no {d['version_no']} does not match the file name")
            g = d["species_group"]
            if g not in newest or d["version_no"] > newest[g]["version_no"]:
                newest[g] = d
        _CACHE.update(key=key, newest=newest)
    return _CACHE["newest"]


def definition(species_group="red_meat"):
    """The newest Production definition of a species group (a dict, notes left out), or None when the group has none yet."""
    d = _load_all().get(species_group)
    return None if d is None else {k: v for k, v in d.items() if not k.startswith("_")}


def summary():
    """{species_group: {"code", "version_no"}} for set-up (the phone keeps the definition offline and fetches it again when the number moves)."""
    return {g: {"code": d["code"], "version_no": d["version_no"]} for g, d in sorted(_load_all().items())}


# ---------------- small readers used by the checks, the summary, the words and the reports ----------------
def species_codes(d):
    return [s["code"] for s in d["species"]]


def species_index(d, code):
    """1-based position in the definition (the count's slot is line*100 + this)."""
    codes = species_codes(d)
    return codes.index(code) + 1 if code in codes else None


def unit_factor(d, code):
    for s in d["species"]:
        if s["code"] == code:
            return s["unit_factor"]
    return None


def units_of(d, code, head):
    """Units for a head count. The definition's factor is written to 4 places (1/6 = 0.1667): when it is the inverse of a whole number
    (1, 2, 4, 6), the head count is divided by that number so 600 sheep are exactly 100 units, never 100.02."""
    f = unit_factor(d, code)
    if f is None or not head:
        return 0
    div = round(1 / f) if f else 0
    r = round(head / div, 2) if div and abs(div * f - 1) < 0.001 else round(head * f, 2)
    return int(r) if float(r).is_integer() else r


def checks_for(d, tier):
    return list((d.get("checks") or {}).get(tier or "low") or [])


def check_index(d, tier, check_id):
    ids = [c["id"] for c in checks_for(d, tier)]
    return ids.index(check_id) + 1 if check_id in ids else None


def species_label(code):
    """'Pigs (porkers)' -> 'Pigs' (the design's spName)."""
    return str(code or "").replace(" (porkers)", "")


class ProductionDefinitionView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "form.read"

    def get(self, request):
        group = str(request.query_params.get("species_group") or "").strip()
        if not group:
            return Response({"detail": "species_group is required (red_meat)"}, status=400)
        d = definition(group)
        if d is None:
            return Response({"detail": f"no Production definition for {group[:40]} yet"}, status=404)
        return Response(d, headers={"Cache-Control": "no-store"})
