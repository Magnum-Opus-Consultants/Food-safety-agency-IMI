"""Louis, 14 Nov 2026: a site's sterilizer and hand-wash reading numbers follow the facility's OWN internal controls (its quality management
system); FSA is the regulatory control and conforms to them; "if there are deviations the frequency of the inspections can increase".

When a Morning is RECORDED (a decision, MAY or NOT) or CLOSED with fewer complete readings than the day's pinned site number (rule
short_readings, both rule copies), one deviation row is written in the SAME transaction as that decision or close; the database checks
it, chains it and makes the 'reading_deviation' alert for the regional manager (ledger/0025, alerts/0007). The app never changes the
inspection frequency or the site's number: it tells, FSA decides.

A stop is never refused (Louis, 13 Nov 2026): the row is written inside its own savepoint, so even a refusal of the deviation row by the
database could never take the stop with it (the refusal is logged).

Not built, on purpose: a reading outside the FACILITY's own limits. The system stores only the form's regulatory limits (for example
82 degrees C for a sterilizer); the facility's own limits are not stored anywhere, and no field is invented for them."""
import logging

from django.db import DatabaseError, transaction

from .models import ReadingDeviation
from .state import STATE_HOOKS

log = logging.getLogger(__name__)
NAMES = {"pre.ster": "Sterilizer", "pre.hw": "Hand-wash basin"}


def item_text(i):
    return f"{NAMES.get(i['item_key'], i['item_key'])}: {i['complete']} complete readings, the abattoir's number is {i['required']}"


def record_if_short(rec, ev, cause_table, cause_id):
    """Write the deviation for this decision or close, if the Morning has fewer complete readings than a pinned site number."""
    items = ev.get("short_readings") or []
    if not items or rec.settings_snapshot is None:
        return None
    try:
        with transaction.atomic():
            return ReadingDeviation.objects.create(record=rec, cause_table=cause_table, cause_id=cause_id, items=items)
    except DatabaseError:
        log.exception("reading deviation refused by the database (record %s, %s %s); the %s itself stands", rec.pk, cause_table, cause_id,
                      cause_table)
        return None


def deviation_state(rec, out):
    from .sync import SA
    out["deviations"] = [{"deviation_id": str(d.deviation_id), "cause": "close" if d.cause_table == "ledger_morningclose" else "decision",
                          "at": d.created_at.astimezone(SA).isoformat(timespec="seconds"), "items": d.items,
                          "text": "; ".join(item_text(i) for i in d.items)}
                         for d in ReadingDeviation.objects.filter(record=rec).order_by("created_at")]


STATE_HOOKS.append(deviation_state)
