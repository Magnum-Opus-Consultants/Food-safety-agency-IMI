"""Item 9: alerts are made by the DATABASE, in the same transaction as their cause (design 03, 2.6 and R16).

- a decision 'may NOT commence'           -> alert may_not_commence
- a Critical non-conformance              -> alert critical_nc
- a notifiable-disease answer suspected or confirmed (ante-mortem, or the Production card) -> alert notifiable_disease,
  ONE per record and disease: a later answer for the same disease is a JOINED alert row with no deliveries
- the notifiable answer can never go back to 'none' or be cleared once suspected or confirmed (IMI15)
Each new (not joined) alert gets one queued delivery per recipient rule. In development the only rule is the reserved
test address alerts@imi-dev.invalid (a name that cannot exist on the internet, RFC 2606). No real person is listed.
"""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_alert_label(t text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE t WHEN 'may_not_commence' THEN 'Slaughter may NOT commence'
                WHEN 'critical_nc' THEN 'Critical non-conformance: the line is held'
                ELSE 'Notifiable disease' END $$;

CREATE FUNCTION imi_make_alert(t text, rec uuid, ctable text, cid uuid, dis text) RETURNS void LANGUAGE plpgsql AS $$
DECLARE r ledger_dailyrecord%ROWTYPE; code text; first uuid; aid uuid := gen_random_uuid(); s text;
BEGIN
  SELECT * INTO r FROM ledger_dailyrecord WHERE record_id = rec;
  SELECT a.code INTO code FROM people_abattoir a WHERE a.abattoir_id = r.abattoir_id;
  s := code || ': ' || imi_alert_label(t) || coalesce(' (' || dis || ')', '') || ', ' || r.record_date::text || ' ' || r.shift;
  IF t = 'notifiable_disease' THEN
    SELECT alert_id INTO first FROM alerts_alert WHERE record_id = rec AND alert_type = t AND joined_to_id IS NULL
       AND lower(btrim(disease)) = lower(btrim(dis)) ORDER BY created_at LIMIT 1;
  END IF;
  INSERT INTO alerts_alert (alert_id, alert_type, record_id, abattoir_id, cause_table, cause_id, joined_to_id, disease, summary, created_at)
  VALUES (aid, t, rec, r.abattoir_id, ctable, cid, first, dis, s, now());
  IF first IS NULL THEN
    INSERT INTO alerts_alertdelivery (alert_id, recipient_label, recipient_address, state, attempts, next_attempt_at)
    SELECT aid, label, address, 'queued', 0, now() FROM alerts_recipientrule WHERE alert_type IN ('*', t);
  END IF;
END $$;

CREATE FUNCTION imi_alert_on_decision() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.verdict = 'not' THEN PERFORM imi_make_alert('may_not_commence', NEW.record_id, 'ledger_decision', NEW.decision_id, NULL); END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER make_alert AFTER INSERT ON ledger_decision FOR EACH ROW EXECUTE FUNCTION imi_alert_on_decision();

CREATE FUNCTION imi_alert_on_nc() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.level = 'Critical' THEN PERFORM imi_make_alert('critical_nc', NEW.record_id, 'ledger_nonconformance', NEW.nc_id, NULL); END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER make_alert AFTER INSERT ON ledger_nonconformance FOR EACH ROW EXECUTE FUNCTION imi_alert_on_nc();

CREATE FUNCTION imi_alert_on_entry() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE st text := NEW.value_json ->> 'status';
BEGIN
  IF NEW.item_key IN ('am.notifiable', 'prod.notifiable') AND NEW.status = 'applied' AND st IN ('suspected', 'confirmed') THEN
    PERFORM imi_make_alert('notifiable_disease', NEW.record_id, 'ledger_entry', NEW.entry_id,
                           coalesce(nullif(btrim(NEW.value_json ->> 'disease'), ''), '(disease not named yet)'));
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER make_alert AFTER INSERT ON ledger_entry FOR EACH ROW EXECUTE FUNCTION imi_alert_on_entry();

CREATE FUNCTION imi_guard_notifiable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.item_key = 'am.notifiable' AND coalesce(NEW.value_json ->> 'status', '') NOT IN ('suspected', 'confirmed')
     AND EXISTS (SELECT 1 FROM ledger_entry e WHERE e.record_id = NEW.record_id AND e.item_key = 'am.notifiable'
                 AND e.value_json ->> 'status' IN ('suspected', 'confirmed')) THEN
    RAISE EXCEPTION 'a raised notifiable disease cannot go back to none or be cleared' USING ERRCODE = 'IMI15';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_notifiable BEFORE INSERT ON ledger_entry FOR EACH ROW EXECUTE FUNCTION imi_guard_notifiable();

-- alerts, attempts and acks are append-only; a delivery may change only its delivery columns
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON alerts_alert FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON alerts_alert FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON alerts_alertdeliveryattempt FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON alerts_alertdeliveryattempt FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON alerts_alertack FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON alerts_alertack FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_delete BEFORE DELETE ON alerts_alertdelivery FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON alerts_alertdelivery FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE FUNCTION imi_guard_delivery() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.delivery_id <> OLD.delivery_id OR NEW.alert_id <> OLD.alert_id OR NEW.recipient_label <> OLD.recipient_label
     OR NEW.recipient_address <> OLD.recipient_address THEN
    RAISE EXCEPTION 'append-only: only the delivery state of an alert delivery may change' USING ERRCODE = 'IMI01';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_delivery BEFORE UPDATE ON alerts_alertdelivery FOR EACH ROW EXECUTE FUNCTION imi_guard_delivery();

INSERT INTO alerts_recipientrule (alert_type, role_code, person_id, label, address)
VALUES ('*', NULL, NULL, 'Development test inbox (reserved name, cannot exist)', 'alerts@imi-dev.invalid');
"""


class Migration(migrations.Migration):
    dependencies = [("alerts", "0001_initial"), ("ledger", "0005_production_lock")]
    operations = [migrations.RunSQL(SQL, migrations.RunSQL.noop)]
