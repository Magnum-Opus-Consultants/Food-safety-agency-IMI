"""Production build (spec "Production build spec (29 Nov 2026)"): a whole-carcass condemnation whose condition is on the Production
definition's notifiable_trigger list raises the SAME alert as the Morning's notifiable disease. Older migrations are never edited.

The list is DATA (ledger/data/RM-PRODUCTION-v1.json): the program marks such a condemnation with "notifiable": "suspected" in the stored
value (ledger/production.py; the phone cannot send that field), and the database makes the alert from the mark, in the same transaction,
exactly as for am.notifiable / prod.notifiable (alerts/0002, 0003):
- imi_alert_on_entry: the 0003 function plus one branch for prod.carcass_condemnation carrying the mark; the disease is the condition;
- imi_make_alert: the 0020 function word for word, except that the status is read from the cause entry's 'status' OR its 'notifiable'
  mark. So a condemnation counts as SUSPECTED: one e-mail per record and disease; a later CONFIRMED answer for that disease gets the
  second e-mail (alerts/0004 rule); a second condemnation of that condition joins the first alert (no second e-mail).
Development mail still goes only to the reserved test address through the mail helper. Reversible (the 0003 and 0020 functions)."""
from django.db import migrations

SQL = r"""
CREATE OR REPLACE FUNCTION imi_alert_on_entry() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE st text := NEW.value_json ->> 'status';
BEGIN
  IF NEW.item_key IN ('am.notifiable', 'prod.notifiable') AND st IN ('suspected', 'confirmed') THEN
    PERFORM imi_make_alert('notifiable_disease', NEW.record_id, 'ledger_entry', NEW.entry_id,
                           coalesce(nullif(btrim(NEW.value_json ->> 'disease'), ''), '(disease not named yet)'));
  ELSIF NEW.item_key = 'prod.carcass_condemnation' AND NEW.part = 'production' AND NEW.value_json ->> 'notifiable' = 'suspected'
        AND coalesce(btrim(NEW.value_json ->> 'condition'), '') <> '' THEN
    PERFORM imi_make_alert('notifiable_disease', NEW.record_id, 'ledger_entry', NEW.entry_id, btrim(NEW.value_json ->> 'condition'));
  END IF;
  RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION imi_make_alert(t text, rec uuid, ctable text, cid uuid, dis text) RETURNS void LANGUAGE plpgsql AS $$
DECLARE r ledger_dailyrecord%ROWTYPE; code text; first uuid; aid uuid := gen_random_uuid(); s text; st text;
BEGIN
  SELECT * INTO r FROM ledger_dailyrecord WHERE record_id = rec;
  SELECT a.code INTO code FROM people_abattoir a WHERE a.abattoir_id = r.abattoir_id;
  IF t = 'notifiable_disease' AND ctable = 'ledger_entry' THEN
    SELECT coalesce(e.value_json ->> 'status', e.value_json ->> 'notifiable') INTO st FROM ledger_entry e WHERE e.entry_id = cid;
  END IF;
  s := code || ': ' || imi_alert_label(t) || coalesce(' ' || upper(st), '') || coalesce(' (' || dis || ')', '') || ', ' || r.record_date::text || ' ' || r.shift;
  IF t = 'notifiable_disease' THEN
    SELECT coalesce(a.joined_to_id, a.alert_id) INTO first
      FROM alerts_alert a
      LEFT JOIN ledger_entry ce ON a.cause_table = 'ledger_entry' AND ce.entry_id = a.cause_id
     WHERE a.record_id = rec AND a.alert_type = t AND lower(btrim(a.disease)) = lower(btrim(dis))
       AND (st = 'suspected' OR (st = 'confirmed' AND ce.value_json ->> 'status' = 'confirmed'))
     ORDER BY a.created_at LIMIT 1;
  END IF;
  INSERT INTO alerts_alert (alert_id, alert_type, record_id, abattoir_id, cause_table, cause_id, joined_to_id, disease, summary, created_at)
  VALUES (aid, t, rec, r.abattoir_id, ctable, cid, first, dis, s, now());
  IF first IS NULL THEN
    PERFORM imi_queue_deliveries(aid, t, r.abattoir_id);
  END IF;
END $$;
"""

REVERSE = r"""
CREATE OR REPLACE FUNCTION imi_alert_on_entry() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE st text := NEW.value_json ->> 'status';
BEGIN
  IF NEW.item_key IN ('am.notifiable', 'prod.notifiable') AND st IN ('suspected', 'confirmed') THEN
    PERFORM imi_make_alert('notifiable_disease', NEW.record_id, 'ledger_entry', NEW.entry_id,
                           coalesce(nullif(btrim(NEW.value_json ->> 'disease'), ''), '(disease not named yet)'));
  END IF;
  RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION imi_make_alert(t text, rec uuid, ctable text, cid uuid, dis text) RETURNS void LANGUAGE plpgsql AS $$
DECLARE r ledger_dailyrecord%ROWTYPE; code text; first uuid; aid uuid := gen_random_uuid(); s text; st text;
BEGIN
  SELECT * INTO r FROM ledger_dailyrecord WHERE record_id = rec;
  SELECT a.code INTO code FROM people_abattoir a WHERE a.abattoir_id = r.abattoir_id;
  IF t = 'notifiable_disease' AND ctable = 'ledger_entry' THEN
    SELECT e.value_json ->> 'status' INTO st FROM ledger_entry e WHERE e.entry_id = cid;
  END IF;
  s := code || ': ' || imi_alert_label(t) || coalesce(' ' || upper(st), '') || coalesce(' (' || dis || ')', '') || ', ' || r.record_date::text || ' ' || r.shift;
  IF t = 'notifiable_disease' THEN
    SELECT coalesce(a.joined_to_id, a.alert_id) INTO first
      FROM alerts_alert a
      LEFT JOIN ledger_entry ce ON a.cause_table = 'ledger_entry' AND ce.entry_id = a.cause_id
     WHERE a.record_id = rec AND a.alert_type = t AND lower(btrim(a.disease)) = lower(btrim(dis))
       AND (st = 'suspected' OR (st = 'confirmed' AND ce.value_json ->> 'status' = 'confirmed'))
     ORDER BY a.created_at LIMIT 1;
  END IF;
  INSERT INTO alerts_alert (alert_id, alert_type, record_id, abattoir_id, cause_table, cause_id, joined_to_id, disease, summary, created_at)
  VALUES (aid, t, rec, r.abattoir_id, ctable, cid, first, dis, s, now());
  IF first IS NULL THEN
    PERFORM imi_queue_deliveries(aid, t, r.abattoir_id);
  END IF;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("alerts", "0110_day3_overdue_guard_current_round"), ("ledger", "0160_production_after_close")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
