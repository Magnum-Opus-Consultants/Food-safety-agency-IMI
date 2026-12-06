"""POST /api/v1/sync: the one message that carries the phone's work (design 03, sections 4 and 5).

One transaction per message. Under the per-record lock: look the message number up; the same number with the same
content returns the stored answer (duplicate: true) and changes nothing; with other content it is refused
(message_id_reused). Otherwise check permission and scope, run the rules, and store the content rows and the receipt
TOGETHER: either everything of a message is stored with its receipt, or nothing is. Triggers add the ledger line.
"""
import datetime
import hashlib
import json
import logging
import re
import uuid

from django.db import DatabaseError, IntegrityError, connection, transaction
from django.utils import timezone

from formdefs.loader import accepted_versions
from formdefs.models import FormItem
from people.models import Abattoir
from people.scope import in_scope
from rules import morning as R

from .ids import record_id as make_record_id
from .models import DailyRecord, Entry, LedgerEvent, MessageReceipt, Reading
from .state import current_values, short_state

log = logging.getLogger("imi.sync")
SA = datetime.timezone(datetime.timedelta(hours=2))      # South African time, no summer time (R17)
MAX_MESSAGES = 20
CLOCK_TOLERANCE = datetime.timedelta(minutes=5)          # ASSUMPTION (design 5.3)
CALL_KEYS = {"device_id", "device_time", "app_version", "messages"}
MSG_KEYS = {"message_id", "type", "record_id", "form_version_id", "entered_at", "base_chain_seq", "urgent", "prev_message_id", "payload"}
MSG_REQUIRED = {"message_id", "type", "record_id", "entered_at", "payload"}
UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
MAX_TEXT = 2000
SIGNATURE_TYPES = ("morning.close", "morning.resign", "nc.issue")     # each carries a finger signature (Codex round 1, finding 7; A3)

# Database refusals (custom SQLSTATEs raised by the guard triggers) and what the phone is told.
SQLSTATE_REASONS = {
    "IMI01": "refused_by_database", "IMI11": "needs_resolution", "IMI12": "instruction_active",
    "IMI13": "record_closed", "IMI15": "notifiable_cannot_be_cleared", "IMI16": "resolution_not_applicable",
    "IMI17": "not_permitted", "IMI18": "hold_not_open", "23514": "refused_by_database",
    "IMI20": "notified_time_in_future", "IMI21": "ca_not_applicable",
}


class CallError(Exception):
    def __init__(self, status, text):
        super().__init__(text)
        self.status, self.text = status, text


class Reject(Exception):
    def __init__(self, code, **extra):
        super().__init__(code)
        self.code, self.extra = code, extra


HANDLERS = {}        # type -> (permission, handler); later items add their own


def handler(mtype, permission="sync.morning"):
    def deco(fn):
        HANDLERS[mtype] = (permission, fn)
        return fn
    return deco


# ---------------- the call ----------------
def _parse_time(s):
    if not isinstance(s, str):
        raise ValueError
    t = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError
    return t


def _canonical(o):
    return json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def validate_call(data):
    if not isinstance(data, dict) or set(data) - CALL_KEYS or not {"device_id", "device_time", "messages"} <= set(data):
        raise CallError(422, "the call does not have the agreed shape")
    msgs = data["messages"]
    if not isinstance(msgs, list) or not msgs:
        raise CallError(422, "messages must be a non-empty list")
    if len(msgs) > MAX_MESSAGES:
        raise CallError(413, f"at most {MAX_MESSAGES} messages per call")
    if not isinstance(data["device_id"], str) or not UUID_RE.match(data["device_id"]):
        raise CallError(422, "device_id must be a UUID")
    try:
        _parse_time(data["device_time"])
    except (ValueError, TypeError):
        raise CallError(422, "device_time must be an ISO time with its offset")
    for m in msgs:
        if not isinstance(m, dict) or set(m) - MSG_KEYS or not MSG_REQUIRED <= set(m):
            raise CallError(422, "a message does not have the agreed shape")
        for k in ("message_id", "record_id", "form_version_id", "prev_message_id"):
            if k in m and m[k] is not None and (not isinstance(m[k], str) or not UUID_RE.match(m[k])):
                raise CallError(422, f"{k} must be a UUID")
        if not isinstance(m["type"], str) or not isinstance(m["payload"], dict):
            raise CallError(422, "type must be text and payload an object")
        try:
            _parse_time(m["entered_at"])
        except (ValueError, TypeError):
            raise CallError(422, "entered_at must be an ISO time with its offset")
        if m.get("base_chain_seq") is not None and not isinstance(m["base_chain_seq"], int):
            raise CallError(422, "base_chain_seq must be a whole number")
        size = len(_canonical(m))
        sig = m["payload"].get("signature_png") if m["type"] in SIGNATURE_TYPES else None
        if isinstance(sig, str):
            # The finger signature is judged by its own handler (too big = that ONE message rejected, signature_required).
            # Counting it here refused the WHOLE call with 413 for any real signature, and the phone then gave up on
            # every message of that call. Everything else in the message keeps the 8 000 cap.
            size -= len(sig)
        if size > 8000:
            raise CallError(413, "a message is too big")


def trusted_time(entered_at_device, skew):
    """R17 (design 5.3): within 5 minutes the phone's time is trusted; otherwise it is corrected by the measured difference
    and flagged. A time still in the future after correction is flagged."""
    flag = None
    t = entered_at_device
    if abs(skew) > CLOCK_TOLERANCE:
        t = entered_at_device + skew
        flag = "corrected"
    return t, flag


def process_call(person, device, data):
    received = timezone.now()
    skew = received - _parse_time(data["device_time"])
    out = []
    for m in data["messages"]:
        out.append(process_message(person, device, m, received, skew))
    return {"server_time": timezone.now().astimezone(SA).isoformat(timespec="seconds"), "results": out}


# ---------------- one message ----------------
def process_message(person, device, m, received, skew):
    chash = hashlib.sha256(_canonical(m).encode("utf-8")).hexdigest()
    mid = uuid.UUID(m["message_id"])
    try:
        with transaction.atomic():
            with connection.cursor() as cur:
                # The content rows are written before their receipt (the receipt carries the answer, which needs the
                # chain number). The foreign keys are checked at COMMIT: said explicitly, never left to session state.
                cur.execute("SET CONSTRAINTS ALL DEFERRED")
                for key in _locks_before_record(m):      # brief 12 rule 9: the abattoir + date lock (CAR counter) BEFORE the record's lock
                    cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [key])
                cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [str(uuid.UUID(m["record_id"]))])
            old = MessageReceipt.objects.filter(message_id=mid).first()
            if old is not None:
                return _again(old, chash, person)
            entered_dev = _parse_time(m["entered_at"])
            entered, flag = trusted_time(entered_dev, skew)
            if entered > received + CLOCK_TOLERANCE:      # the same tolerance as the trust rule (design 5.3)
                flag = "future"
            ctx = Ctx(person=person, device=device, m=m, mid=mid, received=received, entered=entered)
            try:
                with transaction.atomic():
                    result = _run(ctx)
                outcome = result.pop("_outcome", "accepted")
                reason = None
            except Reject as r:
                outcome, reason, result = "rejected", r.code, dict(r.extra)
            except DatabaseError as e:
                state = getattr(getattr(e, "__cause__", None), "sqlstate", None)
                reason = SQLSTATE_REASONS.get(state, "refused_by_database")
                outcome, result = "rejected", {}
                log.info("database refused message %s (%s): %s", mid, m["type"], state)
            # A record is attached to the receipt, and its state returned, ONLY for a person in its scope (Codex round 1, finding 3).
            # Every refusal that happens before the handler checks the scope (an unknown type, a malformed payload) used to load the
            # record named in the message whoever asked; the answer then carried another abattoir's form version and ledger number.
            rec = ctx.record or DailyRecord.objects.filter(pk=uuid.UUID(m["record_id"])).first()
            if rec is not None and (reason == "wrong_abattoir" or not in_scope(person, _permission_for(m["type"]), rec.abattoir_id)):
                rec = None      # not this person's abattoir: the answer says nothing about that record, and is not filed on it
            result.update({"message_id": str(mid), "outcome": outcome, "reason_code": reason,
                           "received_at": received.astimezone(SA).isoformat(timespec="seconds")})
            result.setdefault("warnings", [])
            if rec is not None:
                result["record_state"] = {**short_state(rec), **result.get("record_state", {})}
            MessageReceipt.objects.create(
                message_id=mid, device=device, person=person, msg_type=m["type"], record=rec, content_hash=chash,
                entered_at_device=entered_dev, clock_skew_ms=int(skew.total_seconds() * 1000), clock_flag=flag,
                outcome=outcome, reason_code=reason, result=result)
            return {**result, "duplicate": False}
    except IntegrityError:
        # two identical messages at the same instant: the second re-reads the first's answer
        old = MessageReceipt.objects.filter(message_id=mid).first()
        if old is None:
            raise
        return _again(old, chash, person)


def _locks_before_record(m):
    """Batch A, A2: an nc.raise takes the CAR counter's abattoir + date lock first, then the record's lock (always this order, so two
    raises can never wait on each other). The record is only read here (a day record never changes)."""
    if m.get("type") != "nc.raise":
        return []
    rec = DailyRecord.objects.filter(pk=uuid.UUID(m["record_id"])).values("abattoir_id", "record_date").first()
    if rec is None:
        return []
    from .car import car_lock_key
    return [car_lock_key(rec["abattoir_id"], rec["record_date"])]


def _permission_for(mtype):
    entry = HANDLERS.get(mtype)
    return entry[0] if entry else "sync.morning"


def _again(old, chash, person):
    """The stored answer of an earlier message with this number. It is returned only to the person who sent it, and only while
    that person is still in the scope of the record it concerns (Codex round 1, finding 3): the stored answer carries the record's
    state, and a message number is not a secret."""
    refused = {"message_id": str(old.message_id), "outcome": "rejected", "duplicate": False, "warnings": []}
    if old.content_hash != chash or old.person_id != person.pk:
        return {**refused, "reason_code": "message_id_reused"}
    if old.record_id is not None and not in_scope(person, _permission_for(old.msg_type), old.record.abattoir_id):
        return {**refused, "reason_code": "wrong_abattoir"}
    return {**old.result, "duplicate": True}


class Ctx:
    def __init__(self, **kw):
        self.__dict__.update(kw)
        self.record = None


def _run(ctx):
    entry = HANDLERS.get(ctx.m["type"])
    if entry is None:
        raise Reject("unknown_message_type")
    permission, fn = entry
    return fn(ctx, permission)


def _record_for(ctx, permission):
    rec = DailyRecord.objects.select_related("abattoir", "form_version").filter(pk=uuid.UUID(ctx.m["record_id"])).first()
    if rec is None:
        raise Reject("dependency_unknown")
    ctx.record = rec
    if not in_scope(ctx.person, permission, rec.abattoir_id):
        raise Reject("wrong_abattoir")
    fv = ctx.m.get("form_version_id")
    if fv is not None and uuid.UUID(fv) != rec.form_version_id:
        raise Reject("form_version_not_accepted", record_state={"form_version_id": str(rec.form_version_id)})
    return rec


def text(v, limit=MAX_TEXT):
    if v is None:
        return None
    if not isinstance(v, str) or len(v) > limit:
        raise Reject("malformed")
    return v


# ---------------- day.open ----------------
@handler("day.open")
def day_open(ctx, permission):
    p = ctx.m["payload"]
    if set(p) - {"abattoir_id", "record_date", "shift"} or not isinstance(p.get("abattoir_id"), str) or not UUID_RE.match(p["abattoir_id"]):
        raise Reject("malformed")
    try:
        date = datetime.date.fromisoformat(p.get("record_date", ""))
    except (TypeError, ValueError):
        raise Reject("malformed")
    shift = text(p.get("shift") or "Shift 1", 32)
    ab = Abattoir.objects.filter(pk=p["abattoir_id"], active=True).first()
    if ab is None or not in_scope(ctx.person, permission, ab.pk):
        raise Reject("wrong_abattoir")
    if str(make_record_id(ab.pk, date, shift)) != str(uuid.UUID(ctx.m["record_id"])):
        raise Reject("record_id_mismatch")
    if date != ctx.entered.astimezone(SA).date():
        raise Reject("wrong_date")
    if date > ctx.received.astimezone(SA).date():
        raise Reject("wrong_date")       # a day that has not come yet (by the SERVER's clock) is never opened, whatever the phone claims
    existing = DailyRecord.objects.filter(pk=uuid.UUID(ctx.m["record_id"])).first()
    if existing is not None:
        ctx.record = existing
        return {"joined": True}
    fv = ctx.m.get("form_version_id")
    ok = {str(v.pk): v for v in accepted_versions("RM-MORNING")}
    if fv is None or fv not in ok:
        raise Reject("form_version_not_accepted")
    from people.site_settings import numbers_for, snapshot_hash
    # R19: the site's numbers are PINNED now, for the whole day; with the lines that existed when the day was OPENED on the phone (its
    # trusted entered time, never later than its arrival), so a day opened with no signal keeps its number (Fable QA P2-3, 16 Nov 2026).
    # The phone's time is sent to the whole second: a line set within that same second still counts.
    opened = min(ctx.entered.replace(microsecond=0) + datetime.timedelta(seconds=1), ctx.received)
    snap = numbers_for(ab, ok[fv], on=date, set_before=opened)
    rec = DailyRecord.objects.create(record_id=uuid.UUID(ctx.m["record_id"]), abattoir=ab, record_date=date, shift=shift,
                                     form_version=ok[fv], opened_by=ctx.person, settings_snapshot=snap, settings_hash=snapshot_hash(snap))
    ctx.record = rec
    return {"joined": False}


# ---------------- entry.set ----------------
ENTRY_KEYS = {"item_key", "slot", "answer", "value", "number", "phone_result", "clear", "lot", "insp", "doa", "dip", "em", "fit",
              "status", "disease",
              # form v2 lots (addendum 08, A002 V3): accepted only for a lot item whose form version lists them (lot_fields)
              "species", "species_other", "permits", "procedures", "lk", "defects", "action",
              # Production (spec 29 Nov 2026): {"item_key", "slot", "data"}; a Morning item never takes it (ledger/production.py)
              "data"}
LOT_KEYS = ("lot", "insp", "doa", "dip", "em", "fit")
LOT_V2_LIMITS = {"species": 40, "species_other": 60, "permits": 10, "procedures": 10, "lk": 40, "defects": 1000, "action": 1000}


def _slot_ok(item, slot, rec):
    if not isinstance(slot, int) or isinstance(slot, bool) or slot < 1:
        return False
    if item.group_key == "per_chiller":
        return slot <= rec.abattoir.chiller_count
    return slot <= item.repeat_max


def _limit_for(item, rec, slot, values):
    if item.limit_variants:
        lv = item.limit_variants
        pick = values.get(f"{lv['by_item']}#{slot}")
        if not pick or pick.get("answer") not in lv["limits"]:
            return None
        from decimal import Decimal
        return Decimal(str(lv["limits"][pick["answer"]]))
    return item.limit_num


@handler("entry.set")
def entry_set(ctx, permission):
    p = ctx.m["payload"]
    if set(p) - ENTRY_KEYS or not isinstance(p.get("item_key"), str):
        raise Reject("malformed")
    rec = _record_for(ctx, permission)
    item = FormItem.objects.filter(form_version_id=rec.form_version_id, item_key=p["item_key"]).first()
    if item is None:
        return probe_or_unknown(ctx, rec, p)
    if "data" in p:
        raise Reject("malformed")                  # the Production payload shape is not a Morning answer
    slot = p.get("slot", 1)
    if not _slot_ok(item, slot, rec):
        raise Reject("bad_slot")
    e, reading = build_entry(rec, item, p, slot, ctx.person, ctx.entered, ctx.mid, ctx.m.get("base_chain_seq"))
    out = before_entry_insert(ctx, rec, item, e) or {}
    if reading is not None:
        reading.save(force_insert=True)        # first: the entry's chain fingerprint includes its reading
    e.save(force_insert=True)
    for fn in AFTER_ENTRY_HOOKS:
        out.update(fn(ctx, rec, item, e) or {})
    seq = LedgerEvent.objects.get(record_id=rec.pk, event_type="entry", ref_id=e.entry_id).chain_seq
    res = {"entry_id": str(e.entry_id), "chain_seq": seq, **out}
    if reading is not None:
        lim = reading.limit_num
        res["server_result"] = {"result": reading.result, "limit": int(lim) if lim == lim.to_integral_value() else float(lim),
                                "direction": reading.direction, "unit": reading.unit}
    if e.status == "held":
        res["_outcome"] = "held"
    return res


def build_entry(rec, item, p, slot, author, entered, message_id, base=None, via=None):
    """Validate one answer against its form item and build the entry (and its server-judged reading). Used by entry.set
    and by an approved correction, so both are checked and stored the same way. Raises Reject."""
    e = Entry(entry_id=uuid.uuid4(), message_id=message_id, record=rec, part="morning", item_key=item.item_key, slot=slot,
              author=author, entered_at=entered, base_chain_seq=base, via_correction_id=via)
    reading = None
    if p.get("clear") is True:
        e.value_json = {"cleared": True}
    elif item.kind in ("yes_no", "choice"):
        allowed = ["yes", "no"] if item.kind == "yes_no" else list(item.options or [])
        if p.get("answer") not in allowed:
            raise Reject("bad_answer")
        e.answer = p["answer"]
    elif item.kind == "reading":
        raw = text(p.get("value"), 40) or ""
        number = text(p.get("number"), 20) if item.number_required else None
        vj = {}
        if item.number_required:
            vj["number"] = (number or "").strip()
        e.value_json = vj or None
        if raw.strip() == "":
            e.value_text = ""
        else:
            canon, err = R.parse_reading(raw, R.MAX_DECIMALS)         # the capture boundary: D7's 2-decimal cap is checked HERE (Codex r2 E)
            if err:
                raise Reject(err)
            e.value_text = canon
            from decimal import Decimal
            e.value_num = Decimal(canon)
            values = current_values(rec)
            lim = _limit_for(item, rec, slot, values)
            if lim is not None and item.direction in ("max", "min"):
                res = R.judge(canon, item.direction, lim)
                pr = p.get("phone_result")
                reading = Reading(entry_id=e.entry_id, form_item=item, value_num=e.value_num, direction=item.direction, limit_num=lim,
                                  unit=item.unit, result=res, rule_version=f"v{rec.form_version.version_no}:{item.item_key}"[:32],
                                  phone_result=pr if pr in ("ok", "out") else None)
    elif item.kind == "lot":
        fields = [f for f in ((item.details or {}).get("lot_fields") or []) if f in LOT_V2_LIMITS]
        if set(p) - {"item_key", "slot"} - set(LOT_KEYS) - set(fields):
            raise Reject("malformed")                  # a field this form version's lot does not have (a v1 lot has no species)
        lot = {k: text(p.get(k), 40) or "" for k in LOT_KEYS}
        for f in fields:
            lot[f] = text(p.get(f), LOT_V2_LIMITS[f]) or ""
            if f in ("permits", "procedures") and lot[f] not in ("", "yes", "no"):
                raise Reject("bad_answer")
        e.value_json = lot
    elif item.kind == "notifiable":
        status = p.get("status")
        if status not in (item.options or []):
            raise Reject("bad_answer")
        e.value_json = {"status": status, "disease": (text(p.get("disease"), 100) or "").strip()}
    else:
        raise Reject("unknown_item")
    return e, reading


def before_entry_insert(ctx, rec, item, e):
    """Hook for later items (first change wins, item 13). Returns extra result fields or None."""
    for fn in ENTRY_HOOKS:
        r = fn(ctx, rec, item, e)
        if r:
            return r
    return None


ENTRY_HOOKS = []
AFTER_ENTRY_HOOKS = []


def probe_or_unknown(ctx, rec, p):
    """Production capture 'probe' entries arrive in item 8; until then an item not on the form is unknown."""
    for fn in PROBE_HOOKS:
        r = fn(ctx, rec, p)
        if r is not None:
            return r
    raise Reject("unknown_item")


PROBE_HOOKS = []
