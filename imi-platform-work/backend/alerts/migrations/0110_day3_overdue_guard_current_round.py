"""Fix batch 6, item 3 (Codex round 3, P2-2, 19 Nov 2026): the day-3 OVERDUE guard checks the CAR's CURRENT round, not only its number.
Older migrations are never edited.

alerts/0022 refused an overdue alert for a CAR that is not issued, withdrawn, closed, or not in that round. It did not check the due date or
a reply, so an alert prepared before a due-date extension (or before a counting reply) was accepted and used up the round's one alert.
From now on the guard also refuses (IMI60) unless:
  - `due_on` is the CAR's current round due date (imi_car_round_due: the latest due-date change of that round in ledger order, else the
    issue's date for round 1, else the date given by the 'not effective' check or 'returned' review that started the round; the same rule
    as ledger/car.py rounds() and _round_due());
  - that date is at least 3 calendar days before `alerted_on` (the South African date of the job's run; overdue counts from the day after
    the due date) and `days_overdue` is exactly that number of days;
  - the round has no counting reply.
The "raised, not issued" alert and the rest of the guard are word for word alerts/0022. Reverse: the alerts/0022 function.
"""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_car_round_due(nc uuid, rno int) RETURNS date LANGUAGE sql STABLE AS $$
  SELECT COALESCE(
    (SELECT d.due_on FROM ledger_ncduechange d
       LEFT JOIN ledger_ledgerevent e ON e.event_type = 'nc_due_change' AND e.ref_id = d.change_id
      WHERE d.nc_id = nc AND d.round_no = rno
      ORDER BY COALESCE(e.chain_seq, 0) DESC LIMIT 1),
    CASE WHEN rno = 1 THEN (SELECT i.due_on FROM ledger_ncissue i WHERE i.nc_id = nc)
         WHEN rno > 1 THEN (SELECT s.due FROM (
             SELECT c.new_due_on AS due, COALESCE(e.chain_seq, 0) AS seq FROM ledger_nccheck c
               LEFT JOIN ledger_ledgerevent e ON e.event_type = 'nc_check' AND e.ref_id = c.check_id
              WHERE c.nc_id = nc AND c.counts AND NOT c.effective
             UNION ALL
             SELECT v.new_due_on, COALESCE(e.chain_seq, 0) FROM ledger_ncvetcheck v
               LEFT JOIN ledger_ledgerevent e ON e.event_type = 'nc_vet_check' AND e.ref_id = v.check_id
              WHERE v.nc_id = nc AND v.counts AND NOT v.effective
             UNION ALL
             SELECT r.new_due_on, COALESCE(e.chain_seq, 0) FROM ledger_ncreview r
               LEFT JOIN ledger_ledgerevent e ON e.event_type = 'nc_review' AND e.ref_id = r.review_id
              WHERE r.nc_id = nc AND r.outcome = 'returned') s
           ORDER BY s.seq OFFSET rno - 2 LIMIT 1)
    END) $$;

CREATE OR REPLACE FUNCTION imi_guard_nc_day3_alert() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE; issued boolean; rno int; cur_due date;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  IF NOT FOUND OR n.record_id <> NEW.record_id THEN
    RAISE EXCEPTION 'a day-3 alert needs the non-conformance of this record' USING ERRCODE = 'IMI30';
  END IF;
  issued := EXISTS (SELECT 1 FROM ledger_ncissue i WHERE i.nc_id = NEW.nc_id);
  IF NOT imi_car_open_for_day3(NEW.nc_id) THEN
    RAISE EXCEPTION 'a withdrawn or closed CAR never alerts' USING ERRCODE = CASE WHEN TG_TABLE_NAME = 'alerts_ncoverduealert' THEN 'IMI60' ELSE 'IMI61' END;
  END IF;
  IF TG_TABLE_NAME = 'alerts_ncoverduealert' THEN
    IF NOT issued THEN
      RAISE EXCEPTION 'a CAR not yet issued has no round and is never overdue' USING ERRCODE = 'IMI60';
    END IF;
    rno := (to_jsonb(NEW) ->> 'round_no')::int;
    IF rno <> imi_car_current_round(NEW.nc_id) THEN
      RAISE EXCEPTION 'an overdue alert is for the current round' USING ERRCODE = 'IMI60';
    END IF;
    -- fix batch 6: the CURRENT round's due date, at least 3 South African calendar days before the alert's date, and no counting reply
    cur_due := imi_car_round_due(NEW.nc_id, rno);
    IF cur_due IS NULL OR (to_jsonb(NEW) ->> 'due_on')::date IS DISTINCT FROM cur_due THEN
      RAISE EXCEPTION 'an overdue alert carries the current due date of its round' USING ERRCODE = 'IMI60';
    END IF;
    IF (to_jsonb(NEW) ->> 'alerted_on')::date - cur_due < 3
       OR (to_jsonb(NEW) ->> 'days_overdue')::int <> (to_jsonb(NEW) ->> 'alerted_on')::date - cur_due THEN
      RAISE EXCEPTION 'an overdue alert comes on or after the 3rd overdue day of the current due date' USING ERRCODE = 'IMI60';
    END IF;
    IF EXISTS (SELECT 1 FROM ledger_ncreply r WHERE r.nc_id = NEW.nc_id AND r.round_no = rno AND r.counts) THEN
      RAISE EXCEPTION 'a round with a counting reply is not overdue' USING ERRCODE = 'IMI60';
    END IF;
  ELSIF issued THEN
    RAISE EXCEPTION 'an issued CAR is not "raised, not issued"' USING ERRCODE = 'IMI61';
  END IF;
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
"""

REVERSE = r"""
CREATE OR REPLACE FUNCTION imi_guard_nc_day3_alert() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE; issued boolean;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  IF NOT FOUND OR n.record_id <> NEW.record_id THEN
    RAISE EXCEPTION 'a day-3 alert needs the non-conformance of this record' USING ERRCODE = 'IMI30';
  END IF;
  issued := EXISTS (SELECT 1 FROM ledger_ncissue i WHERE i.nc_id = NEW.nc_id);
  IF NOT imi_car_open_for_day3(NEW.nc_id) THEN
    RAISE EXCEPTION 'a withdrawn or closed CAR never alerts' USING ERRCODE = CASE WHEN TG_TABLE_NAME = 'alerts_ncoverduealert' THEN 'IMI60' ELSE 'IMI61' END;
  END IF;
  IF TG_TABLE_NAME = 'alerts_ncoverduealert' THEN
    IF NOT issued THEN
      RAISE EXCEPTION 'a CAR not yet issued has no round and is never overdue' USING ERRCODE = 'IMI60';
    END IF;
    IF (to_jsonb(NEW) ->> 'round_no')::int <> imi_car_current_round(NEW.nc_id) THEN
      RAISE EXCEPTION 'an overdue alert is for the current round' USING ERRCODE = 'IMI60';
    END IF;
  ELSIF issued THEN
    RAISE EXCEPTION 'an issued CAR is not "raised, not issued"' USING ERRCODE = 'IMI61';
  END IF;
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
DROP FUNCTION IF EXISTS imi_car_round_due(uuid, int);
"""


class Migration(migrations.Migration):
    dependencies = [("alerts", "0101_day3_alert_reads_corrected_wording"), ("ledger", "0130_inspector_check_needs_a_reply")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
