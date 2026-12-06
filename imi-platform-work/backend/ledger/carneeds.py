"""P3 register option C (Louis, 19 Nov 2026: "I like c please"): which CARs NEED the person looking at the register, and why.

Additive fields on every register row, for THE VIEWER (no permission, scope or rule changes):
- `bucket`: 'needs_me' | 'waiting' | 'closed';
- `needs_reasons`: short words, most urgent first (the first one is the main reason the list line shows):
    'critical_open', 'overdue', 'not_issued', 'to_review', 'check_on_site', 'new_today', 'correction_open';
- `correction_open`: the regional manager's correction (within carcorrect.CORRECTION_WINDOW_HOURS: 72 hours) is still allowed for THIS viewer, by the SAME rule the correct route uses
  (carcorrect.correction_refusal plus the route's scope check), so the screen never offers a "Correct (72 hours)" button the server refuses.

A CAR needs a person only if that person can act on it NOW, by the same permission rules as the buttons and the routes:
- 'critical_open' (also on a closed or withdrawn CAR whose Critical is still open), 'overdue', 'not_issued': the managers who follow CARs up and hold record.read for that abattoir (FOLLOW_UP_ROLES:
  assistant regional manager, regional manager, head office, IMI manager). NOT the vet: the vet holds record.read too, but has no follow-up
  action on these (the vet's own work is the check on site). INTERPRETATION, stated in the report.
- 'to_review': the CAR is awaiting the office review AND the viewer holds nc.review or nc.close_no_reply for its abattoir AND is neither the
  raiser nor the FSA-staff recipient AND, for a CAR to FSA staff, is the regional manager in scope or the IMI manager (database ledger/0041).
- 'check_on_site': the CAR (current level Major or Critical) is awaiting the check on site AND the viewer holds vet.nc_check for its abattoir
  AND is not its FSA-staff recipient (a check typed by the recipient never counts).
- 'correction_open' / 'new_today': the viewer may correct it now (above); 'new_today' when it was also raised today (South African date).
Withdrawn 'to be replaced' and not yet replaced = 'waiting' (the inspector must raise the new CAR). Closed or withdrawn otherwise = 'closed'.

Inside the register's bulk read (car.bulk_loaded) the viewer's scopes and the correction windows are read ONCE (a constant number of
questions however many CARs); outside it the same answers are worked out per CAR.
"""
from django.db import connection
from django.utils import timezone

from people.scope import abattoirs_in_scope, current_assignments

from . import car
from .sync import SA

FOLLOW_UP_ROLES = {"arm", "rm", "ho", "imi_manager"}
REASON_ORDER = ("critical_open", "overdue", "not_issued", "to_review", "check_on_site", "new_today", "correction_open")
BUCKETS = ("needs_me", "waiting", "closed")


def _ids_of_assignments(assignments):
    """The abattoir ids these assignments cover (national = every abattoir)."""
    from django.db.models import Q
    from people.models import Abattoir
    q = Q(pk__in=[])
    for a in assignments:
        if a.scope_type == "national":
            return set(Abattoir.objects.values_list("pk", flat=True))
        if a.scope_type == "province":
            q |= Q(province=a.scope_value)
        elif a.scope_type == "abattoir":
            q |= Q(code=a.scope_value)
    return set(Abattoir.objects.filter(q).values_list("pk", flat=True))


def _scope_now(viewer):
    from people.scope import roles_with

    def ids(perm):
        return set(abattoirs_in_scope(viewer, perm).values_list("pk", flat=True))
    return {
        "follow_up": _ids_of_assignments([a for a in roles_with(viewer, "record.read") if a.role_id in FOLLOW_UP_ROLES]),
        "review": ids("nc.review") | ids("nc.close_no_reply"),
        "staff_review": _ids_of_assignments([a for a in current_assignments(viewer) if a.role_id in car.STAFF_CAR_REVIEW_ROLES]),
        "correct": ids("nc.correct_24h"),
        "vet_check": ids("vet.nc_check"),
    }


def viewer_scope(viewer):
    """The viewer's abattoirs per action; once per viewer while a bulk read runs."""
    b = car._BULK.get()
    if b is not None:
        cache = b.__dict__.setdefault("needs_scope", {})
        if viewer.pk not in cache:
            cache[viewer.pk] = _scope_now(viewer)
        return cache[viewer.pk]
    return _scope_now(viewer)


def window_open(nc):
    """The regional manager's correction window (CORRECTION_WINDOW_HOURS) still runs (by the DATABASE's clock, the one its guard reads, ledger/0150). The same answer as
    carcorrect.window(nc)[2]; inside a bulk read every CAR's answer comes from ONE question."""
    b = car._bulk(nc)
    if b is None:
        from .carcorrect import window
        return bool(window(nc)[2])
    w = getattr(b, "correction_window", None)
    if w is None:
        w = {}
        with connection.cursor() as cur:
            from .carcorrect import CORRECTION_WINDOW_HOURS
            cur.execute("SELECT n.nc_id, now() < r.received_at + make_interval(hours => %s) FROM ledger_nonconformance n"
                        " JOIN ledger_messagereceipt r ON r.message_id = n.message_id WHERE n.nc_id = ANY(%s)",
                        [CORRECTION_WINDOW_HOURS, [str(i) for i in b.ids]])
            for nc_id, still in cur.fetchall():
                w[nc_id] = bool(still)
        b.correction_window = w
    return w.get(nc.pk, False)


def _own(viewer, nc):
    return nc.raised_by_id == viewer.pk or car.is_recipient(viewer, nc)


def add_needs(nc, row, viewer):
    """Adds bucket, needs_reasons and correction_open to one register row (nc: the CAR with its current wording)."""
    from .carcorrect import correction_refusal
    status = row["status"]
    flags = row.get("flags") or []
    awaiting_replacement = "awaiting_replacement" in flags
    open_ = status not in ("closed", "withdrawn")
    reasons = []
    corr = False
    # Second round (Fable P2-3, 19 Nov 2026): a Critical raised as Critical stays open until the inspector releases it, also after the CAR
    # is closed or withdrawn (ledger/0121 ends only a Critical made by a correction). Such a CAR needs the follow-up roles WHATEVER its
    # status, so it does not vanish into 'Closed' (and carviews._still_open keeps it in the default window, third round).
    if viewer is not None and not open_ and row.get("critical_open") and nc.record.abattoir_id in viewer_scope(viewer)["follow_up"]:
        reasons.append("critical_open")
    if viewer is not None and open_:
        s = viewer_scope(viewer)
        ab = nc.record.abattoir_id
        follow = ab in s["follow_up"]
        corr = ab in s["correct"] and correction_refusal(viewer, nc, status) is None
        if follow and row.get("critical_open"):
            reasons.append("critical_open")
        if follow and "overdue" in flags:
            reasons.append("overdue")
        if follow and "not_issued_reminder" in flags:
            reasons.append("not_issued")
        if status == "awaiting_review" and ab in s["review"] and not _own(viewer, nc) \
                and (not car.is_staff_car(nc) or ab in s["staff_review"]):
            reasons.append("to_review")
        if status == "awaiting_check" and ab in s["vet_check"] and nc.level in ("Major", "Critical") and not car.is_recipient(viewer, nc):
            reasons.append("check_on_site")
        if corr and nc.raised_at.astimezone(SA).date() == timezone.now().astimezone(SA).date():
            reasons.append("new_today")
        if corr:
            reasons.append("correction_open")
    row["correction_open"] = corr
    row["needs_reasons"] = reasons
    row["bucket"] = "needs_me" if reasons else ("waiting" if open_ or awaiting_replacement else "closed")


def counts(rows):
    out = {b: 0 for b in BUCKETS}
    for r in rows:
        out[r["bucket"]] += 1
    return out
