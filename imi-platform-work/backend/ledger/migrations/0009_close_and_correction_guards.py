"""Item 14 (R18) in the database.
- A closed Morning refuses a Morning entry unless it carries an approved correction (IMI13), and refuses a new decision
  or resolution (IMI13). Non-conformances and line releases stay possible (the line keeps running).
- A correction outcome: never by the requester; only by a person whose current role carries 'correction.decide' for this
  abattoir (IMI17). An entry 'via a correction' must name an APPROVED correction of the same record, item and slot.
- Everything append-only; close, request and outcome chained.
"""
from django.db import migrations

SQL = r"""
CREATE OR REPLACE FUNCTION imi_guard_entry() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v text;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  IF NEW.part = 'production' THEN
    SELECT verdict INTO v FROM ledger_decision WHERE record_id = NEW.record_id ORDER BY decision_seq DESC LIMIT 1;
    IF v = 'not' THEN
      RAISE EXCEPTION 'Production capture refused: slaughter may NOT commence' USING ERRCODE = 'IMI12';
    END IF;
  END IF;
  IF NEW.part = 'morning' THEN
    IF NEW.via_correction_id IS NULL THEN
      IF EXISTS (SELECT 1 FROM ledger_morningclose c WHERE c.record_id = NEW.record_id) THEN
        RAISE EXCEPTION 'Morning is closed: use a correction request' USING ERRCODE = 'IMI13';
      END IF;
    ELSIF NOT EXISTS (SELECT 1 FROM ledger_correctionrequest q JOIN ledger_correctionoutcome o ON o.request_id = q.request_id
                       WHERE q.request_id = NEW.via_correction_id AND o.outcome = 'approved' AND q.record_id = NEW.record_id
                         AND q.item_key = NEW.item_key AND q.slot = NEW.slot) THEN
      RAISE EXCEPTION 'an entry via a correction needs an approved correction for this item' USING ERRCODE = 'IMI13';
    END IF;
  END IF;
  RETURN NEW;
END $$;

CREATE FUNCTION imi_guard_closed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM ledger_morningclose c WHERE c.record_id = NEW.record_id) THEN
    RAISE EXCEPTION 'Morning is closed: % refused', TG_TABLE_NAME USING ERRCODE = 'IMI13';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_closed BEFORE INSERT ON ledger_decision FOR EACH ROW EXECUTE FUNCTION imi_guard_closed();
CREATE TRIGGER guard_closed BEFORE INSERT ON ledger_decisionresolution FOR EACH ROW EXECUTE FUNCTION imi_guard_closed();

CREATE FUNCTION imi_guard_correction_outcome() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE q ledger_correctionrequest%ROWTYPE; ab uuid;
BEGIN
  SELECT * INTO q FROM ledger_correctionrequest WHERE request_id = NEW.request_id;
  IF q.record_id <> NEW.record_id THEN RAISE EXCEPTION 'outcome for another record' USING ERRCODE = 'IMI17'; END IF;
  IF NEW.decided_by_id = q.requested_by_id THEN
    RAISE EXCEPTION 'the requester cannot decide their own correction' USING ERRCODE = 'IMI17';
  END IF;
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NOT imi_person_may(NEW.decided_by_id, 'correction.decide', ab) THEN
    RAISE EXCEPTION 'this person may not decide corrections for this abattoir' USING ERRCODE = 'IMI17';
  END IF;
  NEW.decided_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_outcome BEFORE INSERT ON ledger_correctionoutcome FOR EACH ROW EXECUTE FUNCTION imi_guard_correction_outcome();

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_morningclose FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_morningclose FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_correctionrequest FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_correctionrequest FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_correctionoutcome FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_correctionoutcome FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_notification FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_notification FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

INSERT INTO imi_chain_source VALUES
  ('morning_close', 'ledger_morningclose', 'record_id'),
  ('correction_request', 'ledger_correctionrequest', 'request_id'),
  ('correction_outcome', 'ledger_correctionoutcome', 'request_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_morningclose FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('morning_close', 'record_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_correctionrequest FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('correction_request', 'request_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_correctionoutcome FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('correction_outcome', 'request_id');
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0008_correctionrequest_morningclose_notification_and_more"), ("ledger", "0007_conflict_guards")]
    operations = [migrations.RunSQL(SQL, migrations.RunSQL.noop)]
