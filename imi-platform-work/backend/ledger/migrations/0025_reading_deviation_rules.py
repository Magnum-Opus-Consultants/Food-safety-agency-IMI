"""Louis, 14 Nov 2026: a site's reading number follows the facility's own internal controls; "if there are deviations the frequency of
the inspections can increase". The deviation row (0024) in the database:
- written only for a day that HAS pinned site numbers (a v2 day's settings snapshot), for a cause (a decision or the close) of that same
  day, with at least one item; each item names a pinned item, its 'required' IS the day's pinned number, and 'complete' is below it
  (the count itself is the rule short_readings, both rule copies; the server writes the row in the same transaction as its cause);
- server time; append-only (no change, no delete, no truncate); chained into the day's ledger like every other ledger line.
The alert is made from it by alerts/0007 in the same transaction. Older migrations are never edited. NOT REVERSIBLE on purpose."""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_guard_reading_deviation() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE snap jsonb; it jsonb;
BEGIN
  SELECT settings_snapshot INTO snap FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF snap IS NULL THEN
    RAISE EXCEPTION 'a reading deviation needs the day''s pinned site numbers' USING ERRCODE = 'IMI22';
  END IF;
  IF jsonb_typeof(NEW.items) <> 'array' OR jsonb_array_length(NEW.items) = 0 THEN
    RAISE EXCEPTION 'a reading deviation names at least one item' USING ERRCODE = 'IMI22';
  END IF;
  FOR it IN SELECT * FROM jsonb_array_elements(NEW.items) LOOP
    IF NOT (snap ? (it ->> 'item_key')) OR (it ->> 'required')::int <> (snap ->> (it ->> 'item_key'))::int
       OR (it ->> 'complete')::int < 0 OR (it ->> 'complete')::int >= (it ->> 'required')::int THEN
      RAISE EXCEPTION 'a reading deviation must name the day''s pinned number and fewer complete readings' USING ERRCODE = 'IMI22';
    END IF;
  END LOOP;
  IF NOT ((NEW.cause_table = 'ledger_decision' AND EXISTS (SELECT 1 FROM ledger_decision d WHERE d.decision_id = NEW.cause_id AND d.record_id = NEW.record_id))
       OR (NEW.cause_table = 'ledger_morningclose' AND EXISTS (SELECT 1 FROM ledger_morningclose c WHERE c.record_id = NEW.cause_id AND c.record_id = NEW.record_id))) THEN
    RAISE EXCEPTION 'a reading deviation needs its decision or close on the same day' USING ERRCODE = 'IMI22';
  END IF;
  NEW.created_at := clock_timestamp();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_reading_deviation BEFORE INSERT ON ledger_readingdeviation FOR EACH ROW EXECUTE FUNCTION imi_guard_reading_deviation();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_readingdeviation FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_readingdeviation FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

INSERT INTO imi_chain_source VALUES ('reading_deviation', 'ledger_readingdeviation', 'deviation_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_readingdeviation FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('reading_deviation', 'deviation_id');
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0024_reading_deviation")]
    operations = [migrations.RunSQL(SQL, reverse_sql=None)]
