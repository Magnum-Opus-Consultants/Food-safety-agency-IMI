"""Who and why for the account history (design 2.9). The DATABASE writes every line (people/0114); the program only says, inside the
same transaction, who is acting and why. Without this the line says "no actor given: changed outside the program"."""
import contextlib

from django.db import connection, transaction

KEYS = ("imi.actor", "imi.reason", "imi.operator")


def _set(actor_id, reason, operator):
    with connection.cursor() as cur:
        cur.execute("SELECT set_config('imi.actor', %s, true), set_config('imi.reason', %s, true), set_config('imi.operator', %s, true)",
                    [actor_id, reason, operator])


@contextlib.contextmanager
def account_change(actor=None, reason="", operator=""):
    """Run account changes as `actor` (a Person) or as a named operator at the server's keyboard (a command), with a reason.
    The settings last only to the end of this block (cleared again even inside a longer transaction, so a later change is never
    credited to this actor)."""
    with transaction.atomic():
        _set(str(actor.pk) if actor is not None else "", (reason or "")[:500], (operator or "")[:200])
        try:
            yield
        finally:
            try:
                _set("", "", "")
            except Exception:       # the transaction failed: it is rolled back, and the settings with it
                pass


def history_of(person_id, limit=200):
    from .models import AccountEvent
    rows = AccountEvent.objects.filter(subject_id=person_id).order_by("-event_no")[:limit]
    return [{"event_no": e.event_no, "at": e.at.isoformat(), "kind": e.kind, "actor_id": str(e.actor_id) if e.actor_id else None,
             "actor_note": e.actor_note, "reason": e.reason, "detail": e.detail} for e in rows]


def verify_account_chain():
    """[] when the whole history checks; else [(event_no, problem)] for the first line that does not."""
    with connection.cursor() as cur:
        cur.execute("SELECT bad_event, problem FROM imi_verify_account_chain()")
        return cur.fetchall()
