"""Fable review 17 Nov 2026, P2-2, in the database. Older migrations are never edited.

A CAR raised against FSA staff (`ledger_ncdetail.recipient_type = 'fsa_staff'`) is issued with that type and, when the raise named a
person, with that same person (IMIF1); and the person a CAR is directed at never issues it himself (IMI34, the same code as "never the
recipient" on review and withdrawal). A second BEFORE INSERT trigger beside `guard_nc_issue` (ledger/0033), so 0033 stays untouched.
Reversible ONLY so an upgrade test can step back inside its rolled-back test transaction.
"""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_guard_nc_issue_staff() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d ledger_ncdetail%ROWTYPE;
BEGIN
  SELECT * INTO d FROM ledger_ncdetail WHERE nc_id = NEW.nc_id;
  IF FOUND AND d.recipient_type = 'fsa_staff' AND (NEW.recipient_type <> 'fsa_staff'
       OR (d.recipient_person_id IS NOT NULL AND NEW.recipient_person_id IS DISTINCT FROM d.recipient_person_id)) THEN
    RAISE EXCEPTION 'a CAR raised against FSA staff keeps that recipient type and person at issue' USING ERRCODE = 'IMIF1';
  END IF;
  IF NEW.issued_by_id IS NOT DISTINCT FROM coalesce(NEW.recipient_person_id, d.recipient_person_id) THEN
    RAISE EXCEPTION 'the person a CAR is directed at never issues it' USING ERRCODE = 'IMI34';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_nc_issue_staff BEFORE INSERT ON ledger_ncissue FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_issue_staff();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS guard_nc_issue_staff ON ledger_ncissue;
DROP FUNCTION IF EXISTS imi_guard_nc_issue_staff();
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0041_nc_review_rules")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
