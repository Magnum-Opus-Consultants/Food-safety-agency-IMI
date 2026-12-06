"""Fable review 17 Nov 2026, P3-2, in the database. Older migrations are never edited.

A CAR is 'returned' only when its CURRENT round has a counting reply to return (IMIF2). Without it, a second 'returned' (a double click)
made a round with no work in it, and a reply typed for the round before no longer counted. A second BEFORE INSERT trigger beside
`guard_nc_review` (ledger/0041), which stays untouched.
"""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_guard_nc_review_returned() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.outcome = 'returned' AND NOT EXISTS (SELECT 1 FROM ledger_ncreply y WHERE y.nc_id = NEW.nc_id AND y.round_no = NEW.round_no AND y.counts) THEN
    RAISE EXCEPTION 'returned needs a reply of the current round' USING ERRCODE = 'IMIF2';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_nc_review_returned BEFORE INSERT ON ledger_ncreview FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_review_returned();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS guard_nc_review_returned ON ledger_ncreview;
DROP FUNCTION IF EXISTS imi_guard_nc_review_returned();
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0090_issue_keeps_staff_recipient")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
