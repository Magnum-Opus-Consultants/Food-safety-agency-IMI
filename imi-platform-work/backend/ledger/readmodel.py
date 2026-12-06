"""Read-model marks for the regional manager (decisions D3 and D4, 13 Nov 2026). Derived on every read from what is already
stored; NOTHING here writes a row, and no ledger row or hash is changed.

D3: a message whose entry time is more than 24 hours before it ARRIVED is "late". The entry time is the one the clock rule
(design 5.3) trusts: the phone's own time, or the phone's time corrected by the measured clock difference. The message is still
accepted; the manager is shown that it was entered long before it came.
"""
import datetime

from .manager import LEDGER_VIEW_HOOKS
from .models import (CorrectionRequest, Decision, DecisionResolution, Entry, LedgerEvent, LineRelease, MessageReceipt, MorningClose,
                     MorningResign, NonConformance)
from .state import STATE_HOOKS
from .sync import trusted_time

LATE_AFTER = datetime.timedelta(hours=24)


def late_delay(receipt):
    """None, or how long before it arrived the message was entered, when that is more than 24 hours."""
    if receipt is None or receipt.entered_at_device is None or receipt.clock_skew_ms is None or receipt.received_at is None:
        return None
    entered, _ = trusted_time(receipt.entered_at_device, datetime.timedelta(milliseconds=receipt.clock_skew_ms))
    delay = receipt.received_at - entered
    return delay if delay > LATE_AFTER else None


def late_hours(delay):
    return int(delay.total_seconds() // 3600)


def late_text(delay):
    h = late_hours(delay)
    days, hours = divmod(h, 24)
    span = (f"{days} day{'s' if days != 1 else ''}" + (f" {hours} h" if hours else "")) if days else f"{h} hours"
    return f"LATE: entered {span} before it arrived"


def record_late(rec):
    """(count, longest delay in whole hours) over the record's messages that made a ledger line or opened the day."""
    delays = [d for d in (late_delay(r) for r in MessageReceipt.objects.filter(record=rec, outcome__in=["accepted", "held"])) if d is not None]
    return len(delays), (late_hours(max(delays)) if delays else 0)


def _late_state(rec, out):
    out["late_count"], out["late_max_hours"] = record_late(rec)


STATE_HOOKS.append(_late_state)

# the table row that carries the message of each kind of ledger line (a manager's own action has no phone message)
MESSAGE_OF = {"entry": Entry, "decision": Decision, "resolution": DecisionResolution, "non_conformance": NonConformance,
              "line_release": LineRelease, "morning_close": MorningClose, "morning_resign": MorningResign, "correction_request": CorrectionRequest}


def _messages_by_seq(rec):
    """chain_seq -> the message receipt behind that ledger line (None where there is none)."""
    evs = list(LedgerEvent.objects.filter(record_id=rec.pk).order_by("chain_seq"))
    by_type = {}
    for e in evs:
        if e.event_type in MESSAGE_OF:
            by_type.setdefault(e.event_type, []).append(e.ref_id)
    message_of_ref = {}
    for t, refs in by_type.items():
        model = MESSAGE_OF[t]
        pk = model._meta.pk.name
        for ref, mid in model.objects.filter(**{f"{pk}__in": refs}).values_list(pk, "message_id"):
            message_of_ref[(t, ref)] = mid
    receipts = {r.message_id: r for r in MessageReceipt.objects.filter(message_id__in=set(message_of_ref.values()))}
    return {e.chain_seq: receipts.get(message_of_ref.get((e.event_type, e.ref_id))) for e in evs}, evs


def _late_ledger_view(rec, out):
    receipts, _ = _messages_by_seq(rec)
    for line in out["events"]:
        d = late_delay(receipts.get(line["chain_seq"]))
        line["late"] = d is not None
        line["late_hours"] = late_hours(d) if d is not None else None
        line["late_text"] = late_text(d) if d is not None else None
    out["late_count"] = sum(1 for line in out["events"] if line["late"])


LEDGER_VIEW_HOOKS.append(_late_ledger_view)


# ---------------- D4: a change made without seeing the earlier answer ----------------
UNSEEN_TEXT = "changed without seeing the earlier answer"


def unseen_changes(rec):
    """chain numbers of the ledger lines whose answer came from a phone with NO ledger number (so "first change wins" could not be
    applied) while ANOTHER person's answer to the same question was already there. A held change, a person's own change, a manager's
    action and an approved correction are never listed. Display only."""
    seq_of = dict(LedgerEvent.objects.filter(record_id=rec.pk, event_type="entry").values_list("ref_id", "chain_seq"))
    entries = sorted(Entry.objects.filter(record=rec, status="applied").select_related("message"), key=lambda e: seq_of.get(e.entry_id, 0))
    latest_author, out = {}, set()
    for e in entries:
        k = (e.item_key, e.slot)
        phone_answer = e.message.msg_type == "entry.set" and e.via_correction_id is None
        if phone_answer and e.base_chain_seq is None and k in latest_author and latest_author[k] != e.author_id:
            out.add(seq_of.get(e.entry_id))
        latest_author[k] = e.author_id
    return out


def _unseen_ledger_view(rec, out):
    flagged = unseen_changes(rec)
    for line in out["events"]:
        line["changed_unseen"] = line["chain_seq"] in flagged
        line["changed_unseen_text"] = UNSEEN_TEXT if line["changed_unseen"] else None


LEDGER_VIEW_HOOKS.append(_unseen_ledger_view)
