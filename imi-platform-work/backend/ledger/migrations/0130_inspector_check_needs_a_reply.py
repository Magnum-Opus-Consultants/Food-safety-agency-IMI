"""Fix batch 4 (19 Nov 2026), item 5a, in the database: the twin of ledger/0110 (the vet's check) for the INSPECTOR's check on site.
Older migrations are never edited.

An inspector's check on site of a round that has NO counting reply is stored and flagged ('check_before_reply') by the program, but never
counts: a counting 'not effective' started a new round with a new due date and wiped "overdue", and a counting 'effective' let the reply,
when it came, skip the check of the actual fix. IMIF6 refuses a counting one. A further BEFORE INSERT trigger beside the existing guards
on ledger_nccheck, which stay untouched. A non-counting row always passes, so nothing is ever lost.
"""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_guard_nc_check_reply() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.counts AND NOT EXISTS (SELECT 1 FROM ledger_ncreply y WHERE y.nc_id = NEW.nc_id AND y.round_no = NEW.round_no AND y.counts) THEN
    RAISE EXCEPTION 'an inspector''s check on site of a round without a reply does not count' USING ERRCODE = 'IMIF6';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_nc_check_reply BEFORE INSERT ON ledger_nccheck FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_check_reply();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS guard_nc_check_reply ON ledger_nccheck;
DROP FUNCTION IF EXISTS imi_guard_nc_check_reply();
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0121_nc_critical_end_rules")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
