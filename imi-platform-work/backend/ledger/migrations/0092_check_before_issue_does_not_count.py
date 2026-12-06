"""Fable review 17 Nov 2026, P3-3, in the database. Older migrations are never edited.

A check on site that arrives BEFORE the CAR is issued is stored and flagged, but never counts (IMIF3 refuses a counting one): before the
issue the "current round" is 1, so a counting 'not effective' check made the CAR start in round 2 the moment it was issued. A second
BEFORE INSERT trigger beside `guard_nc_check` (ledger/0039), which stays untouched.
"""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_guard_nc_check_issued() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.counts AND NOT EXISTS (SELECT 1 FROM ledger_ncissue i WHERE i.nc_id = NEW.nc_id) THEN
    RAISE EXCEPTION 'a check on site before the issue does not count' USING ERRCODE = 'IMIF3';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_nc_check_issued BEFORE INSERT ON ledger_nccheck FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_check_issued();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS guard_nc_check_issued ON ledger_nccheck;
DROP FUNCTION IF EXISTS imi_guard_nc_check_issued();
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0091_returned_needs_a_reply")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
