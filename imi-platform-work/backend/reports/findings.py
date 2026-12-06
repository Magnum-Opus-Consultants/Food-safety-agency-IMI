"""What a report can be about: findings (keyed by an OFFICIAL code, with synonyms resolving to one entry), species and measures.

A finding can come from any source. Today: the notifiable-disease answer of the Morning (`am.notifiable`, typed or picked by the
inspector) and its C015 case numbers; the ante-mortem lots; non-conformances; the Morning itself; and (Production, spec 29 Nov 2026)
the head counts (animals slaughtered per species, finding PROD) and the whole-carcass and offal condemnations by condition (measles =
Cysticercus bovis is found at post-mortem), each condition kept under its code on the list. Every source writes DayFact rows under
the finding's code, so a report reads the same way whatever the source.

The official disease and condemnation list is `shared/official-lists.json` (prepared separately; codes and synonyms). Until that file
exists, a SMALL INTERNAL STAND-IN list is used (codes start with "IMI-", clearly not official). The file is read again when it changes;
`manage.py report_worker` notices a new list and rebuilds the totals so the stored codes follow it (reports.refresh.lists_changed).
"""
import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from django.conf import settings

OFFICIAL_LISTS = Path(settings.BASE_DIR).parent / "shared" / "official-lists.json"

# ---------------- species (the form's own species options are the codes) ----------------
SPECIES = [
    {"code": "Bovine", "label": "Cattle (bovine)", "group": "red_meat",
     "synonyms": ["cattle", "bovine", "bovines", "cow", "cows", "beef", "bull", "bulls", "ox", "oxen", "calf", "calves", "heifer", "steer", "bos taurus"]},
    {"code": "Sheep", "label": "Sheep (ovine)", "group": "red_meat",
     "synonyms": ["sheep", "ovine", "lamb", "lambs", "mutton", "ewe", "ewes", "ram", "rams", "ovis aries"]},
    {"code": "Pig", "label": "Pigs (porcine)", "group": "red_meat",
     "synonyms": ["pig", "pigs", "porcine", "swine", "pork", "hog", "hogs", "sow", "sows", "boar", "boars", "sus scrofa"]},
    {"code": "Goat", "label": "Goats (caprine)", "group": "red_meat", "synonyms": ["goat", "goats", "caprine", "chevon", "capra hircus"]},
    # Production (spec 29 Nov 2026): horses are slaughtered at red meat abattoirs (the official list's species code Horse)
    {"code": "Horse", "label": "Horses (equine)", "group": "red_meat", "synonyms": ["horse", "horses", "equine", "equus caballus"]},
    {"code": "Other", "label": "Other species", "group": "red_meat", "synonyms": ["other"]},
]
SPECIES_BY_CODE = {s["code"]: s for s in SPECIES}
NO_SPECIES = ""            # a v1 lot (no species asked) and the answers that are not split by species


def norm(text):
    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


_SPECIES_KEYS = {}
for _s in SPECIES:
    for _k in [_s["code"], _s["label"], *_s["synonyms"]]:
        _SPECIES_KEYS.setdefault(norm(_k), _s["code"])
    _SPECIES_KEYS.setdefault(norm(_s["label"].split("(")[0]), _s["code"])


def species_code(text, unknown="Other"):
    """The species code for what was typed or picked: '' when nothing was given, `unknown` when it is not recognised."""
    t = norm(text)
    if not t:
        return NO_SPECIES
    if t in _SPECIES_KEYS:
        return _SPECIES_KEYS[t]
    for word in t.split():
        if word in _SPECIES_KEYS and word != "other":
            return _SPECIES_KEYS[word]
    return unknown


# ---------------- measures ----------------
# source: which DayReported kind says "this abattoir reported this" (no row = "no report", never 0)
# by_species: stored per species (else under species '')
MEASURES = {
    "notified": {"label": "Records noting it", "source": "notifiable", "by_species": False,
                 "help": "Morning records (shifts) on which the inspector noted the disease as suspected or confirmed"},
    "suspected": {"label": "Suspected", "source": "notifiable", "by_species": False, "help": "records noting it as suspected"},
    "confirmed": {"label": "Confirmed", "source": "notifiable", "by_species": False, "help": "records noting it as confirmed"},
    "case_reports": {"label": "Case reports (C015)", "source": "notifiable", "by_species": True, "help": "C015 case-number lines entered"},
    "cases": {"label": "Cases (animals)", "source": "notifiable", "by_species": True, "animals": True,
              "help": "animals with the disease, from the C015 case numbers"},
    "batch_size": {"label": "Animals in affected batches", "source": "notifiable", "by_species": True, "animals": True, "help": ""},
    "deaths": {"label": "Deaths", "source": "notifiable", "by_species": True, "animals": True, "help": ""},
    "destroyed": {"label": "Destroyed", "source": "notifiable", "by_species": True, "animals": True, "help": ""},
    "slaughtered": {"label": "Slaughtered", "source": "notifiable", "by_species": True, "animals": True, "help": ""},
    "inspected": {"label": "Animals inspected (ante-mortem)", "source": "antemortem", "by_species": True, "animals": True, "help": ""},
    "fit": {"label": "Fit for slaughter", "source": "antemortem", "by_species": True, "animals": True, "help": ""},
    "doa": {"label": "Dead on arrival", "source": "antemortem", "by_species": True, "animals": True, "help": ""},
    "dip": {"label": "Dead in pen", "source": "antemortem", "by_species": True, "animals": True, "help": ""},
    "em": {"label": "Emergency slaughter", "source": "antemortem", "by_species": True, "animals": True, "help": ""},
    "lk": {"label": "Last kill", "source": "antemortem", "by_species": True, "animals": True, "help": ""},
    "lots": {"label": "Lots recorded", "source": "antemortem", "by_species": True, "help": ""},
    "raised": {"label": "Non-conformances raised", "source": "morning", "by_species": False, "help": "withdrawn CARs are not counted"},
    "minor": {"label": "Minor", "source": "morning", "by_species": False, "help": "current level (after a correction)"},
    "major": {"label": "Major", "source": "morning", "by_species": False, "help": "current level (after a correction)"},
    "critical": {"label": "Critical", "source": "morning", "by_species": False, "help": "current level (after a correction)"},
    "opened": {"label": "Mornings recorded", "source": "morning", "by_species": False, "help": "day records (shifts) opened"},
    "not_commence": {"label": "May NOT commence", "source": "morning", "by_species": False,
                     "help": "Mornings with at least one 'may NOT commence' decision"},
    "closed": {"label": "Mornings closed", "source": "morning", "by_species": False, "help": ""},
    "preop_fails": {"label": "Pre-operational checks failed", "source": "morning", "by_species": False, "help": "failed items, current answers"},
    "am_findings": {"label": "Ante-mortem findings", "source": "morning", "by_species": False, "help": ""},
    # Production (spec 29 Nov 2026): the head counts and the condemnations, daily totals per species
    "condemned": {"label": "Whole carcasses condemned", "source": "postmortem", "by_species": True, "animals": True,
                  "help": "whole carcasses condemned for this condition (Production, post-mortem)"},
    "offal_condemned": {"label": "Offal condemned", "source": "postmortem", "by_species": True,
                        "help": "offal items (heads, livers, lungs, ...) condemned for this condition (Production, post-mortem)"},
    "head": {"label": "Animals slaughtered", "source": "postmortem", "by_species": True, "animals": True,
             "help": "head counts typed in Production, per species (calves count as cattle)"},
}
SOURCES = {
    "morning": "the Morning (day record opened)",
    "notifiable": "the notifiable-disease question answered on the Morning",
    "antemortem": "ante-mortem lots recorded",
    "postmortem": "Production recorded (head counts or condemnations)",
}
SOURCE_GROUPS = {"morning": ["red_meat"], "notifiable": ["red_meat"], "antemortem": ["red_meat"], "postmortem": ["red_meat"]}
# Schedule 8 (red meat) and Schedule 9 (poultry) are kept apart: a report holds abattoirs of ONE schedule. Every form and species the
# system records today is Schedule 8; poultry joins when its forms exist (its own species and its own reports, never added in).
SCHEDULES = {"red_meat": "Schedule 8 (red meat)", "poultry": "Schedule 9 (poultry)"}
BUILT_SOURCES = {"morning", "notifiable", "antemortem", "postmortem"}       # sources the system records today (postmortem: Production)

AM_MEASURES = ["inspected", "fit", "doa", "dip", "em", "lk", "lots"]
NC_MEASURES = ["raised", "minor", "major", "critical"]
MORNING_MEASURES = ["opened", "not_commence", "closed", "preop_fails", "am_findings"]
DISEASE_MEASURES = ["cases", "notified", "confirmed", "suspected", "case_reports", "batch_size", "deaths", "destroyed", "slaughtered"]
CONDEMN_MEASURES = ["condemned", "offal_condemned"]       # Production: a disease on the condition list (e.g. Tuberculosis) is condemned too
PROD_MEASURES = ["head"]


@dataclass
class Finding:
    code: str
    name: str
    kind: str                          # disease | condemnation | antemortem | nc | morning | unlisted
    synonyms: list = field(default_factory=list)
    species: list = field(default_factory=list)      # species codes it applies to ([] = any)
    official: bool = False
    note: str = ""

    @property
    def measures(self):
        if self.kind == "antemortem":
            return AM_MEASURES
        if self.kind == "nc":
            return NC_MEASURES
        if self.kind == "morning":
            return MORNING_MEASURES
        if self.kind == "condemnation":
            return CONDEMN_MEASURES
        if self.kind == "production":
            return PROD_MEASURES
        return DISEASE_MEASURES + CONDEMN_MEASURES

    @property
    def default_measure(self):
        return {"antemortem": "inspected", "nc": "raised", "morning": "not_commence", "condemnation": "condemned",
                "production": "head"}.get(self.kind, "cases")

    def columns(self, main):
        """The report's number columns, the chosen measure first; plus (measure, base) for a '% of inspected' column."""
        if self.kind == "antemortem":
            cols = ["inspected", "fit", "lots"] if main == "inspected" else [main, "inspected"]
        elif self.kind == "nc":
            cols = NC_MEASURES if main == "raised" else [main, "raised"]
        elif self.kind == "morning":
            cols = [main] + [m for m in MORNING_MEASURES if m != main]
        elif main in CONDEMN_MEASURES:           # Production: whole carcasses and offal, with the animals slaughtered (same species)
            cols = [main] + [m for m in CONDEMN_MEASURES if m != main] + ["head"]
            return cols, (main, "head")
        elif self.kind == "production":
            return ["head"], None
        else:
            cols = list(dict.fromkeys([main, "notified", "confirmed", "cases", "inspected"]))
        rate = (main, "inspected") if MEASURES[main].get("animals") and main != "inspected" and "inspected" in cols else None
        return cols, rate

    def as_dict(self):
        return {"code": self.code, "name": self.name, "kind": self.kind, "synonyms": self.synonyms, "species": self.species,
                "official": self.official, "note": self.note, "measures": self.measures, "default_measure": self.default_measure}


# ---------------- the built-in findings (not from a list) ----------------
BUILT_IN = [
    Finding("AM", "Ante-mortem inspection", "antemortem", ["ante mortem", "antemortem", "ante-mortem"], official=False,
            note="from the ante-mortem lots of the Morning"),
    Finding("NC", "Non-conformances (CARs)", "nc", ["non conformance", "non conformances", "car", "cars", "nc"], note="raised on the day"),
    Finding("MORNING", "The Morning (pre-operational inspection and decision)", "morning", ["morning", "pre operational", "preop"]),
    Finding("PROD", "Production: animals slaughtered", "production", ["production", "head count", "head counts", "slaughter count",
                                                                          "animals slaughtered"], note="head counts typed in Production"),
]
MEASURE_SYNONYMS = {   # a measure named as the "what": e.g. "dead on arrival" -> AM / doa
    "dead on arrival": ("AM", "doa"), "doa": ("AM", "doa"), "dead in pen": ("AM", "dip"), "emergency slaughter": ("AM", "em"),
    "last kill": ("AM", "lk"), "fit for slaughter": ("AM", "fit"), "animals inspected": ("AM", "inspected"),
    "may not commence": ("MORNING", "not_commence"), "pre operational failures": ("MORNING", "preop_fails"),
    "animals slaughtered": ("PROD", "head"), "head count": ("PROD", "head"), "slaughter count": ("PROD", "head"),
}

# ---------------- the internal stand-in list (used until shared/official-lists.json exists) ----------------
STAND_IN_NOTE = "internal stand-in until the official list arrives (not the official code)"
STAND_IN = [
    Finding("IMI-D-BRU", "Brucellosis", "disease", ["brucella", "bovine brucellosis", "contagious abortion", "brucellosis ca"],
            ["Bovine", "Sheep", "Goat", "Pig"], note=STAND_IN_NOTE),
    Finding("IMI-D-LSD", "Lumpy skin disease", "disease", ["lsd", "lumpy skin", "lumpy skin disease"], ["Bovine"], note=STAND_IN_NOTE),
    Finding("IMI-D-SF", "Swine fever", "disease", ["african swine fever", "asf", "classical swine fever", "csf", "hog cholera"], ["Pig"],
            note=STAND_IN_NOTE),
    Finding("IMI-D-TB", "Tuberculosis", "disease", ["tb", "bovine tuberculosis", "btb", "mycobacterium bovis", "m bovis"], [], note=STAND_IN_NOTE),
    Finding("IMI-D-FMD", "Foot-and-mouth disease", "disease", ["fmd", "foot and mouth", "foot and mouth disease"], [], note=STAND_IN_NOTE),
    Finding("IMI-D-ANT", "Anthrax", "disease", ["bacillus anthracis", "miltsiekte"], [], note=STAND_IN_NOTE),
    Finding("IMI-D-RVF", "Rift Valley fever", "disease", ["rvf", "rift valley"], [], note=STAND_IN_NOTE),
    Finding("IMI-D-RAB", "Rabies", "disease", ["hondsdolheid"], [], note=STAND_IN_NOTE),
    Finding("IMI-C-CBOV", "Measles (Cysticercus bovis)", "condemnation",
            ["measles", "beef measles", "cysticercus bovis", "c bovis", "bovine cysticercosis", "cysticercosis", "taenia saginata"], ["Bovine"],
            note=STAND_IN_NOTE),
    Finding("IMI-C-CCEL", "Pork measles (Cysticercus cellulosae)", "condemnation",
            ["measles", "pork measles", "cysticercus cellulosae", "c cellulosae", "porcine cysticercosis", "taenia solium"], ["Pig"],
            note=STAND_IN_NOTE),
    Finding("IMI-C-COVI", "Sheep measles (Cysticercus ovis)", "condemnation",
            ["measles", "sheep measles", "cysticercus ovis", "c ovis", "ovine cysticercosis", "taenia ovis"], ["Sheep", "Goat"],
            note=STAND_IN_NOTE),
    Finding("IMI-C-HYD", "Hydatid cysts (hydatidosis)", "condemnation", ["hydatid", "hydatids", "hydatidosis", "echinococcus", "echinococcosis"],
            [], note=STAND_IN_NOTE),
    Finding("IMI-C-FLUKE", "Liver fluke (fasciolosis)", "condemnation", ["fluke", "liver fluke", "fasciola", "fascioliasis", "fasciolosis"],
            [], note=STAND_IN_NOTE),
]

# Words an inspector types around a disease name that do not name it ("suspected lumpy skin disease in cattle"). They are set aside when
# a typed name is matched; nothing else is guessed: a name that does not match a code, a name or a synonym stays "not on the list"
# (the official list's own matching rule). A matched word never "wins" alone: before, "Swine Fever" fell through to the single
# word "fever" and became the condemnation C-FEVER.
FILLER = {"suspected", "suspect", "suspicion", "confirmed", "possible", "probable", "presumed", "case", "cases", "of", "the", "a", "an",
          "in", "on", "and", "with", "at", "lesion", "lesions", "sign", "signs", "infection", "infected", "outbreak", "positive", "found",
          "seen", "animal", "animals", "carcass", "carcasses"}
# A species word is set aside only in "in / of / from <species>" ("lumpy skin disease in cattle"); never on its own, because it can be part
# of the name ("swine fever", "bovine tuberculosis").
SPECIES_WORDS = {w for _s in SPECIES for _k in [_s["code"], *_s["synonyms"]] for w in norm(_k).split() if w != "other"}


def _without_species_phrases(words):
    out, i = [], 0
    while i < len(words):
        if words[i] in ("in", "of", "from") and i + 1 < len(words) and words[i + 1] in SPECIES_WORDS:
            i += 2
            continue
        out.append(words[i])
        i += 1
    return out

_SYN_KEYS = ("synonyms", "aliases", "also_known_as", "other_names", "alternative_names", "names", "local_names")
_SCI_KEYS = ("scientific_name", "latin_name", "agent", "cause", "pathogen")


def _as_list(v):
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return [str(x) for x in v if isinstance(x, (str, int)) and str(x).strip()]
    return [str(v)] if str(v).strip() else []


def _kind_of(node, trail):
    text = " ".join([*trail, str(node.get("kind", "")), str(node.get("type", "")), str(node.get("category", "")), str(node.get("list", ""))]).lower()
    if any(w in text for w in ("condemn", "post mortem", "post-mortem", "postmortem", "post_mortem", "pathology", "lesion")):
        return "condemnation"
    if any(w in text for w in ("notifiable", "disease", "controlled")):
        return "disease"
    return "condemnation"


def _load_official(path):
    """Every object in the file that has a code and a name becomes one finding (kind from the list it sits in). Tolerant of the file's
    exact shape, which is being prepared separately; anything it cannot read gives None (the stand-in list is used)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    out, seen = [], set()

    def walk(node, trail):
        if isinstance(node, dict):
            code = node.get("code") if node.get("code") is not None else node.get("id")
            name = node.get("name") or node.get("official_name") or node.get("label") or node.get("title")
            if isinstance(code, (str, int)) and str(code).strip() and isinstance(name, str) and name.strip():
                tt = " ".join(trail).lower()
                if "species" in tt and not any(w in tt for w in ("disease", "condemn", "notifiable", "finding", "condition")):
                    return                                  # a species list, not a finding
                c = str(code).strip()
                if c in seen:
                    return
                seen.add(c)
                syn = []
                for k in _SYN_KEYS + _SCI_KEYS:
                    syn += _as_list(node.get(k))
                sp = [species_code(s, unknown="") for s in _as_list(node.get("species"))]
                out.append(Finding(c, name.strip(), _kind_of(node, trail), syn, [s for s in sp if s], official=True,
                                   note=str(node.get("note") or "")))
                return
            for k, v in node.items():
                if not str(k).startswith("_"):
                    walk(v, trail + [str(k)])
        elif isinstance(node, list):
            for v in node:
                walk(v, trail)

    walk(data, [])
    legacy = {}
    names = ((data.get("matching") or {}).get("legacy_names") or {}) if isinstance(data, dict) else {}
    if isinstance(names, dict):
        for k, v in names.items():
            if not str(k).startswith("_") and isinstance(v, list):
                legacy[norm(k)] = [str(c) for c in v if isinstance(c, (str, int))]
    return (out, legacy) if out else None


class Registry:
    def __init__(self, entries, source, lists_hash, legacy=None):
        self.entries = list(entries)
        self.source = source                     # "official" or "stand-in"
        self.lists_hash = lists_hash
        # the official list's "legacy_names": the placeholder disease names of form versions 1 and 2 and the code(s) they belong to.
        # One code: that entry. Two or more (e.g. 'Swine Fever': African OR classical): undecided, a person must decide. None: no match.
        self.legacy = dict(legacy or {})
        self.by_code = {}
        self.by_key = {}
        for f in BUILT_IN + self.entries:
            self.by_code.setdefault(f.code, f)
            for k in [f.code, f.name, *f.synonyms]:
                n = norm(k)
                if n:
                    self.by_key.setdefault(n, [])
                    if f not in self.by_key[n]:
                        self.by_key[n].append(f)
            bare = norm(re.sub(r"\(.*?\)", " ", f.name))
            if bare and f not in self.by_key.setdefault(bare, []):
                self.by_key[bare].append(f)

    def _pick(self, cands, species, listed_only=False):
        if listed_only:
            cands = [f for f in cands if f in self.entries]
            if not cands:
                return None
        if species:
            for f in cands:
                if species in f.species:
                    return f
            for f in cands:
                if not f.species:
                    return f
        return cands[0]

    def resolve(self, text, species=None, listed_only=False):
        """One finding for a code, a name or a synonym (e.g. 'measles' -> Cysticercus bovis; with species Pig -> pork measles), or None.
        `listed_only`: only the disease / condemnation list (a disease typed on the Morning never becomes 'AM' or 'NC')."""
        if text is None:
            return None
        raw = str(text).strip()
        for c in (raw, raw.upper()):
            if c in self.by_code and (not listed_only or self.by_code[c] in self.entries):
                return self.by_code[c]
        if raw.startswith("UNLISTED:"):
            return unlisted(raw[len("UNLISTED:"):].replace("-", " "))
        if raw.startswith("UNDECIDED:"):
            key = norm(raw[len("UNDECIDED:"):].replace("-", " "))
            return undecided(key, [self.by_code[c].name for c in self.legacy.get(key, []) if c in self.by_code])
        t = norm(raw)
        if not t:
            return None
        bare = norm(re.sub(r"\(.*?\)", " ", raw))
        core = " ".join(w for w in _without_species_phrases(t.split()) if w not in FILLER)
        core_bare = " ".join(w for w in _without_species_phrases(bare.split()) if w not in FILLER)
        for key in dict.fromkeys(k for k in (t, bare, core, core_bare) if k):
            if key in self.legacy:                   # a placeholder name of form versions 1 and 2 (official list: matching.legacy_names)
                codes = [c for c in self.legacy[key] if c in self.by_code]
                if len(codes) == 1:
                    return self.by_code[codes[0]]
                if len(codes) > 1:                   # e.g. 'Swine Fever': African OR classical. Never guessed: its own line.
                    return undecided(key, [self.by_code[c].name for c in codes])
            if key in self.by_key:
                got = self._pick(self.by_key[key], species, listed_only)
                if got is not None:
                    return got
        # last: a name or synonym whose words are all in what was typed AND that holds every word typed (the filler words aside)
        typed, needed = set(t.split()), set(core.split())
        best = None
        if needed:
            for k, cands in self.by_key.items():
                kw = set(k.split())
                if needed <= kw <= typed and (best is None or len(k) > len(best[0])):
                    if not listed_only or any(f in self.entries for f in cands):
                        best = (k, cands)
        return self._pick(best[1], species, listed_only) if best else None

    def resolve_or_unlisted(self, text, species=None):
        return self.resolve(text, species, listed_only=True) or unlisted(text)

    def catalogue(self):
        return BUILT_IN + self.entries


def unlisted(text):
    """A disease typed by the inspector that is on no list: kept under its own code so it is never lost; shown as 'not on the list'."""
    n = norm(text) or "other"
    return Finding("UNLISTED:" + n.replace(" ", "-")[:60], (str(text).strip() or "Other") + " (not on the list)", "disease", [], [],
                   official=False, note="typed by the inspector; not on the official list")


def undecided(text, names):
    """A placeholder name of the old forms that belongs to more than one official entry ('Swine Fever': African or classical swine
    fever). Never guessed: it is counted on its own line, "Swine fever (type not recorded)", under one code whatever the spelling."""
    n = norm(text) or "unknown"
    return Finding("UNDECIDED:" + n.replace(" ", "-")[:60], n.capitalize() + " (type not recorded)", "disease", [], [], official=False,
                   note=("the old form name can be " + " or ".join(names) + ": the type was not recorded" if names else
                         "an old form name that belongs to more than one official entry: the type was not recorded"))


_CACHE = {"key": None, "registry": None}


def lists_file():
    return Path(getattr(settings, "IMI_OFFICIAL_LISTS", "") or OFFICIAL_LISTS)


def registry():
    """The current list (official when the file exists and can be read, else the stand-in). Re-read when the file changes."""
    p = lists_file()
    try:
        st = p.stat()
        key = (str(p), st.st_mtime_ns, st.st_size)
    except OSError:
        key = (str(p), None, None)
    if _CACHE["key"] != key or _CACHE["registry"] is None:
        got = _load_official(p) if key[1] is not None else None
        if got:
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            reg = Registry(got[0], "official", h, got[1])
        else:
            reg = Registry(STAND_IN, "stand-in", "stand-in")
        _CACHE.update(key=key, registry=reg)
    return _CACHE["registry"]


def topics(reg=None):
    """The 'what' choices of the Reports page, grouped: (group label, [{id, finding, measure, label, has_data, note}])."""
    reg = reg or registry()
    groups = []
    dis = [f for f in reg.entries if f.kind == "disease"]
    con = [f for f in reg.entries if f.kind == "condemnation"]
    off = "official list" if reg.source == "official" else "stand-in list: the official list is not loaded yet"
    if dis:
        groups.append({"label": f"Diseases, controlled and notifiable ({off})", "items": [
            {"id": f"{f.code}|cases", "finding": f.code, "measure": "cases", "label": f.name, "has_data": True, "note": f.note} for f in dis]})
    groups.append({"label": "Production (head counts)", "items": [
        {"id": "PROD|head", "finding": "PROD", "measure": "head", "label": MEASURES["head"]["label"], "has_data": True,
         "note": MEASURES["head"]["help"]}]})
    if con:
        groups.append({"label": "Condemnations, post-mortem (whole carcasses and offal, from Production)", "items": [
            {"id": f"{f.code}|condemned", "finding": f.code, "measure": "condemned", "label": f.name, "has_data": True, "note": f.note} for f in con]})
    groups.append({"label": "Ante-mortem (lots of the Morning)", "items": [
        {"id": f"AM|{m}", "finding": "AM", "measure": m, "label": MEASURES[m]["label"], "has_data": True, "note": ""} for m in AM_MEASURES]})
    groups.append({"label": "Non-conformances (CARs)", "items": [
        {"id": f"NC|{m}", "finding": "NC", "measure": m, "label": ("All raised" if m == "raised" else f"{MEASURES[m]['label']} only"),
         "has_data": True, "note": MEASURES[m]["help"]} for m in NC_MEASURES]})
    groups.append({"label": "The Morning", "items": [
        {"id": f"MORNING|{m}", "finding": "MORNING", "measure": m, "label": MEASURES[m]["label"], "has_data": True, "note": MEASURES[m]["help"]}
        for m in MORNING_MEASURES]})
    return groups
