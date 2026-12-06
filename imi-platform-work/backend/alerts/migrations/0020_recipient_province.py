"""Batch A part 2, item A11 (design addendum 11 v2.6, 2.6 "Recipient by province", 4.1 row A11; P2-6; Louis's B5) in the database.
Older migrations are never edited.

A recipient rule may name a PROVINCE: its address then receives only the alerts of abattoirs in that province (the regional manager of
that province). An EMPTY province = all provinces, exactly as before, so the development rule (alerts@imi-dev.invalid, "*") still receives
everything. The province is compared ignoring capitals and spaces at either end. The delivery rows are now made by ONE function,
`imi_queue_deliveries`, used by the alert maker; `imi_make_alert` is otherwise word for word the version of alerts/0004 (the
suspected/confirmed rule). The Morning report mail (alerts/0011) never reads these rules and is untouched. Development mail stays
behind the mail helper's two locks (only .invalid addresses). Reversible ONLY for the A1 upgrade test (rolled-back transaction).
"""
from django.db import migrations, models

SQL = r"""
ALTER TABLE alerts_recipientrule ALTER COLUMN province SET DEFAULT '';

CREATE FUNCTION imi_queue_deliveries(aid uuid, t text, ab uuid) RETURNS void LANGUAGE sql AS $$
  INSERT INTO alerts_alertdelivery (alert_id, recipient_label, recipient_address, state, attempts, next_attempt_at)
  SELECT aid, r.label, r.address, 'queued', 0, now()
    FROM alerts_recipientrule r
   WHERE r.alert_type IN ('*', t)
     AND (btrim(coalesce(r.province, '')) = ''
          OR lower(btrim(r.province)) = (SELECT lower(btrim(a.province)) FROM people_abattoir a WHERE a.abattoir_id = ab)) $$;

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

REVERSE = r"""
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
    INSERT INTO alerts_alertdelivery (alert_id, recipient_label, recipient_address, state, attempts, next_attempt_at)
    SELECT aid, label, address, 'queued', 0, now() FROM alerts_recipientrule WHERE alert_type IN ('*', t);
  END IF;
END $$;
DROP FUNCTION IF EXISTS imi_queue_deliveries(uuid, text, uuid);
ALTER TABLE alerts_recipientrule ALTER COLUMN province DROP DEFAULT;
"""


class Migration(migrations.Migration):
    dependencies = [("alerts", "0011_morning_report_triggers")]
    operations = [
        migrations.AddField(model_name="recipientrule", name="province", field=models.CharField(blank=True, default="", max_length=100)),
        migrations.RunSQL(SQL, REVERSE),
    ]
