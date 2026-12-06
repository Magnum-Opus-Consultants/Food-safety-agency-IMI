"""Review fix F-S2 (13 Nov 2026), R16: a suspected or confirmed notifiable disease raises its alert even when the answer
is stored as HELD (first change wins: another inspector's answer for the item arrived first).

Before: the alert maker skipped held answers, so the report waited, with no alert, until the regional manager settled the
conflict; "keep the current value" then dropped it without anybody ever being told.
Now: the alert is made when the report ARRIVES, held or not. If the regional manager later applies the held answer, the
new line JOINS that alert (same record and disease), so there is still one e-mail, not two.
"""
from django.db import migrations

SQL = r"""
CREATE OR REPLACE FUNCTION imi_alert_on_entry() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE st text := NEW.value_json ->> 'status';
BEGIN
  IF NEW.item_key IN ('am.notifiable', 'prod.notifiable') AND st IN ('suspected', 'confirmed') THEN
    PERFORM imi_make_alert('notifiable_disease', NEW.record_id, 'ledger_entry', NEW.entry_id,
                           coalesce(nullif(btrim(NEW.value_json ->> 'disease'), ''), '(disease not named yet)'));
  END IF;
  RETURN NULL;
END $$;
"""

REVERSE = r"""
CREATE OR REPLACE FUNCTION imi_alert_on_entry() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE st text := NEW.value_json ->> 'status';
BEGIN
  IF NEW.item_key IN ('am.notifiable', 'prod.notifiable') AND NEW.status = 'applied' AND st IN ('suspected', 'confirmed') THEN
    PERFORM imi_make_alert('notifiable_disease', NEW.record_id, 'ledger_entry', NEW.entry_id,
                           coalesce(nullif(btrim(NEW.value_json ->> 'disease'), ''), '(disease not named yet)'));
  END IF;
  RETURN NULL;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("alerts", "0002_alert_triggers")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
