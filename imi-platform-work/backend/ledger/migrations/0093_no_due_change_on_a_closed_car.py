"""Fable review 17 Nov 2026, P3-4, in the database. Older migrations are never edited.

A manager's due date change is refused on a CLOSED CAR (IMIF4): "closed late" is worked out from the round's latest due date, so a later
due date written after the close could remove the mark. A second BEFORE INSERT trigger beside `guard_nc_due_change` (ledger/0037).
"""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_guard_nc_due_change_closed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM ledger_ncreview r WHERE r.nc_id = NEW.nc_id AND r.outcome IN ('accepted', 'closed_no_reply')) THEN
    RAISE EXCEPTION 'the due date of a closed CAR is not changed' USING ERRCODE = 'IMIF4';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_nc_due_change_closed BEFORE INSERT ON ledger_ncduechange FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_due_change_closed();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS guard_nc_due_change_closed ON ledger_ncduechange;
DROP FUNCTION IF EXISTS imi_guard_nc_due_change_closed();
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0092_check_before_issue_does_not_count")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
