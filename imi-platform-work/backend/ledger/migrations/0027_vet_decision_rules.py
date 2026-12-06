"""Vet slice 2 (design addendum 08 sections 4.4 to 4.6; R28, R29, R30) in the database. Older migrations are never edited.

R28  An inspector's vet-decision line has mode 'inspector_for_vet', is written by a person holding 'sync.morning' for that abattoir and
     names a vet from that abattoir's vet list (a current 'veterinarian' assignment there; a listed vet with no login counts). Only a
     signed-in veterinarian of that abattoir ('vet.decide', has_login) writes mode 'vet_own', and only as him- or herself: an inspector
     can never write it (IMI17 / IMI23).
R29  'vet_own' and a confirmation: never by the person who made a marked line on that detention (IMI25). A confirmation is made only by
     the vet the marked line names ('vet.confirm', has_login), once per marked line, and only while no 'vet_own' line exists for that
     carcass. A 'vet_own' line names exactly the decision that counted when it was made ('replaces'), so nothing is lost (IMI26).
R30  NO check here looks at the Production lock, the Morning close or the day: vet lines always flow in.
Both tables append-only and chained; server time. NOT REVERSIBLE on purpose (reverse_sql=None)."""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_is_listed_vet(p uuid, ab uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM people_assignment a
      JOIN people_person pp ON pp.person_id = a.person_id AND pp.active
      JOIN people_abattoir x ON x.abattoir_id = ab
     WHERE a.person_id = p AND a.role_id = 'veterinarian' AND a.scope_type = 'abattoir' AND a.scope_value = x.code
       AND (a.valid_from IS NULL OR a.valid_from <= (now() AT TIME ZONE 'Africa/Johannesburg')::date)
       AND (a.valid_to IS NULL OR a.valid_to >= (now() AT TIME ZONE 'Africa/Johannesburg')::date)) $$;

CREATE FUNCTION imi_vet_current_decision(det uuid) RETURNS uuid LANGUAGE sql STABLE AS $$
  SELECT coalesce(
    (SELECT d.decision_id FROM ledger_vetdecision d JOIN ledger_ledgerevent e ON e.event_type = 'vet_decision' AND e.ref_id = d.decision_id
      WHERE d.detention_id = det AND d.mode = 'vet_own' ORDER BY e.chain_seq DESC LIMIT 1),
    (SELECT d.decision_id FROM ledger_vetdecision d JOIN ledger_ledgerevent e ON e.event_type = 'vet_decision' AND e.ref_id = d.decision_id
      WHERE d.detention_id = det AND d.mode = 'inspector_for_vet' ORDER BY e.chain_seq DESC LIMIT 1)) $$;

CREATE FUNCTION imi_guard_vet_decision() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE ab uuid; cur uuid;
BEGIN
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NOT EXISTS (SELECT 1 FROM ledger_entry e WHERE e.entry_id = NEW.detention_id AND e.record_id = NEW.record_id
                    AND e.item_key = 'prod.detained') THEN
    RAISE EXCEPTION 'a vet decision needs a detained carcass of this record' USING ERRCODE = 'IMI22';
  END IF;
  IF NOT imi_is_listed_vet(NEW.vet_id, ab) THEN
    RAISE EXCEPTION 'the named vet is not on this abattoir''s vet list' USING ERRCODE = 'IMI23';
  END IF;
  IF NEW.mode = 'inspector_for_vet' THEN
    IF NOT imi_person_may(NEW.recorded_by_id, 'sync.morning', ab) THEN
      RAISE EXCEPTION 'only an inspector of this abattoir enters a decision for the vet' USING ERRCODE = 'IMI17';
    END IF;
    IF NEW.replaces_id IS NOT NULL THEN
      RAISE EXCEPTION 'a marked entry replaces nothing' USING ERRCODE = 'IMI26';
    END IF;
  ELSE
    IF NEW.recorded_by_id <> NEW.vet_id
       OR NOT EXISTS (SELECT 1 FROM people_person pp WHERE pp.person_id = NEW.recorded_by_id AND pp.has_login)
       OR NOT imi_person_may(NEW.recorded_by_id, 'vet.decide', ab) THEN
      RAISE EXCEPTION 'only a signed-in veterinarian of this abattoir records the vet''s own decision' USING ERRCODE = 'IMI23';
    END IF;
    IF EXISTS (SELECT 1 FROM ledger_vetdecision d WHERE d.detention_id = NEW.detention_id AND d.mode = 'inspector_for_vet'
                  AND d.recorded_by_id = NEW.recorded_by_id) THEN
      RAISE EXCEPTION 'the person who made the marked entry cannot replace it' USING ERRCODE = 'IMI25';
    END IF;
    cur := imi_vet_current_decision(NEW.detention_id);
    IF NEW.replaces_id IS DISTINCT FROM cur THEN
      RAISE EXCEPTION 'the vet''s own decision must name the decision that counts now' USING ERRCODE = 'IMI26';
    END IF;
  END IF;
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_vet_decision BEFORE INSERT ON ledger_vetdecision FOR EACH ROW EXECUTE FUNCTION imi_guard_vet_decision();

CREATE FUNCTION imi_guard_vet_confirmation() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE ab uuid; d ledger_vetdecision%ROWTYPE;
BEGIN
  SELECT * INTO d FROM ledger_vetdecision WHERE decision_id = NEW.decision_id;
  IF NOT FOUND OR d.record_id <> NEW.record_id OR d.mode <> 'inspector_for_vet' THEN
    RAISE EXCEPTION 'a confirmation needs a marked entry of this record' USING ERRCODE = 'IMI22';
  END IF;
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NEW.confirmed_by_id <> d.vet_id
     OR NOT EXISTS (SELECT 1 FROM people_person pp WHERE pp.person_id = NEW.confirmed_by_id AND pp.has_login)
     OR NOT imi_person_may(NEW.confirmed_by_id, 'vet.confirm', ab) THEN
    RAISE EXCEPTION 'only the named vet, signed in, confirms a marked entry' USING ERRCODE = 'IMI23';
  END IF;
  IF NEW.confirmed_by_id = d.recorded_by_id THEN
    RAISE EXCEPTION 'the person who made the marked entry cannot confirm it' USING ERRCODE = 'IMI25';
  END IF;
  IF EXISTS (SELECT 1 FROM ledger_vetdecision o WHERE o.detention_id = d.detention_id AND o.mode = 'vet_own') THEN
    RAISE EXCEPTION 'the vet''s own decision already counts for this carcass' USING ERRCODE = 'IMI26';
  END IF;
  NEW.confirmed_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_vet_confirmation BEFORE INSERT ON ledger_vetconfirmation FOR EACH ROW EXECUTE FUNCTION imi_guard_vet_confirmation();

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_vetdecision FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_vetdecision FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_vetconfirmation FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_vetconfirmation FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

INSERT INTO imi_chain_source VALUES
  ('vet_decision', 'ledger_vetdecision', 'decision_id'),
  ('vet_confirmation', 'ledger_vetconfirmation', 'decision_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_vetdecision FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('vet_decision', 'decision_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_vetconfirmation FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('vet_confirmation', 'decision_id');
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0026_vet_decision_and_confirmation"), ("people", "0009_vet_decide_and_confirm")]
    operations = [migrations.RunSQL(SQL, reverse_sql=None)]
