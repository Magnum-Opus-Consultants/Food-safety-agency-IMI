"""R13 in the database: a Production entry is refused while the latest Morning decision is 'may NOT commence' (IMI12)."""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_guard_entry() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v text;
BEGIN
  IF NEW.part = 'production' THEN
    PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
    SELECT verdict INTO v FROM ledger_decision WHERE record_id = NEW.record_id ORDER BY decision_seq DESC LIMIT 1;
    IF v = 'not' THEN
      RAISE EXCEPTION 'Production capture refused: slaughter may NOT commence' USING ERRCODE = 'IMI12';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_entry BEFORE INSERT ON ledger_entry FOR EACH ROW EXECUTE FUNCTION imi_guard_entry();
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0004_decision_guards")]
    operations = [migrations.RunSQL(SQL, "DROP TRIGGER IF EXISTS guard_entry ON ledger_entry; DROP FUNCTION IF EXISTS imi_guard_entry();")]
