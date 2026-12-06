"""Batch A part 1, item A6 (design addendum 11 v2.5, 2.3 steps 7 and 10; P1-8; Louis Q2, Q3 and second sheet answer 3; R5-D1) in the
database. Older migrations are never edited.

`ledger_ncduechange`: the inspector ('sync.morning' there, with a login) only while the CAR's day record is OPEN (its Morning not closed)
AND the CAR is not issued, as round 0; a manager only with 'nc.due_change' there (the ARM or the RM) and a login, for the CURRENT round
of an issued CAR (IMI33 / IMI31); a reason is required.
`ledger_ncwithdrawal`: only with 'nc.withdraw' there (the RM or the IMI manager) and a login (IMI31); never the person who raised the CAR
and never its FSA-staff recipient (IMI34); at ANY status; a reason is required; one per CAR.
`imi_guard_nc_issue` (ledger/0033) is REPLACED so a due date the inspector changed before the issue is the one the issue must carry.
Both tables append-only and chained. Reversible ONLY so the A1 upgrade test can step back to ledger 0027 in its rolled-back transaction.
"""
from django.db import migrations

SQL = r"""
ALTER TABLE ledger_ncduechange ADD CONSTRAINT nc_due_change_reason CHECK (length(btrim(reason)) > 0),
                                ADD CONSTRAINT nc_due_change_round CHECK (round_no >= 0);
ALTER TABLE ledger_ncwithdrawal ADD CONSTRAINT nc_withdrawal_reason CHECK (length(btrim(reason)) > 0);

CREATE FUNCTION imi_car_pre_issue_due(nc uuid) RETURNS date LANGUAGE sql STABLE AS $$
  SELECT coalesce(
    (SELECT c.due_on FROM ledger_ncduechange c JOIN ledger_ledgerevent e ON e.event_type = 'nc_due_change' AND e.ref_id = c.change_id
      WHERE c.nc_id = nc AND c.round_no = 0 ORDER BY e.chain_seq DESC LIMIT 1),
    (SELECT d.due_on FROM ledger_ncdetail d WHERE d.nc_id = nc)) $$;

CREATE OR REPLACE FUNCTION imi_guard_nc_issue() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE; ab uuid; set_due date;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  IF NOT FOUND OR n.record_id <> NEW.record_id THEN
    RAISE EXCEPTION 'an issue needs the non-conformance of this record' USING ERRCODE = 'IMI30';
  END IF;
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NEW.done_on_record_id IS NOT NULL
     AND NOT EXISTS (SELECT 1 FROM ledger_dailyrecord WHERE record_id = NEW.done_on_record_id AND abattoir_id = ab) THEN
    RAISE EXCEPTION 'the day it was done on must be of the same abattoir' USING ERRCODE = 'IMI30';
  END IF;
  IF NOT imi_person_may_login(NEW.issued_by_id, 'sync.morning', ab) THEN
    RAISE EXCEPTION 'only a signed-in inspector of this abattoir issues a CAR' USING ERRCODE = 'IMI31';
  END IF;
  set_due := imi_car_pre_issue_due(NEW.nc_id);
  IF set_due IS NOT NULL AND set_due <> NEW.due_on THEN
    RAISE EXCEPTION 'the due date set before the issue is not changed at issue' USING ERRCODE = 'IMI32';
  END IF;
  IF EXISTS (SELECT 1 FROM ledger_ncwithdrawal w WHERE w.nc_id = NEW.nc_id) THEN
    RAISE EXCEPTION 'a withdrawn CAR is not issued' USING ERRCODE = 'IMI35';
  END IF;
  NEW.due_added_at_issue := (set_due IS NULL);
  NEW.issued_at := now();
  RETURN NEW;
END $$;

CREATE FUNCTION imi_guard_nc_due_change() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE; ab uuid; issued boolean;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  IF NOT FOUND OR n.record_id <> NEW.record_id THEN
    RAISE EXCEPTION 'a due date change needs the non-conformance of this record' USING ERRCODE = 'IMI30';
  END IF;
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  issued := EXISTS (SELECT 1 FROM ledger_ncissue i WHERE i.nc_id = NEW.nc_id);
  IF NEW.by_role = 'inspector' THEN
    IF NOT imi_person_may_login(NEW.changed_by_id, 'sync.morning', ab) THEN
      RAISE EXCEPTION 'only a signed-in inspector of this abattoir' USING ERRCODE = 'IMI31';
    END IF;
    IF issued OR NEW.round_no <> 0 OR EXISTS (SELECT 1 FROM ledger_morningclose c WHERE c.record_id = NEW.record_id) THEN
      RAISE EXCEPTION 'the inspector changes a due date only while the day is open and the CAR is not issued' USING ERRCODE = 'IMI33';
    END IF;
  ELSE
    IF NOT imi_person_may_login(NEW.changed_by_id, 'nc.due_change', ab) THEN
      RAISE EXCEPTION 'only the assistant regional manager or the regional manager in scope' USING ERRCODE = 'IMI31';
    END IF;
    IF NOT issued OR NEW.round_no < 1 THEN
      RAISE EXCEPTION 'a manager changes the due date of an issued CAR''s current round' USING ERRCODE = 'IMI33';
    END IF;
  END IF;
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_nc_due_change BEFORE INSERT ON ledger_ncduechange FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_due_change();

CREATE FUNCTION imi_car_recipient_person(nc uuid) RETURNS uuid LANGUAGE sql STABLE AS $$
  SELECT coalesce((SELECT i.recipient_person_id FROM ledger_ncissue i WHERE i.nc_id = nc),
                  (SELECT d.recipient_person_id FROM ledger_ncdetail d WHERE d.nc_id = nc)) $$;

CREATE FUNCTION imi_guard_nc_withdrawal() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE; ab uuid;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  IF NOT FOUND OR n.record_id <> NEW.record_id THEN
    RAISE EXCEPTION 'a withdrawal needs the non-conformance of this record' USING ERRCODE = 'IMI30';
  END IF;
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NOT imi_person_may_login(NEW.withdrawn_by_id, 'nc.withdraw', ab) THEN
    RAISE EXCEPTION 'only the regional manager or the IMI manager in scope withdraws a CAR' USING ERRCODE = 'IMI31';
  END IF;
  IF NEW.withdrawn_by_id = n.raised_by_id OR NEW.withdrawn_by_id IS NOT DISTINCT FROM imi_car_recipient_person(NEW.nc_id) THEN
    RAISE EXCEPTION 'never the person who raised the CAR, never its recipient' USING ERRCODE = 'IMI34';
  END IF;
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_nc_withdrawal BEFORE INSERT ON ledger_ncwithdrawal FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_withdrawal();

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_ncduechange FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_ncduechange FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_ncwithdrawal FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_ncwithdrawal FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

INSERT INTO imi_chain_source VALUES ('nc_due_change', 'ledger_ncduechange', 'change_id'), ('nc_withdrawal', 'ledger_ncwithdrawal', 'nc_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_ncduechange FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('nc_due_change', 'change_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_ncwithdrawal FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('nc_withdrawal', 'nc_id');
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS chain ON ledger_ncwithdrawal;
DROP TRIGGER IF EXISTS chain ON ledger_ncduechange;
ALTER TABLE imi_chain_source DISABLE TRIGGER no_change;
DELETE FROM imi_chain_source WHERE event_type IN ('nc_due_change', 'nc_withdrawal');
ALTER TABLE imi_chain_source ENABLE TRIGGER no_change;
DROP TRIGGER IF EXISTS no_truncate ON ledger_ncwithdrawal;
DROP TRIGGER IF EXISTS no_change ON ledger_ncwithdrawal;
DROP TRIGGER IF EXISTS no_truncate ON ledger_ncduechange;
DROP TRIGGER IF EXISTS no_change ON ledger_ncduechange;
DROP TRIGGER IF EXISTS guard_nc_withdrawal ON ledger_ncwithdrawal;
DROP TRIGGER IF EXISTS guard_nc_due_change ON ledger_ncduechange;
DROP FUNCTION IF EXISTS imi_guard_nc_withdrawal();
DROP FUNCTION IF EXISTS imi_car_recipient_person(uuid);
DROP FUNCTION IF EXISTS imi_guard_nc_due_change();
CREATE OR REPLACE FUNCTION imi_guard_nc_issue() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE; ab uuid; set_due date;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  IF NOT FOUND OR n.record_id <> NEW.record_id THEN
    RAISE EXCEPTION 'an issue needs the non-conformance of this record' USING ERRCODE = 'IMI30';
  END IF;
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NEW.done_on_record_id IS NOT NULL
     AND NOT EXISTS (SELECT 1 FROM ledger_dailyrecord WHERE record_id = NEW.done_on_record_id AND abattoir_id = ab) THEN
    RAISE EXCEPTION 'the day it was done on must be of the same abattoir' USING ERRCODE = 'IMI30';
  END IF;
  IF NOT imi_person_may_login(NEW.issued_by_id, 'sync.morning', ab) THEN
    RAISE EXCEPTION 'only a signed-in inspector of this abattoir issues a CAR' USING ERRCODE = 'IMI31';
  END IF;
  SELECT due_on INTO set_due FROM ledger_ncdetail WHERE nc_id = NEW.nc_id;
  IF set_due IS NOT NULL AND set_due <> NEW.due_on THEN
    RAISE EXCEPTION 'the due date set at raise is not changed at issue' USING ERRCODE = 'IMI32';
  END IF;
  NEW.due_added_at_issue := (set_due IS NULL);
  NEW.issued_at := now();
  RETURN NEW;
END $$;
DROP FUNCTION IF EXISTS imi_car_pre_issue_due(uuid);
ALTER TABLE ledger_ncwithdrawal DROP CONSTRAINT IF EXISTS nc_withdrawal_reason;
ALTER TABLE ledger_ncduechange DROP CONSTRAINT IF EXISTS nc_due_change_round, DROP CONSTRAINT IF EXISTS nc_due_change_reason;
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0036_nc_due_change_and_withdrawal"), ("people", "0010_car_permissions")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
