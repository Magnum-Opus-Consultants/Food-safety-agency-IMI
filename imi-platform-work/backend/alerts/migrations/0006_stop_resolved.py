"""Louis, 14 Nov 2026: a stop recorded after the Morning was closed is resolved with the action taken, and the regional manager is told.
New alert type 'stop_resolved', made by a database trigger in the SAME transaction as the resolution, only for a stop after the close
(an ordinary resolution before the close makes no alert, as before). Development: the only recipient stays alerts@imi-dev.invalid.
Older migrations are never edited. NOT REVERSIBLE on purpose (reverse_sql=None)."""
from django.db import migrations, models

SQL = r"""
CREATE OR REPLACE FUNCTION imi_alert_label(t text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE t WHEN 'may_not_commence' THEN 'Slaughter may NOT commence'
                WHEN 'critical_nc' THEN 'Critical non-conformance recorded (the inspector and the vet decide whether the line stops)'
                WHEN 'stop_resolved' THEN 'A stop recorded after the Morning was closed was resolved after the close (action taken recorded)'
                ELSE 'Notifiable disease' END $$;

CREATE FUNCTION imi_alert_on_resolution() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF imi_post_close_stop(NEW.record_id, NEW.decision_id) THEN
    PERFORM imi_make_alert('stop_resolved', NEW.record_id, 'ledger_decisionresolution', NEW.decision_id, NULL);
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER make_alert AFTER INSERT ON ledger_decisionresolution FOR EACH ROW EXECUTE FUNCTION imi_alert_on_resolution();
"""


class Migration(migrations.Migration):
    dependencies = [("alerts", "0005_critical_alert_wording"), ("ledger", "0022_stop_after_close_resolved")]
    operations = [
        migrations.RemoveConstraint(model_name="alert", name="alert_type"),
        migrations.AddConstraint(model_name="alert", constraint=models.CheckConstraint(
            condition=models.Q(alert_type__in=["may_not_commence", "critical_nc", "notifiable_disease", "stop_resolved"]), name="alert_type")),
        migrations.RunSQL(SQL, reverse_sql=None),
    ]
