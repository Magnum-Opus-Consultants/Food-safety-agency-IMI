"""Batch A part 2, item A12 (design addendum 11 v2.6, 2.3, 2.4, 2.6; D6, N4, P2-5; R-N7) in the database. Older migrations are never edited.

The timed job (`alerts/day3.py`, command `run_day3_alerts`) decides WHEN a CAR is due its day-3 alert (by the South African calendar
date); the database makes sure an alert row FITS the CAR and is never written twice:

`alerts_ncoverduealert` (one per CAR and round, unique) - refused (IMI60) unless: the CAR belongs to that record; it is ISSUED; it is not
withdrawn and not closed (accepted or closed without reply); `round_no` is the CURRENT round (`imi_car_current_round`, ledger/0041).
`alerts_ncnotissuedalert` (one per CAR, unique) - refused (IMI61) unless: the CAR belongs to that record, is NOT issued, not withdrawn,
not closed. Both: at least 3 days (CHECK, alerts/0021), server time, append-only, chained to the CAR's day (as every CAR follow-up line;
never part of the Morning's fingerprint, R-N6).

In the SAME transaction the database makes the alert ('car_overdue_day3' / 'car_not_issued_day3') with its deliveries through
`imi_queue_deliveries` (A11: the regional manager of the abattoir's province; an empty province = all). The alert text names the CAR
number, the abattoir, the level, the area, the recipient TYPE and the due date: never a recipient's or a corrector's name and never the
description (2.7, PR-2). It TELLS; it changes nothing (D6, R-N7: never a mail to the abattoir or the authorities, never a change of
inspection frequency). Development mail stays behind the mail helper's two locks. Reversible ONLY for the A1 upgrade test.
"""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_recipient_type_label(t text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE t WHEN 'abattoir' THEN 'abattoir' WHEN 'supplier' THEN 'supplier' WHEN 'service_provider' THEN 'service provider'
                WHEN 'fsa_staff' THEN 'FSA staff' ELSE 'abattoir' END $$;

CREATE FUNCTION imi_car_open_for_day3(nc uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT NOT EXISTS (SELECT 1 FROM ledger_ncwithdrawal w WHERE w.nc_id = nc)
     AND NOT EXISTS (SELECT 1 FROM ledger_ncreview r WHERE r.nc_id = nc AND r.outcome IN ('accepted', 'closed_no_reply')) $$;

CREATE FUNCTION imi_guard_nc_day3_alert() RETURNS trigger LANGUAGE plpgsql AS $$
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

CREATE FUNCTION imi_make_car_alert(t text, rec uuid, ctable text, cid uuid, s text) RETURNS void LANGUAGE plpgsql AS $$
DECLARE ab uuid; aid uuid := gen_random_uuid();
BEGIN
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = rec;
  INSERT INTO alerts_alert (alert_id, alert_type, record_id, abattoir_id, cause_table, cause_id, joined_to_id, disease, summary, created_at)
  VALUES (aid, t, rec, ab, ctable, cid, NULL, NULL, s, now());
  PERFORM imi_queue_deliveries(aid, t, ab);
END $$;

CREATE FUNCTION imi_alert_on_overdue() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE; code text; rtype text;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  SELECT a.code INTO code FROM ledger_dailyrecord d JOIN people_abattoir a ON a.abattoir_id = d.abattoir_id WHERE d.record_id = NEW.record_id;
  SELECT recipient_type INTO rtype FROM ledger_ncissue WHERE nc_id = NEW.nc_id;
  PERFORM imi_make_car_alert('car_overdue_day3', NEW.record_id, 'alerts_ncoverduealert', NEW.row_id,
    code || ': CAR ' || n.car_number || ' OVERDUE ' || NEW.days_overdue || ' day(s) (round ' || NEW.round_no || ', due '
    || NEW.due_on::text || '): ' || n.level || ', ' || n.area || ', to the ' || imi_recipient_type_label(rtype)
    || '. The regional manager decides the next step; the system changes nothing.');
  RETURN NULL;
END $$;

CREATE FUNCTION imi_alert_on_not_issued() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE; code text; rtype text;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  SELECT a.code INTO code FROM ledger_dailyrecord d JOIN people_abattoir a ON a.abattoir_id = d.abattoir_id WHERE d.record_id = NEW.record_id;
  SELECT recipient_type INTO rtype FROM ledger_ncdetail WHERE nc_id = NEW.nc_id;
  PERFORM imi_make_car_alert('car_not_issued_day3', NEW.record_id, 'alerts_ncnotissuedalert', NEW.row_id,
    code || ': CAR ' || n.car_number || ' raised ' || (n.raised_at AT TIME ZONE 'Africa/Johannesburg')::date::text || ', NOT ISSUED for '
    || NEW.days_not_issued || ' day(s): ' || n.level || ', ' || n.area || ', to the ' || imi_recipient_type_label(rtype)
    || '. The regional manager may withdraw it or close it without reply; the system changes nothing.');
  RETURN NULL;
END $$;

CREATE TRIGGER guard_day3 BEFORE INSERT ON alerts_ncoverduealert FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_day3_alert();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON alerts_ncoverduealert FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON alerts_ncoverduealert FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
INSERT INTO imi_chain_source VALUES ('nc_overdue_alert', 'alerts_ncoverduealert', 'row_id');
CREATE TRIGGER chain AFTER INSERT ON alerts_ncoverduealert FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('nc_overdue_alert', 'row_id');
CREATE TRIGGER make_alert AFTER INSERT ON alerts_ncoverduealert FOR EACH ROW EXECUTE FUNCTION imi_alert_on_overdue();

CREATE TRIGGER guard_day3 BEFORE INSERT ON alerts_ncnotissuedalert FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_day3_alert();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON alerts_ncnotissuedalert FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON alerts_ncnotissuedalert FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
INSERT INTO imi_chain_source VALUES ('nc_not_issued_alert', 'alerts_ncnotissuedalert', 'row_id');
CREATE TRIGGER chain AFTER INSERT ON alerts_ncnotissuedalert FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('nc_not_issued_alert', 'row_id');
CREATE TRIGGER make_alert AFTER INSERT ON alerts_ncnotissuedalert FOR EACH ROW EXECUTE FUNCTION imi_alert_on_not_issued();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS make_alert ON alerts_ncnotissuedalert;
DROP TRIGGER IF EXISTS chain ON alerts_ncnotissuedalert;
DROP TRIGGER IF EXISTS no_truncate ON alerts_ncnotissuedalert;
DROP TRIGGER IF EXISTS no_change ON alerts_ncnotissuedalert;
DROP TRIGGER IF EXISTS guard_day3 ON alerts_ncnotissuedalert;
DROP TRIGGER IF EXISTS make_alert ON alerts_ncoverduealert;
DROP TRIGGER IF EXISTS chain ON alerts_ncoverduealert;
DROP TRIGGER IF EXISTS no_truncate ON alerts_ncoverduealert;
DROP TRIGGER IF EXISTS no_change ON alerts_ncoverduealert;
DROP TRIGGER IF EXISTS guard_day3 ON alerts_ncoverduealert;
ALTER TABLE imi_chain_source DISABLE TRIGGER no_change;
DELETE FROM imi_chain_source WHERE event_type IN ('nc_overdue_alert', 'nc_not_issued_alert');
ALTER TABLE imi_chain_source ENABLE TRIGGER no_change;
DROP FUNCTION IF EXISTS imi_alert_on_not_issued();
DROP FUNCTION IF EXISTS imi_alert_on_overdue();
DROP FUNCTION IF EXISTS imi_make_car_alert(text, uuid, text, uuid, text);
DROP FUNCTION IF EXISTS imi_guard_nc_day3_alert();
DROP FUNCTION IF EXISTS imi_car_open_for_day3(uuid);
DROP FUNCTION IF EXISTS imi_recipient_type_label(text);
"""


class Migration(migrations.Migration):
    dependencies = [("alerts", "0021_day3_alert_tables")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
