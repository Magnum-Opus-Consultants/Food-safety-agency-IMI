"""The design's register rules, word for word (IMI website mock-up - DEMO COPY for Department, 6 Nov 2026: CONFIG.tiers, tierOf, regText,
LINE_TYPES, reg5LineNote). STAFFING (the guideline, required against actual, red / amber / green) is NOT worked out here: it has ONE
place, the People and designations tab's designations.staffing (shared route office/designations/staffing), which reads this register's
kind, FSA client, registered capacity, slaughter days and Department extra.

- Legal grade (rural / low / high throughput) is on the registration certificate, set by the PEO.
- Working tier (Low / Medium / High) is FSA's own (Louis, 3 Nov 2026): red meat up to 20, 21 to 150, above 150 units a day; poultry up to
  2 000, 2 001 to 100 000, above 100 000 birds a day, from the REGISTERED capacity. Game is not banded (no unit for game in the texts read).
- Required staff is the guideline baseline applied by the PEO, not a statutory number; a Department-required extra adds to it.
"""
GUIDELINE_LABEL = ('Guideline "Roles and number of registered inspectors required at abattoirs", file dated 7 Feb 2022 (as labelled by the '
                   'sender); apply with PEO')
TIERS = {"redmeat": (20, 150), "poultry": (2000, 100000)}
KIND_NAME = {"R": "Red meat", "P": "Poultry", "G": "Game", "O": "Ostrich"}
TIER_NAME = {"low": "Low", "medium": "Medium", "high": "High", "none": "Not banded"}
LEGAL_NAME = {"rural": "Rural", "low": "Low throughput", "high": "High throughput"}
REG5_NOTE = ("Red meat reg 5: a low throughput abattoir that slaughters only one species that day may slaughter up to 40 units of sheep or "
             "goats (240 head), or up to 30 units of pigs (120 porkers); on a day with more than one species the limit is 20 units. This is "
             "a legal limit on the certificate grade, not FSA's working tier; the PEO may set less.")
# the design's line types: name and species mix (the species are what the seed puts on people.SlaughterLine)
LINE_TYPES = {
    "cattle": ("Cattle line", ["Cattle", "Calves"]),
    "sheep": ("Sheep and goat line", ["Sheep", "Goats"]),
    "pig": ("Pig line", ["Pigs (porkers)"]),
    "broil1": ("Line 1", ["Broilers"]),
    "broil2": ("Line 2", ["Broilers", "Spent hens"]),
    "game": ("Game line", ["Game, category A", "Game, category B"]),
    "ostrich": ("Ostrich line", ["Ostriches"]),
}


def word(kind):
    return "birds" if kind == "P" else "head" if kind == "G" else "units"


def fmt(n):
    """1234567 -> '1 234 567' (the design's en-ZA number: a space between thousands)."""
    return f"{int(n):,}".replace(",", " ")


def tier_of(kind, reg):
    if kind == "G":
        return "none"
    if reg is None:
        return None
    lo, mid = TIERS["poultry" if kind == "P" else "redmeat"]
    return "low" if reg <= lo else "medium" if reg <= mid else "high"


def reg_text(kind, reg):
    if reg is None:
        return "not captured yet"
    if kind == "O":
        return f"{fmt(reg)} units ({fmt(reg * 2)} ostriches)"
    return f"{fmt(reg)} {word(kind)}"


def line_type(species):
    """Which of the design's line types a line is (for the reg 5 note): by its species."""
    s = {x.lower() for x in species or []}
    if s & {"sheep", "goats", "goat"}:
        return "sheep"
    if any(x.startswith("pig") for x in s):
        return "pig"
    if s & {"cattle", "calves"}:
        return "cattle"
    return ""


def reg5_line_note(lt):
    return {"sheep": "One-species day: up to 40 units of sheep or goats (40 × 6 = 240 head)",
            "pig": "One-species day: up to 30 units of pigs (30 × 4 = 120 porkers)",
            "cattle": "Up to 20 units (low throughput limit)"}.get(lt, "")


def extra_of(pr):
    if not pr.extra_role or not pr.extra_n:
        return None
    return {"role": pr.extra_role, "n": pr.extra_n, "ref": pr.extra_ref, "date": pr.extra_date, "by": pr.extra_by,
            "reason": pr.extra_reason, "review": pr.extra_review}
