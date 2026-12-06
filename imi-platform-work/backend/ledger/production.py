"""PRODUCTION (spec "Production build spec (29 Nov 2026)"; Louis's go-ahead 29 Nov 2026; his clickable design of 12 Nov 2026).

Every Production capture is an `entry.set` message with the payload {"item_key", "slot", "data"} (data null removes the row). The latest
message per (item_key, slot) wins, as for the Morning: each message is ONE new appended entry (part 'production'); a removal is an entry
whose value is {"cleared": true}. Nothing is overwritten or deleted.

Order of the checks (each refusal is the whole message; nothing is stored):
1. the Production lock (R13, Louis 12 Nov 2026): while the latest Morning decision is "may NOT commence" every Production entry is
   refused with instruction_active. No message type unlocks it. With no decision yet: accepted with the warning no_decision (R14);
2. NEW (spec): the day is closed (the record's close, which the phone's "Submit and close the day" sends) -> record_closed. The vet's
   lines (vet.marked and the vet's own page) are not Production entries and are never refused by this (R30);
3. the content, against the Production definition (ledger/proddef.py, data): malformed / bad_slot / bad_answer / too_many_decimals /
   reasons_required.
Flags NEVER refuse (spec): over_limit (stun-to-bleed over the regulation's maximum), below_minimum (bleeding time under regulation 75's
minimum; a species with no limit is never flagged), condemned_more_than_slaughtered (a line's whole-carcass condemnations of a species
exceed its head count). They come back in the answer (`flags`, and in `warnings`) and in the record's Production summary.
The database refuses the lock and the closed day on its own (trigger guard_entry: ledger/0005, 0022, 0160). A suspected or confirmed
prod.notifiable, and a whole-carcass condemnation whose condition is on the definition's notifiable_trigger list, raise the SAME alert as
the Morning's notifiable disease (made by the database: alerts/0002, 0120).
"""
import uuid
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from rules import morning as R

from . import proddef as P
from .decisions import lock_decision
from .models import Entry, LedgerEvent, MorningClose
from .state import STATE_HOOKS, entries_in_order, morning_evaluation
from .sync import PROBE_HOOKS, SA, Reject

# The ten Production item keys of the spec's table (the phone's design: counts, condemnations, checks, stun and bleed, detained,
# notifiable, complete). The older probe keys prod.detained_decision (replaced by vet.marked, R28), prod.confirm_count (the High tier's
# abattoir count: not built, spec scope decision 1) and prod.shift (a day record is already per shift) are no longer accepted.
PROD_KEYS = ("prod.count", "prod.carcass_condemnation", "prod.offal_condemnation", "prod.post_mortem_done", "prod.scheduled_check",
             "prod.stun_to_bleed", "prod.bleeding", "prod.detained", "prod.notifiable", "prod.complete")
PROBE_KEYS = set(PROD_KEYS)            # the name the lock tests know
ROW_MAX = 500                          # rows 1..500 (the phone takes the next free row)
LINE_SLOT_MAX = 2000                   # prod.count and prod.scheduled_check: line*100 + index, slots 1..2000 (orchestrator, 29 Nov 2026)
LINE_MAX = 19                          # so a line number is 1..19 (19*100 + index stays within 2000)
HEAD_MAX = 100_000
NUMBER_MAX = 100_000
SECONDS_MAX = 600                      # a typed or timed stun-to-bleed: 0 < seconds <= 600
BLEED_MAX = 120                        # a bleeding time: 0 < value <= 120 (minutes)
CHECK_VALUE = (Decimal(-100), Decimal(200))   # a check's reading (sterilizer, deep bone, chiller); ASSUMPTION: a generous physical range
CARCASS_NO_MAX = 40                    # as the phone's other short fields (Limits.value / lot)
REASON_MAX = 4000                      # as a non-conformance's description
DISEASE_MAX = 100                      # as the Morning's notifiable disease name
YES_NO = ("yes", "no")
STATUSES = ("none", "suspected", "confirmed")

FLAG_OVER = "over_limit"
FLAG_BELOW = "below_minimum"
FLAG_CONDEMNED = "condemned_more_than_slaughtered"


def _iso(t):
    return t.astimezone(SA).isoformat(timespec="seconds") if t else None


# ---------------- reading the stored rows ----------------
def current_rows(rec):
    """(item_key, slot) -> the Entry that counts now: the latest applied line per item and row in ledger order; a removed row is left out."""
    out = {}
    for e in entries_in_order(rec, part="production"):
        k = (e.item_key, e.slot)
        if (e.value_json or {}).get("cleared"):
            out.pop(k, None)
        else:
            out[k] = e
    return out


def _has(v, *keys):
    return isinstance(v, dict) and all(k in v for k in keys)


def _lines_of(abattoir):
    return {ln.line_no: ln for ln in abattoir.lines.all()}


# ---------------- the content checks ----------------
def _keys(data, required, optional=()):
    if not isinstance(data, dict) or not set(required) <= set(data) or set(data) - set(required) - set(optional):
        raise Reject("malformed")


def _whole(v, lo, hi):
    if isinstance(v, bool):
        raise Reject("malformed")
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if not isinstance(v, int) or not lo <= v <= hi:
        raise Reject("malformed")
    return v


def _decimal(v, low_exclusive, high, max_decimals, low_inclusive=False):
    """A JSON number with at most `max_decimals` decimals (D7: never rounded, so a reading never moves across a limit)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise Reject("malformed")
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        raise Reject("malformed")
    if not d.is_finite():
        raise Reject("malformed")
    exp = d.normalize().as_tuple().exponent
    if isinstance(exp, int) and exp < -max_decimals:
        raise Reject("too_many_decimals")
    if (d < low_exclusive if low_inclusive else d <= low_exclusive) or d > high:
        raise Reject("malformed")
    return v


def _line(data, lines):
    n = _whole(data.get("line"), 1, LINE_MAX)
    if n not in lines:
        raise Reject("bad_answer")                    # the abattoir has no such line (set-up order, line_no)
    return n


def _species(d, v):
    if not isinstance(v, str) or v not in P.species_codes(d):
        raise Reject("bad_answer")
    return v


def _choice(v, options):
    if not isinstance(v, str) or v not in options:
        raise Reject("bad_answer")
    return v


def _text(v, limit, blank_code):
    if not isinstance(v, str) or len(v) > limit:
        raise Reject("malformed")
    if not v.strip():
        raise Reject(blank_code)
    return v.strip()


def _row_slot(slot, high=ROW_MAX):
    if not isinstance(slot, int) or isinstance(slot, bool) or not 1 <= slot <= high:
        raise Reject("bad_slot")


def check_content(rec, d, key, slot, data):
    """The stored value (a dict) for one Production message, or Reject. `data` None is a removal: only the row number is checked."""
    tier = rec.abattoir.tier
    if key in ("prod.count", "prod.scheduled_check"):
        _row_slot(slot, LINE_SLOT_MAX)
    elif key in ("prod.notifiable", "prod.complete"):
        if slot != 1 or isinstance(slot, bool):
            raise Reject("bad_slot")
    elif key == "prod.post_mortem_done":
        _row_slot(slot, LINE_MAX)
    else:
        _row_slot(slot)
    if data is None:
        return None
    lines = _lines_of(rec.abattoir)
    if key == "prod.count":
        _keys(data, ("line", "species", "head"))
        line, sp = _line(data, lines), _species(d, data["species"])
        head = _whole(data["head"], 0, HEAD_MAX)
        if slot != line * 100 + P.species_index(d, sp):
            raise Reject("bad_slot")                  # one row per line and species: line*100 + the species' place in the definition
        return {"line": line, "species": sp, "head": head}
    if key in ("prod.carcass_condemnation", "prod.offal_condemnation"):
        offal = key == "prod.offal_condemnation"
        if isinstance(data, dict) and "none" in data:
            _keys(data, ("line", "species", "none"))
            if data["none"] is not True:
                raise Reject("malformed")
            return {"line": _line(data, lines), "species": _species(d, data["species"]), "none": True}
        _keys(data, ("line", "species", "item", "condition", "number") if offal else ("line", "species", "condition", "number"))
        out = {"line": _line(data, lines), "species": _species(d, data["species"])}
        if offal:
            out["item"] = _choice(data["item"], d["offal_items"])
        out["condition"] = _choice(data["condition"], d["conditions"]["items"])
        out["number"] = _whole(data["number"], 1, NUMBER_MAX)
        if not offal and out["condition"] in d.get("notifiable_trigger", []):
            out["notifiable"] = "suspected"           # set by the SERVER: the database raises the notifiable-disease alert (alerts/0120)
        return out
    if key == "prod.post_mortem_done":
        _keys(data, ("line", "answer"))
        line = _line(data, lines)
        if slot != line:
            raise Reject("bad_slot")
        return {"line": line, "answer": _choice(data["answer"], YES_NO)}
    if key == "prod.scheduled_check":
        _keys(data, ("line", "check", "ok"), ("value",))
        line = _line(data, lines)
        idx = P.check_index(d, tier, data["check"]) if isinstance(data["check"], str) else None
        if idx is None:
            raise Reject("bad_answer")                # no such check for this abattoir's tier (a Low abattoir has none)
        if slot != line * 100 + idx:
            raise Reject("bad_slot")
        value = data.get("value")
        if value is not None:
            value = _decimal(value, CHECK_VALUE[0], CHECK_VALUE[1], d["limits"]["max_decimals"], low_inclusive=True)
        return {"line": line, "check": data["check"], "ok": _choice(data["ok"], YES_NO), "value": value}
    if key == "prod.stun_to_bleed":
        _keys(data, ("species", "seconds", "source"))
        return {"species": _species(d, data["species"]),
                "seconds": _decimal(data["seconds"], 0, SECONDS_MAX, d["limits"]["max_decimals"]),
                "source": _choice(data["source"], ("timer", "typed"))}
    if key == "prod.bleeding":
        _keys(data, ("species", "value", "unit"))
        return {"species": _species(d, data["species"]),
                "value": _decimal(data["value"], 0, BLEED_MAX, d["limits"]["max_decimals"]),
                "unit": _choice(data["unit"], (d["limits"]["bleed_unit"],))}
    if key == "prod.detained":
        _keys(data, ("carcass_no", "species", "reason"))
        return {"carcass_no": _text(data["carcass_no"], CARCASS_NO_MAX, "malformed"), "species": _species(d, data["species"]),
                "reason": _text(data["reason"], REASON_MAX, "reasons_required")}
    if key == "prod.notifiable":
        _keys(data, ("status",), ("disease",))
        status = _choice(data["status"], STATUSES)
        disease = data.get("disease", "")
        if disease is None:
            disease = ""
        if not isinstance(disease, str) or len(disease) > DISEASE_MAX:
            raise Reject("malformed")
        return {"status": status, "disease": disease.strip() if status != "none" else ""}
    if key == "prod.complete":
        if data != {"done": True}:
            raise Reject("malformed")
        return {"done": True}
    raise Reject("unknown_item")


# ---------------- flags (never a refusal) ----------------
def stun_flags(d, v):
    return [FLAG_OVER] if _has(v, "seconds") and Decimal(str(v["seconds"])) > Decimal(str(d["limits"]["stun_max_seconds"])) else []


def bleed_limit(d, species):
    return (d["limits"].get("bleed_min") or {}).get(species)


def bleed_flags(d, v):
    lim = bleed_limit(d, v.get("species")) if isinstance(v, dict) else None
    return [FLAG_BELOW] if lim is not None and _has(v, "value") and Decimal(str(v["value"])) < Decimal(str(lim)) else []


def _pair_totals(rows):
    """(line, species) -> {"head": n or None, "carcass": n, "offal": n} from the current rows."""
    out = defaultdict(lambda: {"head": None, "carcass": 0, "offal": 0})
    for (key, _), e in rows.items():
        v = e.value_json or {}
        if not _has(v, "line", "species"):
            continue
        p = (v["line"], v["species"])
        if key == "prod.count" and "head" in v:
            out[p]["head"] = v["head"]
        elif key == "prod.carcass_condemnation" and not v.get("none") and "number" in v:
            out[p]["carcass"] += v["number"]
        elif key == "prod.offal_condemnation" and not v.get("none") and "number" in v:
            out[p]["offal"] += v["number"]
    return out


def condemned_over(t):
    return t["carcass"] > (t["head"] or 0)


# ---------------- the message ----------------
def probe(ctx, rec, p):
    key = p.get("item_key")
    if key not in PROBE_KEYS:
        return None
    d0 = lock_decision(rec)              # a RESOLVED stop after the close no longer locks (Louis, 14 Nov 2026; ledger/0022 holds it too)
    stale = False
    if d0 is not None:
        form, values, _ = morning_evaluation(rec)
        stale = d0.facts_hash != R.facts_hash(form, rec.abattoir.chiller_count, values)
    verdict = R.production_probe(d0.verdict if d0 else None, stale)
    if verdict["outcome"] == "rejected":
        raise Reject(verdict["reason"])
    if MorningClose.objects.filter(record=rec).exists():
        raise Reject("record_closed")    # spec 29 Nov 2026: nothing is added to Production after the day is closed (the vet's lines are not entries)
    if set(p) - {"item_key", "slot", "data"} or "data" not in p or not (p["data"] is None or isinstance(p["data"], dict)):
        raise Reject("malformed")
    d = P.definition(rec.abattoir.species_group)
    if d is None:
        raise Reject("unknown_item")     # no Production definition for this species group yet (poultry)
    slot = p.get("slot", 1)
    before = current_rows(rec) if key in ("prod.count", "prod.carcass_condemnation") else {}
    value = check_content(rec, d, key, slot, p["data"])
    e = Entry.objects.create(entry_id=uuid.uuid4(), message_id=ctx.mid, record=rec, part="production", item_key=key, slot=slot,
                             value_text=value["carcass_no"] if key == "prod.detained" and value else None,
                             value_json=value if value is not None else {"cleared": True},
                             author=ctx.person, entered_at=ctx.entered)
    seq = LedgerEvent.objects.get(record_id=rec.pk, event_type="entry", ref_id=e.entry_id).chain_seq
    flags = []
    if value is not None and key == "prod.stun_to_bleed":
        flags = stun_flags(d, value)
    elif value is not None and key == "prod.bleeding":
        flags = bleed_flags(d, value)
    elif key in ("prod.count", "prod.carcass_condemnation"):
        old = before.get((key, slot))
        pair = (value["line"], value["species"]) if _has(value, "line", "species") else (
            ((old.value_json or {}).get("line"), (old.value_json or {}).get("species")) if old is not None else None)
        if key == "prod.count" and value is None:
            sp = d["species"][slot % 100 - 1]["code"] if 1 <= slot % 100 <= len(d["species"]) else None
            pair = (slot // 100, sp)
        after = dict(before)
        if value is None:
            after.pop((key, slot), None)
        else:
            after[(key, slot)] = e
        t = _pair_totals(after).get(pair) if pair else None
        if t is not None and condemned_over(t):
            flags = [FLAG_CONDEMNED]
    return {"entry_id": str(e.entry_id), "chain_seq": seq, "warnings": verdict["warnings"] + flags, "flags": flags}


PROBE_HOOKS.append(probe)


# ---------------- the record's Production summary (record_state["production"]) ----------------
def _fmt(n):
    """The design's fmt: '1 234', '7,5'."""
    if isinstance(n, float) and not n.is_integer():
        return f"{n:,.2f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")
    return f"{int(n):,}".replace(",", " ")


def _tidy(x):
    """A sum of units to 2 places, a whole number when it is one (130, not 130.0)."""
    r = round(x, 2)
    return int(r) if float(r).is_integer() else r


def _detentions(rec, rows):
    """The current detained rows with the current vet decision of each (vet.py: the vet's own decision counts over the marked entry)."""
    if not any(key == "prod.detained" for key, _ in rows):
        return []
    from .vet import OUTCOME_LABELS, _decisions_in_order, current_decision, mark_text
    lines = list(_decisions_in_order(rec))
    out = []
    for (key, slot), e in sorted(rows.items(), key=lambda kv: kv[0][1]):
        if key != "prod.detained":
            continue
        v = e.value_json or {}
        cur = current_decision(e.entry_id, lines)
        out.append({"slot": slot, "entry_id": str(e.entry_id), "carcass_no": v.get("carcass_no") or e.value_text or "",
                    "species": v.get("species", ""), "reason": v.get("reason", ""), "detained_at": _iso(e.entered_at),
                    "decided": cur is not None, "decision": OUTCOME_LABELS.get(cur.outcome, cur.outcome) if cur else None,
                    "decision_mark": mark_text(cur) if cur else None})
    return out


def production_summary(rec, locked=None):
    """Per line and species: head, units, whole carcasses and offal condemned; the stun and bleed samples with their flags; the detained
    carcasses open or decided; the notifiable question; complete with its time; the open issues as the design's issues()."""
    d = P.definition(rec.abattoir.species_group)
    if locked is None:
        lk = lock_decision(rec)
        locked = lk is not None and lk.verdict == "not"
    if d is None:
        return {"definition": None, "state": "locked" if locked else "not_started", "started": False, "lines": [], "issues": [], "values": []}
    rows = current_rows(rec)
    tier = rec.abattoir.tier
    codes = P.species_codes(d)
    configured = sorted(rec.abattoir.lines.all(), key=lambda ln: ln.line_no)
    names = {ln.line_no: ln.name for ln in configured}
    totals = _pair_totals(rows)
    carc, offal, none_c, none_o, pm, checks = defaultdict(list), defaultdict(list), {}, {}, {}, defaultdict(dict)   # none_*: pair -> its row
    stun, bleed, notif, complete, alerts_from = [], [], None, None, []
    for (key, slot), e in sorted(rows.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        v = e.value_json or {}
        if key in ("prod.carcass_condemnation", "prod.offal_condemnation") and _has(v, "line", "species"):
            pair = (v["line"], v["species"])
            if v.get("none"):
                (none_c if key == "prod.carcass_condemnation" else none_o)[pair] = slot
            elif key == "prod.carcass_condemnation" and _has(v, "condition", "number"):
                carc[pair].append({"slot": slot, "condition": v["condition"], "number": v["number"], "notifiable": bool(v.get("notifiable"))})
                if v.get("notifiable"):
                    alerts_from.append({"line": v["line"], "species": v["species"], "condition": v["condition"], "number": v["number"]})
            elif _has(v, "item", "condition", "number"):
                offal[pair].append({"slot": slot, "item": v["item"], "condition": v["condition"], "number": v["number"]})
        elif key == "prod.post_mortem_done" and _has(v, "line", "answer"):
            pm[v["line"]] = v["answer"]
        elif key == "prod.scheduled_check" and _has(v, "line", "check", "ok"):
            checks[v["line"]][v["check"]] = {"ok": v["ok"], "value": v.get("value")}
        elif key == "prod.stun_to_bleed" and _has(v, "species", "seconds"):
            stun.append({"slot": slot, "species": v["species"], "seconds": v["seconds"], "source": v.get("source"), "flags": stun_flags(d, v)})
        elif key == "prod.bleeding" and _has(v, "species", "value"):
            bleed.append({"slot": slot, "species": v["species"], "value": v["value"], "unit": v.get("unit", d["limits"]["bleed_unit"]),
                          "limit": bleed_limit(d, v["species"]), "flags": bleed_flags(d, v)})
        elif key == "prod.notifiable" and "status" in v:
            notif = {"status": v["status"], "disease": v.get("disease", ""), "at": _iso(e.entered_at)}
        elif key == "prod.complete" and v.get("done") is True:
            complete = {"done": True, "at": _iso(e.entered_at), "by": e.author.display_name}
    used_lines = {ln for ln, _ in totals} | {ln for ln, _ in none_c} | {ln for ln, _ in none_o} | set(pm) | set(checks)
    line_nos = [ln.line_no for ln in configured] + sorted(n for n in used_lines if n not in names and isinstance(n, int))
    tier_checks = P.checks_for(d, tier)
    out_lines, issues, flags_count, any_evidence = [], [], 0, False
    for n in line_nos:
        L = names.get(n, f"Line {n}")
        cfg = next((ln.species for ln in configured if ln.line_no == n), []) or []
        with_entries = [sp for sp in codes if (n, sp) in totals or (n, sp) in none_c or (n, sp) in none_o]
        species = [sp for sp in codes if sp in cfg] + [sp for sp in cfg if sp not in codes] + [sp for sp in with_entries if sp not in cfg]
        sp_out = []
        for sp in species:
            t = totals.get((n, sp), {"head": None, "carcass": 0, "offal": 0})
            fl = [FLAG_CONDEMNED] if condemned_over(t) else []
            flags_count += len(fl)
            sp_out.append({"species": sp, "head": t["head"], "units": P.units_of(d, sp, t["head"] or 0),
                           # none_slot: the row of "No ... condemned today", so a second phone can show it and undo it (data null)
                           "carcass": {"total": t["carcass"], "none": (n, sp) in none_c, "none_slot": none_c.get((n, sp)),
                                       "rows": carc.get((n, sp), [])},
                           "offal": {"total": t["offal"], "none": (n, sp) in none_o, "none_slot": none_o.get((n, sp)),
                                     "rows": offal.get((n, sp), [])},
                           "has_entries": sp in with_entries, "flags": fl})
        line_checks = [{"check": c["id"], "name": c["name"], "when": c["when"], "unit": c["unit"],
                        "ok": checks[n].get(c["id"], {}).get("ok"), "value": checks[n].get(c["id"], {}).get("value")} for c in tier_checks]
        out_lines.append({"line": n, "name": L, "species": sp_out, "post_mortem_done": pm.get(n),
                          "checks": line_checks, "head_by_species": {s["species"]: s["head"] for s in sp_out if s["head"] is not None},
                          "units": _tidy(sum(s["units"] for s in sp_out))})
        # the design's issues(), per line (only a line with something entered is named)
        heads = sum((s["head"] or 0) for s in sp_out)
        nones = any((n, sp) in none_c or (n, sp) in none_o for sp in codes)
        evidence = (heads > 0 or nones or any(s["carcass"]["rows"] or s["offal"]["rows"] for s in sp_out) or n in pm
                    or any(c["ok"] for c in line_checks))
        if not evidence:
            continue
        any_evidence = True
        if heads == 0:
            issues.append(f"{L}: enter the slaughter count. \"None condemned today\" is already recorded." if nones else f"{L}: no slaughter count recorded.")
        for s in sp_out:
            LS, cn, hn = f"{L} · {P.species_label(s['species'])}", s["carcass"]["total"], s["head"] or 0
            if (cn > 0 or s["offal"]["total"] > 0) and hn == 0:
                issues.append(f"{LS}: condemnations recorded but no {P.species_label(s['species']).lower()} slaughtered.")
            elif cn > hn:
                issues.append(f"{LS}: more whole carcasses condemned ({_fmt(cn)}) than slaughtered ({_fmt(hn)}).")
        if tier == "low" and n not in pm:
            issues.append(f"{L}: answer the post-mortem question.")
        if tier != "low" and not all(c["ok"] for c in line_checks):
            issues.append(f"{L}: answer the checks that are due.")
    if not any_evidence:
        issues = ["Nothing recorded yet: enter the slaughter count for at least one line. (\"None condemned\" is recorded when you tap it.)"]
    flags_count += sum(len(x["flags"]) for x in stun) + sum(len(x["flags"]) for x in bleed)
    by_species = {}
    for ln in out_lines:
        for s in ln["species"]:
            b = by_species.setdefault(s["species"], {"species": s["species"], "head": 0, "units": 0, "carcass": 0, "offal": 0})
            b["head"] += s["head"] or 0
            b["carcass"] += s["carcass"]["total"]
            b["offal"] += s["offal"]["total"]
    for b in by_species.values():
        b["units"] = P.units_of(d, b["species"], b["head"])
    det = _detentions(rec, rows)
    started = bool(rows)
    state = "locked" if locked else ("done" if complete else ("in_progress" if started else "not_started"))
    raised = bool(notif and notif["status"] in ("suspected", "confirmed")) or bool(alerts_from)
    return {
        "definition": {"code": d["code"], "version_no": d["version_no"]}, "tier": tier, "state": state, "started": started,
        "lines": out_lines,
        "totals": {"by_species": [by_species[s] for s in codes if s in by_species and (by_species[s]["head"] or by_species[s]["carcass"]
                                                                                        or by_species[s]["offal"])],
                   "units": _tidy(sum(b["units"] for b in by_species.values())),
                   "carcass": sum(b["carcass"] for b in by_species.values()), "offal": sum(b["offal"] for b in by_species.values())},
        "stun_to_bleed": stun, "bleeding": bleed,
        "detained": {"open": sum(1 for x in det if not x["decided"]), "decided": sum(1 for x in det if x["decided"]), "items": det},
        "notifiable": {"answer": notif, "raised": raised, "from_condemnations": alerts_from},
        "complete": complete, "issues": issues, "flags_count": flags_count,
        "values": production_values(rows),
    }


def manager_line(p):
    """The Production state of one day as the manager's day list shows it (record_state['production'] made small)."""
    if not p or not p.get("definition"):
        return {"state": (p or {}).get("state", "not_started")}
    return {"state": p["state"], "complete_at": (p.get("complete") or {}).get("at"),
            "head_by_species": {b["species"]: b["head"] for b in p["totals"]["by_species"] if b["head"]},
            "units": p["totals"]["units"], "carcass_condemned": p["totals"]["carcass"], "offal_condemned": p["totals"]["offal"],
            "flags_count": p["flags_count"], "detained_open": p["detained"]["open"], "detained_decided": p["detained"]["decided"],
            "notifiable_raised": p["notifiable"]["raised"], "issues_count": len(p["issues"]), "issues": p["issues"][:5]}


SERVER_KEYS = ("notifiable",)           # fields the SERVER adds to a stored value; never part of the phone's data


def production_values(rows):
    """Every Production row that counts now, as the phone sent it: [{"item_key", "slot", "data"}] (latest per item_key and slot; a removed
    row is absent; the server's own marks left out), so a phone can merge another phone's rows (orchestrator, 29 Nov 2026)."""
    out = []
    for (key, slot), e in sorted(rows.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        v = e.value_json
        if isinstance(v, dict) and v:
            out.append({"item_key": key, "slot": slot, "data": {k: x for k, x in v.items() if k not in SERVER_KEYS}})
    return out


def production_state(rec, out):
    out["production"] = production_summary(rec, locked=out.get("instruction_active"))


STATE_HOOKS.append(production_state)

