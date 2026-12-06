"""Codex round 1, appendix (13 Nov 2026): a settlement must name the SAME record as its conflict case.

The settlement guard (0007) checked the settler's scope against NEW.record_id only. A row written straight into the database
could name another abattoir's record (where the settler is a manager) for a case that belongs elsewhere. The guard now also
confirms that the case exists and belongs to that record (IMI17). The HTTP route already supplied the case's own record, so no
route-level exploit existed; this is the database holding the rule on its own."""
from django.db import migrations

SQL = r"""
CREATE OR REPLACE FUNCTION imi_guard_settlement() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE ab uuid;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM ledger_conflictcase c WHERE c.case_id = NEW.case_id AND c.record_id = NEW.record_id) THEN
    RAISE EXCEPTION 'settlement refused: the conflict case does not belong to this record' USING ERRCODE = 'IMI17';
  END IF;
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NOT imi_person_may(NEW.settled_by_id, 'conflict.settle', ab) THEN
    RAISE EXCEPTION 'only the regional manager of this abattoir may settle a conflict' USING ERRCODE = 'IMI17';
  END IF;
  NEW.settled_at := now();
  RETURN NEW;
END $$;
"""

OLD = r"""
CREATE OR REPLACE FUNCTION imi_guard_settlement() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE ab uuid;
BEGIN
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NOT imi_person_may(NEW.settled_by_id, 'conflict.settle', ab) THEN
    RAISE EXCEPTION 'only the regional manager of this abattoir may settle a conflict' USING ERRCODE = 'IMI17';
  END IF;
  NEW.settled_at := now();
  RETURN NEW;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0012_one_more_decision_guards")]
    operations = [migrations.RunSQL(SQL, OLD)]
