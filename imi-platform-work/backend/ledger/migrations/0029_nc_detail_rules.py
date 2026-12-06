"""Batch A part 1, item A1 (design addendum 11 v2.5, sections 2.1, 2.6; R-N8) in the database. Older migrations are never edited.

- `ledger_nc_detail` ("nc_detail"): one row per non-conformance (primary key), of the SAME record as the built raise row, carrying the
  SAME CAR number (IMI30). It is written only for a raise by a person who holds the inspector's permission 'sync.morning' for that
  abattoir AND has a login (IMI31; brief 12 rule 8). Server time.
- Append-only (no update, no delete, no truncate) and chained: every row is a ledger line of the day the non-conformance was raised.
- The built `ledger_nonconformance` table is NOT altered (R-N8), so every old record's chain check stays exactly as it was.
- Reversible ONLY so the A1 upgrade test can step back to ledger 0027 inside its own rolled-back test transaction; never run backwards
  on a real database.
- `imi_person_may_login(p, perm, ab)`: imi_person_may AND the person has a login (as ledger/0027 checks it by hand); later CAR rules use it.
"""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_person_may_login(p uuid, perm text, ab uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT imi_person_may(p, perm, ab) AND EXISTS (SELECT 1 FROM people_person pp WHERE pp.person_id = p AND pp.has_login) $$;

CREATE FUNCTION imi_guard_nc_detail() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE; ab uuid;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  IF NOT FOUND OR n.record_id <> NEW.record_id OR n.car_number <> NEW.car_ref THEN
    RAISE EXCEPTION 'raise details need the non-conformance of this record, with its own CAR number' USING ERRCODE = 'IMI30';
  END IF;
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NOT imi_person_may_login(n.raised_by_id, 'sync.morning', ab) THEN
    RAISE EXCEPTION 'raise details only for a raise by a signed-in inspector of this abattoir' USING ERRCODE = 'IMI31';
  END IF;
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_nc_detail BEFORE INSERT ON ledger_ncdetail FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_detail();

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_ncdetail FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_ncdetail FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

INSERT INTO imi_chain_source VALUES ('nc_detail', 'ledger_ncdetail', 'nc_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_ncdetail FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('nc_detail', 'nc_id');
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS chain ON ledger_ncdetail;
ALTER TABLE imi_chain_source DISABLE TRIGGER no_change;
DELETE FROM imi_chain_source WHERE event_type = 'nc_detail';
ALTER TABLE imi_chain_source ENABLE TRIGGER no_change;
DROP TRIGGER IF EXISTS no_truncate ON ledger_ncdetail;
DROP TRIGGER IF EXISTS no_change ON ledger_ncdetail;
DROP TRIGGER IF EXISTS guard_nc_detail ON ledger_ncdetail;
DROP FUNCTION IF EXISTS imi_guard_nc_detail();
DROP FUNCTION IF EXISTS imi_person_may_login(uuid, text, uuid);
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0028_nc_detail")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
