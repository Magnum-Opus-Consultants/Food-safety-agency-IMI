"""Louis, 13 Nov 2026 (answer 2): a suspected notifiable disease later CONFIRMED gets ONE e-mail when suspected and a SECOND e-mail
when it becomes confirmed; no e-mail for repeats of the same status.

Before (migration 0002, design R16 "does not repeat"): every later answer for the same record and disease joined the first alert,
so the confirmation reached the manager page only.
Now, for one record and one disease, an answer is a REPEAT (joins an earlier alert, no delivery) when:
  - it is "suspected" and any alert for that disease already exists (a suspected after a confirmed adds nothing new), or
  - it is "confirmed" and a confirmed alert for that disease already exists (including a confirmed line that an earlier,
    one-e-mail version of this rule joined to a suspected alert).
Otherwise it is a new alert with its own queued deliveries. So there are at most TWO e-mails per record and disease, in the order
suspected, confirmed. The status is read from the cause entry (ledger_entry.value_json), so no column is added and the append-only
alert table is not touched; the summary (the e-mail subject) now says SUSPECTED or CONFIRMED. The alert is still made by the
database in the same transaction as its cause, and development mail still goes only to alerts@imi-dev.invalid through the mail helper.
"""
from django.db import migrations

SQL = r"""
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
"""

REVERSE = r"""
CREATE OR REPLACE FUNCTION imi_make_alert(t text, rec uuid, ctable text, cid uuid, dis text) RETURNS void LANGUAGE plpgsql AS $$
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
"""


class Migration(migrations.Migration):
    dependencies = [("alerts", "0003_alert_on_held_disease")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
