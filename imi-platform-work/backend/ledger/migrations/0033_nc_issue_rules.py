"""Batch A part 1, item A3 (design addendum 11 v2.5, section 2.3 step 2; P1-8, P2-8, P2-14) in the database. Older migrations are never edited.

`ledger_ncissue` ("nc_issue"): one issue per non-conformance (unique); of the non-conformance's OWN record (the day it was raised, IMI30);
only by a person who holds the inspector's permission 'sync.morning' for that abattoir AND has a login (IMI31); the recipient name is
never blank; a due date already set at raise is NEVER changed at issue (IMI32: it may only be ADDED when missing); the day on which it
was done (`done_on_record`, may be empty) is of the same abattoir (IMI30). Server time. Append-only and chained.
Reversible ONLY so the A1 upgrade test can step back to ledger 0027 inside its rolled-back test transaction.
"""
from django.db import migrations

SQL = r"""
ALTER TABLE ledger_ncissue ADD CONSTRAINT nc_issue_recipient_named CHECK (length(btrim(recipient)) > 0);

CREATE FUNCTION imi_guard_nc_issue() RETURNS trigger LANGUAGE plpgsql AS $$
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
CREATE TRIGGER guard_nc_issue BEFORE INSERT ON ledger_ncissue FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_issue();

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_ncissue FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_ncissue FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

INSERT INTO imi_chain_source VALUES ('nc_issue', 'ledger_ncissue', 'issue_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_ncissue FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('nc_issue', 'issue_id');
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS chain ON ledger_ncissue;
ALTER TABLE imi_chain_source DISABLE TRIGGER no_change;
DELETE FROM imi_chain_source WHERE event_type = 'nc_issue';
ALTER TABLE imi_chain_source ENABLE TRIGGER no_change;
DROP TRIGGER IF EXISTS no_truncate ON ledger_ncissue;
DROP TRIGGER IF EXISTS no_change ON ledger_ncissue;
DROP TRIGGER IF EXISTS guard_nc_issue ON ledger_ncissue;
DROP FUNCTION IF EXISTS imi_guard_nc_issue();
ALTER TABLE ledger_ncissue DROP CONSTRAINT IF EXISTS nc_issue_recipient_named;
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0032_nc_issue")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
