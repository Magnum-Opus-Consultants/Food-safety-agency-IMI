"""Batch A part 1, item A4 (design addendum 11 v2.5, 2.3 steps 3, 4; D1 + Q4; R-N4; R5-D1) in the database. Older migrations are never edited.

`ledger_ncreceipt` and `ledger_ncreply`: of the non-conformance's OWN record (IMI30); typed only by a person who holds the inspector's
permission 'sync.morning' for that abattoir AND has a login (IMI31); a reply only in mode 'entered_by_inspector_for_recipient' (CHECK)
with root cause and corrective action written; never refused for a date, a round or an early or late arrival (those are flags, R-N3,
R-N4, N3). The day it was done on (`done_on_record`, may be empty) is of the same abattoir. Server time. Append-only and chained.
Reversible ONLY so the A1 upgrade test can step back to ledger 0027 inside its rolled-back test transaction.
"""
from django.db import migrations

SQL = r"""
ALTER TABLE ledger_ncreply
  ADD CONSTRAINT nc_reply_root_cause CHECK (length(btrim(root_cause)) > 0),
  ADD CONSTRAINT nc_reply_corrective_action CHECK (length(btrim(corrective_action)) > 0),
  ADD CONSTRAINT nc_reply_round CHECK (round_no >= 1);
ALTER TABLE ledger_ncreceipt ADD CONSTRAINT nc_receipt_round CHECK (round_no >= 1);

CREATE FUNCTION imi_guard_nc_follow_up() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE ab uuid;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM ledger_nonconformance n WHERE n.nc_id = NEW.nc_id AND n.record_id = NEW.record_id) THEN
    RAISE EXCEPTION 'a CAR step needs the non-conformance of this record' USING ERRCODE = 'IMI30';
  END IF;
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NEW.done_on_record_id IS NOT NULL
     AND NOT EXISTS (SELECT 1 FROM ledger_dailyrecord WHERE record_id = NEW.done_on_record_id AND abattoir_id = ab) THEN
    RAISE EXCEPTION 'the day it was done on must be of the same abattoir' USING ERRCODE = 'IMI30';
  END IF;
  IF NOT imi_person_may_login(NEW.entered_by_id, 'sync.morning', ab) THEN
    RAISE EXCEPTION 'only a signed-in inspector of this abattoir types this CAR step' USING ERRCODE = 'IMI31';
  END IF;
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_nc_receipt BEFORE INSERT ON ledger_ncreceipt FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_follow_up();
CREATE TRIGGER guard_nc_reply BEFORE INSERT ON ledger_ncreply FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_follow_up();

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_ncreceipt FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_ncreceipt FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_ncreply FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_ncreply FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

INSERT INTO imi_chain_source VALUES ('nc_receipt', 'ledger_ncreceipt', 'receipt_id'), ('nc_reply', 'ledger_ncreply', 'reply_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_ncreceipt FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('nc_receipt', 'receipt_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_ncreply FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('nc_reply', 'reply_id');
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS chain ON ledger_ncreply;
DROP TRIGGER IF EXISTS chain ON ledger_ncreceipt;
ALTER TABLE imi_chain_source DISABLE TRIGGER no_change;
DELETE FROM imi_chain_source WHERE event_type IN ('nc_receipt', 'nc_reply');
ALTER TABLE imi_chain_source ENABLE TRIGGER no_change;
DROP TRIGGER IF EXISTS no_truncate ON ledger_ncreply;
DROP TRIGGER IF EXISTS no_change ON ledger_ncreply;
DROP TRIGGER IF EXISTS no_truncate ON ledger_ncreceipt;
DROP TRIGGER IF EXISTS no_change ON ledger_ncreceipt;
DROP TRIGGER IF EXISTS guard_nc_reply ON ledger_ncreply;
DROP TRIGGER IF EXISTS guard_nc_receipt ON ledger_ncreceipt;
DROP FUNCTION IF EXISTS imi_guard_nc_follow_up();
ALTER TABLE ledger_ncreceipt DROP CONSTRAINT IF EXISTS nc_receipt_round;
ALTER TABLE ledger_ncreply DROP CONSTRAINT IF EXISTS nc_reply_round, DROP CONSTRAINT IF EXISTS nc_reply_corrective_action,
  DROP CONSTRAINT IF EXISTS nc_reply_root_cause;
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0034_nc_receipt_and_reply")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
