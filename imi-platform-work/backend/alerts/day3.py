"""Batch A part 2, item A12 (design addendum 11 v2.6, 2.4; D6, N4, P2-5): the day-3 alerts, written by a small job.

Rule (2.4): "on or after the 3rd overdue (calendar, South African date) day, if not yet alerted in this round". So:
  - OVERDUE: the CAR's status is 'issued' with the flag 'overdue' (the current round has no counting reply and today's SA date is after
    that round's due date) AND it is overdue 3 days or more -> one `NcOverdueAlert` for (CAR, current round).
  - NOT ISSUED (N4): status 'raised' (no issue yet) for 3 calendar days or more after the raise -> one `NcNotIssuedAlert` per CAR.
The status, rounds and due dates come from the SAME code the phone, the manager page and the Follow-up box use (`ledger.car.car_status`),
so the job can never disagree with what the regional manager reads. Withdrawn and closed CARs are left out (and the database refuses them).

A missed night is caught up by the next run (the rule is "on or after"); a re-run, or two runs at the same moment, write nothing more:
each insert is `ON CONFLICT DO NOTHING` against the database's unique rule (one per round / one per CAR), and the database makes the alert
and its deliveries only when a row is really written (alerts/0022). Each CAR is written in its own transaction, so one refusal never
stops the others.

Fix batch 6 (Codex round 3, P2-2): the bulk read only PICKS the candidates. Each candidate is then decided again in its own transaction,
under the CAR day's advisory lock (the lock every CAR writer takes: the phone's sync, the manager's due change, review and withdrawal,
the vet), from the rows as they are NOW (outside the bulk snapshot), and written in that same transaction. A due-date extension or a
counting reply committed after the bulk read can therefore never produce a false alert or use up the round's one alert. The database
(alerts/0110) also refuses an overdue row whose due date is not the current round's, whose round has a counting reply, or whose current
due date is fewer than 3 South African calendar days before the alert's date.

NOTHING schedules this. Louis allows scheduled jobs only on his own word. It is run by hand: `sh scripts/run-django.sh run_day3_alerts`.
"""
import logging

from django.db import DatabaseError, connection, transaction
from django.utils import timezone

from ledger import car
from ledger.models import NcReview, NcWithdrawal, NonConformance
from ledger.sync import SA

from .models import DAY3

log = logging.getLogger(__name__)

OVERDUE_SQL = ("INSERT INTO alerts_ncoverduealert (row_id, nc_id, record_id, round_no, due_on, days_overdue, alerted_on, recorded_at) "
               "VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, %s, now()) ON CONFLICT (nc_id, round_no) DO NOTHING RETURNING row_id")
NOT_ISSUED_SQL = ("INSERT INTO alerts_ncnotissuedalert (row_id, nc_id, record_id, days_not_issued, alerted_on, recorded_at) "
                  "VALUES (gen_random_uuid(), %s, %s, %s, %s, now()) ON CONFLICT (nc_id) DO NOTHING RETURNING row_id")


def open_cars():
    """Every CAR that is neither withdrawn nor closed (accepted, or closed without reply)."""
    closed = NcReview.objects.filter(outcome__in=["accepted", "closed_no_reply"]).values("nc_id")
    return (NonConformance.objects.exclude(pk__in=NcWithdrawal.objects.values("nc_id")).exclude(pk__in=closed)
            .order_by("raised_at"))


def _due_alert(nc, now, today):
    """(sql, params, kind) when this CAR is due its day-3 alert by its status as read now, else None."""
    st = car.car_status(nc, now=now)
    if st["status"] == "issued" and "overdue" in st["flags"] and st["days_overdue"] >= DAY3:
        return OVERDUE_SQL, [str(nc.pk), str(nc.record_id), st["round_no"], st["due_on"], st["days_overdue"], today], "overdue"
    if st["status"] == "raised" and (st["not_issued_days"] or 0) >= DAY3:
        return NOT_ISSUED_SQL, [str(nc.pk), str(nc.record_id), st["not_issued_days"], today], "not_issued"
    return None


def _write_current(nc_id, record_id, now, today):
    """Under the CAR day's advisory lock: read the CAR again (never from the bulk snapshot), decide again, write in the SAME transaction.
    Returns the kind written ('overdue' / 'not_issued'), or None when nothing is due any more or this round / CAR already had one."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [str(record_id)])
        nc = open_cars().filter(pk=nc_id).select_related("record").first()       # withdrawn or closed meanwhile: nothing
        hit = _due_alert(nc, now, today) if nc is not None else None
        if hit is None:
            return None
        sql, params, kind = hit
        with connection.cursor() as cur:
            cur.execute(sql, params)
            return kind if cur.fetchone() is not None else None


def run_day3_alerts(now=None):
    """One pass. `now` is for the tests (the South African date is taken from it); the command uses the real time.
    Returns {"overdue": n, "not_issued": n, "refused": n, "checked": n}."""
    now = now or timezone.now()
    today = now.astimezone(SA).date()
    out = {"overdue": 0, "not_issued": 0, "refused": 0, "checked": 0}
    ncs = list(open_cars())
    with car.bulk_loaded(ncs):                # the bulk read only PICKS the candidates (fix batch 6)
        candidates = []
        for nc in ncs:
            out["checked"] += 1
            if _due_alert(nc, now, today) is not None:
                candidates.append((nc.pk, nc.record_id))
    for nc_id, record_id in candidates:
        try:
            kind = _write_current(nc_id, record_id, now, today)
            if kind:
                out[kind] += 1
        except DatabaseError as e:            # e.g. refused by the database guard: written down, never stops the others
            out["refused"] += 1
            log.warning("day-3 alert refused for CAR %s: %s", nc_id, str(e).splitlines()[0][:200])
    return out
