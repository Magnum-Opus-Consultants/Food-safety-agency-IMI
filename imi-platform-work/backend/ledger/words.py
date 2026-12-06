"""Every answer in plain words, made ONCE here for every office screen (Louis, document section 2A: "Everything must link: an entry is
shown in the same format wherever it is seen. If the app and the website show the same entry differently, the website is wrong").

Used by the ledger, the history of changes, the held changes, the correction requests and the inspector's notification of a decided
correction. The words follow the inspector's screens (the Flutter app's answerName/answerText, the web phone's lib/phone/words.mjs) and
Louis's report preview of 12 Nov 2026 ("Chiller 1: clean Yes · empty and ready Yes · product Fresh 6 °C", "Sterilizers: No. 1: 82 °C",
"Lot 1: inspected 12, dead on arrival 0, dead in pen 0, emergency 0, fit 12", "Notifiable disease: None"):
  - the question's own label from the form version of THAT day (hints such as "(Yes = problem)" and the "?" left out);
  - the row as the inspector sees it: "Chiller 1", "Sterilizer reading 2", a lot by its own lot / range number;
  - the value as a person reads it: Yes / No, a reading with its unit and a decimal comma (as the phone shows it), the equipment
    number as "No. 3", the lot fields with their names, the notifiable disease as None / Suspected: <disease> / Confirmed: <disease>.
Display only: nothing here is stored, hashed or chained. The technical line (item key and slot) stays in the ledger's "what"."""
import re
from decimal import Decimal

from .state import entry_value, form_data

_HINT_NOISE = re.compile(r" \((Yes = problem|McAuley's list)\)")

# Production capture "probe" entries (ledger/production.py): slice 1 has no Production form, so their names are written here.
PROBE_LABELS = {
    "prod.count": "Production count", "prod.carcass_condemnation": "Carcass condemnation", "prod.offal_condemnation": "Offal condemnation",
    "prod.post_mortem_done": "Post-mortem done", "prod.complete": "Production complete", "prod.stun_to_bleed": "Stun-to-bleed time",
    "prod.bleeding": "Bleeding time", "prod.detained": "Detained for the vet", "prod.detained_decision": "Vet decision on a detained carcass",
    "prod.notifiable": "Notifiable disease (Production)", "prod.scheduled_check": "Scheduled check", "prod.confirm_count": "Count confirmed",
    "prod.shift": "Shift",
}
ROUTE_TEXT = {"correction_approved": "correction approved", "conflict_settled": "held change settled by the regional manager"}


def items_of(record):
    """item_key -> the form item (as data) of the record's own pinned form version."""
    return {i["item_key"]: i for i in form_data(record.form_version)["items"]}


def _blank(x):
    return x is None or str(x).strip() == ""


def _cap(s):
    return s[:1].upper() + s[1:] if s else s


def _yes_no(x):
    x = "" if x is None else str(x).strip()
    return {"yes": "Yes", "no": "No"}.get(x.lower(), x or "-")


def decimal_comma(x):
    """'82.5' -> '82,5' (the phone and the app show a decimal comma); a stored Decimal without its trailing zeros (85.00 -> 85)."""
    if isinstance(x, Decimal):
        x = format(x.normalize(), "f")
    return str(x).strip().replace(".", ",")


def _options_text(opts):
    opts = [str(o) for o in opts or []]
    if len(opts) < 2:
        return None
    return ", ".join(opts[:-1]) + " or " + opts[-1]


def _clean_label(item):
    """The label as the inspector reads it: hints removed, no question mark, no list of the choices at its end."""
    s = _HINT_NOISE.sub("", str(item.get("label") or "")).strip()
    s = s[:-1].rstrip() if s.endswith("?") else s
    opts = _options_text(item.get("options"))
    if opts and item.get("kind") in ("choice", "notifiable"):
        for tail in (": " + opts, " " + opts):
            if s.lower().endswith(tail.lower()):
                s = s[: -len(tail)].rstrip()
                break
    return s


def lot_name(slot, value):
    """A lot by its own lot / range number as typed on the phone ("Lot 1128-A"); "Lot <row>" when none was typed."""
    name = str((value or {}).get("lot") or "").strip()
    if not name:
        return f"Lot {slot}"
    return name if name.lower().startswith("lot") else f"Lot {name}"


def answer_name(item, slot, item_key=None, value=None):
    """Which question and which row: "Facility clean", "Chiller 2 product temperature", "Sterilizer reading 3", "Lot 1128-A"."""
    if item is None:
        label = PROBE_LABELS.get(item_key or "", item_key or "An answer")
        return f"{label} {slot}" if slot and slot != 1 else label
    kind = item.get("kind")
    if kind == "lot":
        return lot_name(slot, value)
    label = _clean_label(item)
    if item.get("group_key") == "per_chiller":
        sub = label[len("Chiller:"):].strip() if label.lower().startswith("chiller:") else label
        return f"Chiller {slot} {sub}".strip()
    if kind == "notifiable":
        return label.split(":")[0].strip() or "Notifiable disease"
    label = label.replace(": ", ", ")
    if int(item.get("repeat_max") or 1) > 1:
        return f"{label} {slot}"
    return label


def _reading_text(item, v):
    unit = str(item.get("unit") or "").strip()
    val = v.get("value")
    reading = None if _blank(val) else (decimal_comma(val) + (f" {unit}" if unit else ""))
    if item.get("number_required") or "number" in v:
        num = v.get("number")
        no = "no number" if _blank(num) else f"No. {str(num).strip()}"
        if reading:
            return f"{no}, {reading}"
        return "empty row" if _blank(num) else f"{no}, reading not typed yet"
    return reading or "no reading"


def lot_text(item, v):
    """Louis's preview: "species Bovine, inspected 12, dead on arrival 0, dead in pen 0, emergency 0, last kill 0, fit 12, ..."."""
    if v.get("removed"):
        return "removed"
    fields = set((item or {}).get("lot_fields") or []) | set(v)
    x = lambda k: "-" if _blank(v.get(k)) else str(v.get(k)).strip()     # noqa: E731
    parts = []
    if "species" in fields:
        sp = x("species")
        if sp == "Other" and not _blank(v.get("species_other")):
            sp = f"Other ({str(v['species_other']).strip()})"
        parts.append(f"species {sp}")
    parts += [f"inspected {x('insp')}", f"dead on arrival {x('doa')}", f"dead in pen {x('dip')}", f"emergency {x('em')}"]
    if "lk" in fields:
        parts.append(f"last kill {x('lk')}")
    parts.append(f"fit {x('fit')}")
    if "permits" in fields:
        parts.append(f"permits present {_yes_no(v.get('permits'))}")
    if "procedures" in fields:
        parts.append(f"procedures followed {_yes_no(v.get('procedures'))}")
    out = [", ".join(parts)]
    if not _blank(v.get("defects")):
        out.append(f"defects: {str(v['defects']).strip()}")
    if not _blank(v.get("action")):
        out.append(f"action taken: {str(v['action']).strip()}")
    return "; ".join(out)


def notifiable_text(v):
    status = str(v.get("status") or "").strip().lower()
    if status in ("", "none"):
        return "None" if status == "none" else "-"
    disease = str(v.get("disease") or "").strip()
    return f"{_cap(status)}: {disease}" if disease else f"{_cap(status)} (disease not named yet)"


def answer_text(item, value):
    """The value alone, in words: "Yes", "No. 3, 82,5 °C", "6 °C", "Fresh", "species Bovine, inspected 12, ...", "Suspected: Anthrax".
    `value` is a stored value (state.entry_value) or a correction's proposed answer; None is a cleared answer."""
    if value is None:
        return "removed" if item is not None and item.get("kind") == "lot" else "cleared"
    if not isinstance(value, dict):
        return str(value)
    if value.get("cleared"):
        return answer_text(item, None)
    kind = (item or {}).get("kind")
    if kind == "lot" or (kind is None and "insp" in value):
        return lot_text(item, value)
    if kind == "notifiable" or (kind is None and "status" in value):
        return notifiable_text(value)
    if kind == "reading":
        return _reading_text(item, value)
    if "answer" in value:
        a = value.get("answer")
        return _yes_no(a) if kind == "yes_no" or str(a).lower() in ("yes", "no") else (_cap(str(a)) if kind is None else str(a))
    if kind is None and ("value" in value or "number" in value):
        return _reading_text({"number_required": "number" in value}, value)
    return ", ".join(f"{k} {x}" for k, x in value.items()) or "(empty)"


def answer_line(item, slot, value, item_key=None):
    """One answer as a line: "<which question and row>: <value>"."""
    return f"{answer_name(item, slot, item_key, value)}: {answer_text(item, value)}"


# ---------------- Production (spec 29 Nov 2026): every Production line in the inspector's words (the design's wording) ----------------
PROD_NAMES = {
    "prod.count": "Slaughtered", "prod.carcass_condemnation": "Whole carcasses condemned", "prod.offal_condemnation": "Offal condemned",
    "prod.post_mortem_done": "Post-mortem inspection done on all carcasses", "prod.scheduled_check": "Check",
    "prod.stun_to_bleed": "Stun-to-bleed time", "prod.bleeding": "Bleeding time", "prod.detained": "Detained for the vet",
    "prod.notifiable": "Notifiable disease (Production)", "prod.complete": "Production complete",
}


def _num_words(n):
    """The design's fmt: 1234 -> '1 234', 7.5 -> '7,5' (a decimal comma, as the phone shows it)."""
    if isinstance(n, bool) or not isinstance(n, (int, float, Decimal)):
        return str(n)
    if isinstance(n, int) or float(n).is_integer():
        return f"{int(n):,}".replace(",", " ")
    return decimal_comma(Decimal(str(n)))


def _seconds_words(x):
    """The design's fmtSec: 45.2 -> '45,20 s'."""
    return f"{float(x):.2f}".replace(".", ",") + " s"


def _line_name(n, lines):
    return (lines or {}).get(n) or f"Line {n}"


def _check_of(d, check_id):
    for tier_checks in (d.get("checks") or {}).values():
        for c in tier_checks:
            if c["id"] == check_id:
                return c
    return None


def _has_all(v, *keys):
    return isinstance(v, dict) and all(k in v for k in keys)


def production_line(entry, lines=None, d=None):
    """A Production entry in words, or None when it is an older probe line (its value is then written generically). `lines` maps the
    abattoir's line_no to its name; `d` is the Production definition (both read when not given)."""
    from . import proddef as P
    from .production import FLAG_BELOW, FLAG_OVER, bleed_flags, bleed_limit, stun_flags
    key, slot, v = entry.item_key, entry.slot, entry.value_json or {}
    label = PROD_NAMES.get(key)
    if label is None:
        return None
    if d is None or lines is None:
        ab = entry.record.abattoir
        d = d or P.definition(ab.species_group) or {}
        lines = lines if lines is not None else {ln.line_no: ln.name for ln in ab.lines.all()}
    sp = P.species_label
    removed = bool(v.get("cleared"))
    if key == "prod.count":
        if removed:
            codes = [x["code"] for x in d.get("species", [])]
            name = codes[slot % 100 - 1] if 1 <= slot % 100 <= len(codes) else f"species {slot % 100}"
            return f"{label} · {_line_name(slot // 100, lines)} · {sp(name)}: removed"
        if not _has_all(v, "line", "species", "head"):
            return None
        units = P.units_of(d, v["species"], v["head"]) if d else 0
        return f"{label} · {_line_name(v['line'], lines)} · {sp(v['species'])}: {_num_words(v['head'])} ({_num_words(units)} units)"
    if key in ("prod.carcass_condemnation", "prod.offal_condemnation"):
        offal = key == "prod.offal_condemnation"
        if removed:
            return f"{label}, row {slot}: removed"
        if not _has_all(v, "line", "species"):
            return None
        where = f"{label} · {_line_name(v['line'], lines)} · {sp(v['species'])}"
        if v.get("none"):
            return f"{where}: No offal condemned today" if offal else f"{where}: No carcasses condemned today"
        if not _has_all(v, "condition", "number"):
            return None
        n = _num_words(v["number"])
        what = f"{n} × {v.get('item')} · {v['condition']}" if offal else f"{n} × {v['condition']}"
        return f"{where}: {what}" + (" (notifiable disease: the alert is raised)" if v.get("notifiable") else "")
    if key == "prod.post_mortem_done":
        if removed:
            return f"{label} · {_line_name(slot, lines)}: removed"
        if "answer" not in v:
            return None
        return f"{label} · {_line_name(v.get('line', slot), lines)}: {_yes_no(v.get('answer'))}"
    if key == "prod.scheduled_check":
        if removed:
            return f"{label} · {_line_name(slot // 100, lines)}, check {slot % 100}: removed"
        if not _has_all(v, "line", "check", "ok"):
            return None
        c = _check_of(d, v["check"]) or {"name": v["check"], "when": "", "unit": ""}
        unit = f" {c['unit']}" if c.get("unit") else ""
        reading = "" if v.get("value") is None else f", {_num_words(v['value'])}{unit}"
        when = f" ({c['when']})" if c.get("when") else ""
        ok = "OK" if v["ok"] == "yes" else "Not OK"
        return f"{c['name']}{when} · {_line_name(v['line'], lines)}: {ok}{reading}"
    if key == "prod.stun_to_bleed":
        if removed:
            return f"{label}, sample {slot}: removed"
        if not _has_all(v, "species", "seconds"):
            return None
        lim = (d.get("limits") or {}).get("stun_max_seconds")
        verdict = f"OVER the limit of {lim} s" if FLAG_OVER in stun_flags(d, v) else "OK"
        src = {"timer": "stopwatch", "typed": "typed"}.get(v.get("source"), v.get("source") or "")
        src = f" ({src})" if src else ""
        return f"{label} · {sp(v['species'])}: {_seconds_words(v['seconds'])}{src}: {verdict}"
    if key == "prod.bleeding":
        if removed:
            return f"{label}, sample {slot}: removed"
        if not _has_all(v, "species", "value"):
            return None
        unit = v.get("unit") or (d.get("limits") or {}).get("bleed_unit", "minutes")
        lim = bleed_limit(d, v["species"])
        if lim is None:
            verdict = "no limit set"
        elif FLAG_BELOW in bleed_flags(d, v):
            verdict = f"BELOW {_num_words(lim)} {unit}: flagged"
        else:
            verdict = "OK"
        return f"{label} · {sp(v['species'])}: {_num_words(v['value'])} {unit}: {verdict}"
    if key == "prod.detained":
        if removed:
            return f"{label}, row {slot}: removed"
        if not _has_all(v, "carcass_no", "species", "reason"):
            return None
        return f"{label}: carcass {v['carcass_no']} · {sp(v['species'])}: {v['reason']}"
    if key == "prod.notifiable":
        if removed:
            return f"{label}: cleared"
        return f"{label}: {notifiable_text(v)}" if "status" in v else None
    if key == "prod.complete":
        if removed:
            return f"{label}: undone"
        return f"{label}: Yes" if v.get("done") is True else None
    return None


def entry_line(entry, items, lines=None, d=None):
    """An Entry row of the ledger in words (the held and correction marks in words too). A Production entry is written by production_line;
    an older probe line (not on the day's form) is named from PROBE_LABELS and its value written generically."""
    s = production_line(entry, lines, d) if entry.part == "production" and entry.item_key in PROD_NAMES else None
    if s is None:
        s = answer_line(items.get(entry.item_key), entry.slot, entry_value(entry), entry.item_key)
    if entry.status == "held":
        s += " [held for the regional manager]"
    if entry.via_correction_id:
        s += " [by an approved correction]"
    return s


class LedgerWords:
    """The words of one record's ledger lines, with the record's entries read once (not one query per line)."""

    def __init__(self, record):
        from . import proddef
        from .models import Entry
        self.items = items_of(record)
        self.entries = {e.entry_id: e for e in Entry.objects.filter(record=record)}
        self.lines = {ln.line_no: ln.name for ln in record.abattoir.lines.all()}       # Production: the line names (spec 29 Nov 2026)
        self.prod_def = proddef.definition(record.abattoir.species_group) or {}

    def name(self, item_key, slot, value=None):
        return answer_name(self.items.get(item_key), slot, item_key, value)

    def value(self, item_key, value):
        return answer_text(self.items.get(item_key), value)

    def line(self, event):
        """The words of a ledger line that names an answer (an entry, a corrective action, its sign-off); None for every other line,
        whose own `what` is already in words (sent once, not twice: a sentence such as a CAR's recipient flag is counted by its tests)."""
        t, ref = event.event_type, event.ref_id
        if t == "entry":
            e = self.entries.get(ref)
            return entry_line(e, self.items, self.lines, self.prod_def) if e is not None else None
        if t == "corrective_action":
            from .models import CorrectiveAction
            c = CorrectiveAction.objects.filter(pk=ref).select_related("entry").first()
            if c is None:
                return None
            v = entry_value(c.entry) if c.entry_id else None
            found = f" ({self.value(c.item_key, v)})" if v is not None else ""
            return f"corrective action for {self.name(c.item_key, c.slot, v)}{found}: {c.action} (responsible: {c.person_responsible})"
        if t == "ca_signoff":
            from .models import CaSignoff
            s = CaSignoff.objects.filter(pk=ref).select_related("ca").first()
            if s is None:
                return None
            unit = str((self.items.get(s.ca.item_key) or {}).get("unit") or "").strip()
            re_check = ""
            if s.recheck_value is not None:
                verdict = {"ok": " OK", "out": " NOT OK"}.get(s.recheck_result, "")
                re_check = f"; re-check {decimal_comma(s.recheck_value)}{(' ' + unit) if unit else ''}{verdict}"
            return f"corrective action completed, signed: {self.name(s.ca.item_key, s.ca.slot)}{re_check}"
        return None
