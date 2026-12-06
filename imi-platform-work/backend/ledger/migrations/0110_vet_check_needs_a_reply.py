"""Fable review part 2 (18 Nov 2026), P2-1, in the database. Older migrations are never edited.

A vet's check on site of a round that has NO counting reply is stored and flagged ('check_before_reply'), but never counts: a counting
'not effective' started a new round with a new due date and wiped "overdue" (a vet changing the due date in effect), and a counting
'effective' let the reply, when it came, skip the check of the actual fix. IMIF5 refuses a counting one. A second BEFORE INSERT trigger
beside `guard_nc_vet_check` (ledger/0071), which stays untouched.
"""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_guard_nc_vet_check_reply() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.counts AND NOT EXISTS (SELECT 1 FROM ledger_ncreply y WHERE y.nc_id = NEW.nc_id AND y.round_no = NEW.round_no AND y.counts) THEN
    RAISE EXCEPTION 'a vet''s check on site of a round without a reply does not count' USING ERRCODE = 'IMIF5';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_nc_vet_check_reply BEFORE INSERT ON ledger_ncvetcheck FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_vet_check_reply();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS guard_nc_vet_check_reply ON ledger_ncvetcheck;
DROP FUNCTION IF EXISTS imi_guard_nc_vet_check_reply();
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0102_join_review_guard_a9_a14")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
