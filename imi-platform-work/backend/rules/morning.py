"""The Morning rules as PURE functions (design 03, section 2.4: R1 to R8, R12, R14). No database, no clock.

The phone runs the same rules in frontend/lib/rules/morning.mjs. Both pass shared/rules-vectors.json, so they cannot
drift apart (a JavaScript phone cannot import Python: this replaces the design's "one shared module", see note 05).

Inputs:
  form    the form version as data (formdefs.loader.version_as_data, or the data file itself): {"items": [...]}
  chillers  the abattoir's chiller count (slots of the per_chiller items)
  values  the CURRENT value of every answered item: {"item_key#slot": {...}}; a missing key = not answered.
          yes_no / choice {"answer": "yes"}; reading {"value": "6.5"} (plus "number" for number_required);
          lot {"lot","insp","doa","dip","em","fit"} or {"removed": true}; notifiable {"status", "disease"}.
Numbers are handled as TEXT and Decimal only, never as floats, so 7.00004 is never rounded to 7.
"""
import hashlib
import json
import re
from decimal import Decimal

# D7 (Louis, 13 Nov 2026): a reading is a whole number or has at most 2 decimals, judged on the digits exactly as typed (7.000 is three
# decimals). It was 4. This is the cap on what an inspector types; the form's limits keep their own 4 stored decimals (see _lim_text).
MAX_DECIMALS = 2
# Codex round 2, finding E (14 Nov 2026): the cap above is checked ONLY where a NEW reading is captured (ledger/sync.py, and the phone's
# input). A reading already on the ledger is read as it was accepted: with the cap of before D7 (4 decimals), in the evaluation and the
# fingerprint. Otherwise an upgrade changed the meaning of accepted records (81.999 below 82: the failure vanished, the Morning became
# incomplete and a signed decision went out of date with no change to the inspection).
STORED_MAX_DECIMALS = 4
MAX_INT_DIGITS = 15
# re.ASCII: only the digits 0 to 9, like the phone (JavaScript \d). Without it Python also took other scripts' digits
# (for example Arabic-Indic), so the server accepted a reading the phone calls "not a number" (review fix F-S4).
_NUM = re.compile(r"^-?\d+(\.\d+)?$", re.ASCII)


# ---------- R1: reading a number and judging it against its limit ----------
def parse_reading(text, max_decimals=MAX_DECIMALS):
    """-> (canonical text, None) or (None, reason). Comma or dot; the U+2212 minus and the en dash count as minus.
    `max_decimals` is judged on the typed digits (before trailing zeros are dropped); None = no cap (the form's own limits)."""
    if text is None:
        return None, "empty"
    c = str(text).strip()
    if c == "":
        return None, "empty"
    c = c.replace("−", "-").replace("–", "-")
    if c.count(",") == 1 and "." not in c:
        c = c.replace(",", ".")
    if not _NUM.match(c):
        return None, "not_a_number"
    neg = c.startswith("-")
    body = c[1:] if neg else c
    whole, _, frac = body.partition(".")
    if max_decimals is not None and len(frac) > max_decimals:
        return None, "too_many_decimals"
    whole = whole.lstrip("0") or "0"
    if len(whole) > MAX_INT_DIGITS:
        return None, "not_a_number"
    frac = frac.rstrip("0")
    out = whole + ("." + frac if frac else "")
    if neg and out != "0":
        out = "-" + out
    return out, None


def judge(value, direction, limit):
    """R1: exactly on the limit is OK. max: at or below is OK; min: at or above is OK."""
    v, lim = Decimal(str(value)), Decimal(str(limit))
    if direction == "max":
        return "ok" if v <= lim else "out"
    if direction == "min":
        return "ok" if v >= lim else "out"
    raise ValueError("direction must be max or min")


def _lim_text(d):
    s, _ = parse_reading(str(d), None)           # a limit comes from the form (stored with 4 decimals): never capped like a typed reading
    return s


# ---------- R6: an ante-mortem lot ----------
_WHOLE = re.compile(r"^\d+$", re.ASCII)


LOT_BASE = ("lot", "insp", "doa", "dip", "em", "fit")
_YES_NO = ("yes", "no")


def lot_eval(lot, item=None):
    """R6. `item` is the form's lot item; a v1 lot item (no `lot_fields`) is judged exactly as before. Form v2 (addendum 08, A002 V3)
    adds species, permits, procedures, last kill ("lk"), defects and action taken."""
    fields = list((item or {}).get("lot_fields") or [])
    if fields:
        return _lot_eval_v2(lot, item, fields)
    ks = ["insp", "doa", "dip", "em", "fit"]
    g = {k: str(lot.get(k) or "").strip() for k in ks + ["lot"]}
    if any(g[k] != "" and not _WHOLE.match(g[k]) for k in ks):
        return {"ok": False, "msg": "Whole numbers only (0 or more)."}
    if g["lot"] == "" or g["insp"] == "" or g["fit"] == "":
        return {"ok": False, "msg": "The lot, the number inspected and the number fit for slaughter are needed."}
    n = {k: int(g[k]) if g[k] != "" else 0 for k in ks}
    if n["fit"] > n["insp"]:
        return {"ok": False, "msg": "The number fit is more than the number inspected."}
    s = n["fit"] + n["doa"] + n["dip"]
    if s != n["insp"]:
        return {"ok": True, "msg": f"Check: fit {n['fit']} + dead on arrival {n['doa']} + dead in pen {n['dip']} = {s}, inspected {n['insp']}."}
    return {"ok": True, "msg": ""}


def _lot_eval_v2(lot, item, fields):
    ks = ["insp", "doa", "dip", "em", "fit"] + (["lk"] if "lk" in fields else [])
    g = {k: str(lot.get(k) or "").strip() for k in ks + ["lot"]}
    if any(g[k] != "" and not _WHOLE.match(g[k]) for k in ks):
        return {"ok": False, "msg": "Whole numbers only (0 or more)."}
    if g["lot"] == "" or g["insp"] == "" or g["fit"] == "":
        return {"ok": False, "msg": "The lot / range number, the number inspected and the number fit for slaughter are needed."}
    n = {k: int(g[k]) if g[k] != "" else 0 for k in ks}
    n.setdefault("lk", 0)
    if n["fit"] > n["insp"]:
        return {"ok": False, "msg": "The number fit is more than the number inspected."}
    if n["lk"] > n["insp"]:
        return {"ok": False, "msg": "The last kill is more than the number inspected."}
    if "species" in fields:
        sp = str(lot.get("species") or "").strip()
        opts = item.get("species_options") or []
        if sp == "" or (opts and sp not in opts):
            return {"ok": False, "msg": "Choose the species."}
        if sp == "Other" and "species_other" in fields and _blank(lot.get("species_other")):
            return {"ok": False, "msg": "Type the species."}
    for f, q in (("permits", "Permits / removal certificates present?"), ("procedures", "Ante-mortem procedures followed correctly?")):
        if f in fields and str(lot.get(f) or "") not in _YES_NO:
            return {"ok": False, "msg": f"Answer: {q}"}
    s = n["fit"] + n["doa"] + n["dip"] + n["em"] + n["lk"]
    if s != n["insp"]:
        return {"ok": True, "msg": f"Check: fit {n['fit']} + dead on arrival {n['doa']} + dead in pen {n['dip']} + emergency {n['em']}"
                                   f" + last kill {n['lk']} = {s}, inspected {n['insp']}."}
    return {"ok": True, "msg": ""}


def lot_problem(lot):
    """Form v2 (addendum 08 3.4, Louis Q1): a lot "has a problem" when procedures were not followed, any animal is dead on arrival, dead
    in pen, emergency-slaughtered or kept for the last kill, or a defect is described. Then "action taken" must be written before MAY."""
    if str(lot.get("procedures") or "") == "no":
        return True
    for k in ("doa", "dip", "em", "lk"):
        v = str(lot.get(k) or "").strip()
        if _WHOLE.match(v) and int(v) > 0:
            return True
    return not _blank(lot.get("defects"))


# ---------- helpers ----------
def _key(k, slot):
    return f"{k}#{slot}"


def _slots(values, item_key):
    out = []
    for k in values:
        base, _, s = k.rpartition("#")
        if base == item_key and s.isdigit():
            out.append(int(s))
    return sorted(out)


def _blank(v):
    return v is None or str(v).strip() == ""


def _short(label):
    return label[:-1] if label.endswith("?") else label


def _chiller_label(label, n):
    return label.replace("Chiller:", f"Chiller {n}:", 1)


def _reading_name(label):
    return label[: -len(" reading")] if label.endswith(" reading") else label


# ---------- R2 to R5: what failed and what is missing ----------
def evaluate(form, chillers, values):
    items = form["items"]
    fails, missing, am_missing, photo, problems = [], [], [], [], []
    hints, lot_findings = [], []
    short = []                                     # Louis, 14 Nov 2026: fewer complete readings than the site's pinned number (a deviation)
    settings = form.get("settings") or {}          # form v2: the day's pinned site numbers (R19, R20); None/absent = the form's own

    def hint(item):
        h = item.get("commence_hint")
        if h and h not in hints:
            hints.append(h)                          # R23: a hint never refuses anything
    by_key = {i["item_key"]: i for i in items}
    group_done = set()

    def fail(label, item, slot):
        fails.append(label)
        if item.get("photo_if_no"):
            photo.append(_key(item["item_key"], slot))

    def chiller_item(item, n):
        v = values.get(_key(item["item_key"], n))
        kind = item["kind"]
        if kind == "yes_no":
            if v is None or _blank(v.get("answer")):
                if item.get("required", True):
                    missing.append(_chiller_label(item["label"], n))
            elif v["answer"] == item.get("fail_value"):
                fl = item.get("fail_label")
                fail(f"Chiller {n} {fl}" if fl else f"{_short(_chiller_label(item['label'], n))}: No", item, n)
        elif kind == "reading":
            if v is None or _blank(v.get("value")):
                if item.get("required", True):
                    missing.append(_chiller_label(item["label"], n))
                return
            num, err = parse_reading(v["value"], STORED_MAX_DECIMALS)
            if err:
                missing.append(f"Chiller {n}: reading is not a number")
                return
            if item.get("limit_variants"):
                lv = item["limit_variants"]
                pick = values.get(_key(lv["by_item"], n))
                if pick is None or _blank(pick.get("answer")) or pick["answer"] not in lv["limits"]:
                    missing.append(f"Chiller {n}: Fresh or Frozen?")  # R2: counts only after Fresh or Frozen is picked
                    return
                lim = lv["limits"][pick["answer"]]
            else:
                lim = item["limit_num"]
            if judge(num, item["direction"], lim) == "out":
                word = "over the limit" if item["direction"] == "max" else "under the limit"
                tail = "or below" if item["direction"] == "max" else "or more"
                fail(f"Chiller {n}: product at {num} {item.get('unit', '')} is {word} ({_lim_text(lim)} {item.get('unit', '')} {tail})", item, n)
        elif kind == "choice":
            if (v is None or _blank(v.get("answer"))) and item.get("required", True):
                missing.append(_chiller_label(item["label"], n))

    for item in items:
        key, kind, section = item["item_key"], item["kind"], item["section"]
        if item.get("group_key") == "per_chiller":
            if "per_chiller" in group_done:
                continue
            group_done.add("per_chiller")
            group = [i for i in items if i.get("group_key") == "per_chiller"]
            for n in range(1, int(chillers) + 1):
                for gi in group:
                    chiller_item(gi, n)
            continue
        if key.startswith("am."):
            continue  # the ante-mortem is judged below, as a whole (R5)
        if kind == "yes_no":
            v = values.get(_key(key, 1))
            if v is None or _blank(v.get("answer")):
                if item.get("required", True):
                    missing.append(item["label"])
            elif v["answer"] == item.get("fail_value"):
                fail(f"{_short(item['label'])}: No", item, 1)
                hint(item)
        elif kind == "choice":
            v = values.get(_key(key, 1))
            if (v is None or _blank(v.get("answer"))) and item.get("required", True):
                missing.append(item["label"])
        elif kind == "reading":
            name = _reading_name(item["label"])
            done = outs = 0
            slots = _slots(values, key)
            for s in slots:
                v = values.get(_key(key, s))
                if v is None:
                    continue
                has_no, has_t = not _blank(v.get("number")), not _blank(v.get("value"))
                if item.get("number_required"):
                    if not has_no and not has_t:
                        continue
                    if not has_no or not has_t:
                        missing.append(f"{name} reading incomplete")
                        continue
                elif not has_t:
                    continue
                num, err = parse_reading(v["value"], STORED_MAX_DECIMALS)
                if err:
                    missing.append(f"{name} reading incomplete")
                    continue
                done += 1
                if judge(num, item["direction"], item["limit_num"]) == "out":
                    outs += 1
                    who = f"{name} {str(v.get('number')).strip()}" if item.get("number_required") else name
                    rel = "below" if item["direction"] == "min" else "above"
                    fail(f"{who}: {num} {item.get('unit', '')} is {rel} {_lim_text(item['limit_num'])} {item.get('unit', '')}", item, s)
            if item.get("commence_hint_when") == "all_out" and done > 0 and outs == done:
                hint(item)                           # R23: EVERY complete reading out (one low steriliser is a failed item, not this hint)
            need = int(settings.get(key, item.get("repeat_min", 1))) if item.get("required", True) else 0
            if key in settings and done < need:
                short.append({"item_key": key, "required": need, "complete": done})   # only against the SITE's number (never the form's own)
            if done < need:
                if need > 1:
                    missing.append(f"{name}: at least {need} readings ({done} so far)")
                else:
                    missing.append(item["label"])

    # R5: the ante-mortem as a whole
    am_items = [i for i in items if i["item_key"].startswith("am.")]
    yn = [i for i in am_items if i["kind"] == "yes_no"]
    if any(values.get(_key(i["item_key"], 1)) is None or _blank(values[_key(i["item_key"], 1)].get("answer")) for i in yn):
        am_missing.append(f"answer the {len(yn)} questions")
    for i in yn:
        v = values.get(_key(i["item_key"], 1))
        if v and i.get("problem_value") and v.get("answer") == i["problem_value"]:
            problems.append(_key(i["item_key"], 1))
        if v and i.get("fail_value") and v.get("answer") == i["fail_value"]:
            fail(f"Ante-mortem: {_short(i['label'])}: {v['answer'].capitalize()}", i, 1)   # only if the form says so (data)
    for li in [i for i in am_items if i["kind"] == "lot"]:
        live_s = [(s, values[_key(li["item_key"], s)]) for s in _slots(values, li["item_key"]) if not values[_key(li["item_key"], s)].get("removed")]
        live = [x for _, x in live_s]
        if len(live) < int(li.get("repeat_min", 1)) or not all(lot_eval(x, li)["ok"] for x in live):
            am_missing.append("complete the lot details")
        fields = li.get("lot_fields") or []
        for s, x in (live_s if fields else []):
            name = str(x.get("lot") or "").strip() or f"#{s}"
            if "action" in fields and lot_eval(x, li)["ok"] and lot_problem(x) and _blank(x.get("action")):
                am_missing.append(f"Lot / range {name}: write the action taken")          # Louis Q1: required before MAY
            if "permits" in fields and x.get("permits") == "no":
                lot_findings.append({"key": _key(li["item_key"], s), "text": f"Lot / range {name}: permits / removal certificates not present"})
            if "procedures" in fields and x.get("procedures") == "no":
                lot_findings.append({"key": _key(li["item_key"], s), "text": f"Lot / range {name}: ante-mortem procedures not followed correctly"})
    for ni in [i for i in am_items if i["kind"] == "notifiable"]:
        v = values.get(_key(ni["item_key"], 1))
        if v is None or _blank(v.get("status")):
            am_missing.append("answer the notifiable-disease question")
        elif v["status"] != "none" and _blank(v.get("disease")):
            am_missing.append("name the disease")

    return {"fails": fails, "missing": missing, "am_missing": am_missing, "photo_wanted": photo, "am_problems": problems,
            "hints": hints, "lot_findings": lot_findings, "short_readings": short, "complete": not missing and not am_missing}


# ---------- R7, R8: may a decision be recorded? (R10 and R11 are guarded by the database, item 7; R9, a MAY refused while a Critical holds the line, was REMOVED on 13 Nov 2026: a Critical gates nothing) ----------
def decide_check(verdict, reasons, ev):
    if verdict not in ("may", "not"):
        return "unknown_verdict"
    if verdict == "may" and not ev["complete"]:
        return "decision_incomplete"                       # R7: for MAY only. A stop is never refused for missing answers (Codex r2 D,
                                                           # Louis 13 Nov 2026: "a stop is never refused, information always flows in")
    # Louis, 14 Nov 2026 (addendum 08, Q4 "Agree remove", R24): the old rule that a failed form item marked Critical blocked MAY outright
    # is REMOVED from both rule copies. A form's `critical` flag now does nothing; a failed item is a failed item (R8 asks a reason).
    has_reasons = not _blank(reasons)
    if verdict == "not" and not has_reasons:
        return "reasons_required"                          # R8
    if verdict == "may" and ev["fails"] and not has_reasons:
        return "reasons_required"                          # R8
    return None


# ---------- R12: the fingerprint of what the decision covered ----------
def _canon_value(item, v):
    if v is None:
        return None
    kind = item["kind"]
    if kind == "reading":
        num, err = parse_reading(v.get("value"), STORED_MAX_DECIMALS)
        out = {"value": num if not err else ("!" + str(v.get("value", "")).strip())}
        if item.get("number_required"):
            out["number"] = str(v.get("number") or "").strip()
        return out
    if kind == "lot":
        if v.get("removed"):
            return {"removed": "yes"}
        return {k: str(v.get(k) or "").strip() for k in LOT_BASE + tuple(item.get("lot_fields") or ())}
    if kind == "notifiable":
        return {"status": str(v.get("status") or ""), "disease": str(v.get("disease") or "").strip()}
    return {"answer": str(v.get("answer") or "")}


def canonical_facts(form, chillers, values):
    """A canonical TEXT of everything the report shows plus what failed and what is missing. Strings only."""
    ev = evaluate(form, chillers, values)
    facts = []
    for item in form["items"]:
        key = item["item_key"]
        slots = list(range(1, int(chillers) + 1)) if item.get("group_key") == "per_chiller" else _slots(values, key) or [1]
        for s in slots:
            cv = _canon_value(item, values.get(_key(key, s)))
            if cv is not None:
                facts.append([key, str(s), cv])
    body = [ev["fails"], ev["missing"], ev["am_missing"], facts]
    if form.get("settings") is not None:      # form v2: the day's pinned numbers are part of what was decided (R12, R19); v1 days have none
        body.append({k: str(v) for k, v in form["settings"].items()})
    return json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def facts_hash(form, chillers, values):
    return hashlib.sha256(canonical_facts(form, chillers, values).encode("utf-8")).hexdigest()


def is_stale(decided_hash, form, chillers, values):
    return decided_hash is not None and decided_hash != facts_hash(form, chillers, values)


# ---------- R13 / R14: a Production capture message against the Morning decision ----------
def production_probe(latest_verdict, stale):
    """latest_verdict: None (no decision yet), 'may' or 'not'. The database refuses R13 as well (item 8)."""
    if latest_verdict == "not":
        return {"outcome": "rejected", "reason": "instruction_active", "warnings": []}
    if latest_verdict is None:
        return {"outcome": "accepted", "reason": None, "warnings": ["no_decision"]}     # R14: a warning, never a block
    return {"outcome": "accepted", "reason": None, "warnings": ["decision_out_of_date"] if stale else []}
