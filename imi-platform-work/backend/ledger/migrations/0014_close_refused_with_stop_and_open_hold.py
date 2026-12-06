"""Louis, 13 Nov 2026 (D1), in the database. The Morning close and the second signature are refused while the latest decision is
"may NOT commence" and a line hold is still open (IMI19). The inspector releases the hold first; then the day either goes on
(resolution, MAY, close) or ends with no slaughter (close with the NOT). The program checks first and gives the phone the plain
reason (close_needs_release); this trigger holds the same rule on its own."""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_guard_close_with_stop() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v text;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  SELECT verdict INTO v FROM ledger_decision WHERE record_id = NEW.record_id ORDER BY decision_seq DESC LIMIT 1;
  IF v = 'not' AND imi_open_holds(NEW.record_id) > 0 THEN
    RAISE EXCEPTION 'close refused: slaughter may NOT commence and a line hold is still open' USING ERRCODE = 'IMI19';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_close_with_stop BEFORE INSERT ON ledger_morningclose FOR EACH ROW EXECUTE FUNCTION imi_guard_close_with_stop();
CREATE TRIGGER guard_close_with_stop BEFORE INSERT ON ledger_morningresign FOR EACH ROW EXECUTE FUNCTION imi_guard_close_with_stop();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS guard_close_with_stop ON ledger_morningresign;
DROP TRIGGER IF EXISTS guard_close_with_stop ON ledger_morningclose;
DROP FUNCTION IF EXISTS imi_guard_close_with_stop();
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0013_settlement_case_record_consistency")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
