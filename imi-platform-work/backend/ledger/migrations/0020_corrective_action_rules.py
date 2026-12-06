"""Form v2 (design addendum 08 3.3, R21, R22) in the database. Older migrations are never edited.
- A corrective action needs written action and person responsible, and must name a reading of the SAME record that the server judged
  OUT (IMI21). Server time.
- A sign-off: once per corrective action (primary key), same record (IMI21), only by a person who holds the inspector's permission
  'sync.morning' for that abattoir (IMI17), server time; a re-check, if given, is tied to its limit exactly as a reading is (R1).
- Both append-only and chained. NOT REVERSIBLE on purpose (reverse_sql=None)."""
from django.db import migrations

SQL = r"""
ALTER TABLE ledger_correctiveaction
  ADD CONSTRAINT ca_action_required CHECK (length(btrim(action)) > 0),
  ADD CONSTRAINT ca_person_required CHECK (length(btrim(person_responsible)) > 0);
ALTER TABLE ledger_casignoff
  ADD CONSTRAINT ca_recheck_r1 CHECK (recheck_value IS NULL OR (recheck_limit IS NOT NULL AND (
        (recheck_direction = 'max' AND ((recheck_value <= recheck_limit) = (recheck_result = 'ok')))
     OR (recheck_direction = 'min' AND ((recheck_value >= recheck_limit) = (recheck_result = 'ok'))))));

CREATE FUNCTION imi_guard_corrective_action() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM ledger_entry e JOIN ledger_reading r ON r.entry_id = e.entry_id
                  WHERE e.entry_id = NEW.entry_id AND e.record_id = NEW.record_id AND r.result = 'out'
                    AND e.item_key = NEW.item_key AND e.slot = NEW.slot) THEN
    RAISE EXCEPTION 'a corrective action needs a reading of this record judged OUT' USING ERRCODE = 'IMI21';
  END IF;
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_corrective_action BEFORE INSERT ON ledger_correctiveaction FOR EACH ROW EXECUTE FUNCTION imi_guard_corrective_action();

CREATE FUNCTION imi_guard_ca_signoff() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE ab uuid;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM ledger_correctiveaction c WHERE c.ca_id = NEW.ca_id AND c.record_id = NEW.record_id) THEN
    RAISE EXCEPTION 'a sign-off needs a corrective action of this record' USING ERRCODE = 'IMI21';
  END IF;
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NOT imi_person_may(NEW.signed_by_id, 'sync.morning', ab) THEN
    RAISE EXCEPTION 'only an inspector of this abattoir signs a corrective action off' USING ERRCODE = 'IMI17';
  END IF;
  NEW.signed_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_ca_signoff BEFORE INSERT ON ledger_casignoff FOR EACH ROW EXECUTE FUNCTION imi_guard_ca_signoff();

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_correctiveaction FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_correctiveaction FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_casignoff FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_casignoff FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

INSERT INTO imi_chain_source VALUES
  ('corrective_action', 'ledger_correctiveaction', 'ca_id'),
  ('ca_signoff', 'ledger_casignoff', 'ca_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_correctiveaction FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('corrective_action', 'ca_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_casignoff FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('ca_signoff', 'ca_id');
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0019_corrective_action_and_signoff")]
    operations = [migrations.RunSQL(SQL, reverse_sql=None)]
