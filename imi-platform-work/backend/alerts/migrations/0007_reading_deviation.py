"""Louis, 14 Nov 2026: "if there are deviations the frequency of the inspections can increase". New alert type 'reading_deviation':
a Morning recorded or closed with fewer complete readings than the abattoir's own number (ledger/0024, 0025). The alert is made by a
database trigger in the SAME transaction as the deviation row (itself written in the transaction of its decision or close), for the
regional manager. Development: the only recipient stays alerts@imi-dev.invalid (the '*' rule). The alert TELLS; it changes nothing:
the inspection frequency is FSA's decision, never the app's. The other labels are exactly those of 0005 and 0006.
Older migrations are never edited. NOT REVERSIBLE on purpose (reverse_sql=None)."""
from django.db import migrations, models

SQL = r"""
CREATE OR REPLACE FUNCTION imi_alert_label(t text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE t WHEN 'may_not_commence' THEN 'Slaughter may NOT commence'
                WHEN 'critical_nc' THEN 'Critical non-conformance recorded (the inspector and the vet decide whether the line stops)'
                WHEN 'stop_resolved' THEN 'A stop recorded after the Morning was closed was resolved after the close (action taken recorded)'
                WHEN 'reading_deviation' THEN 'Deviation: fewer sterilizer or hand-wash readings than the abattoir''s own number (FSA decides on the inspection frequency; the system changes nothing)'
                ELSE 'Notifiable disease' END $$;

CREATE FUNCTION imi_alert_on_reading_deviation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM imi_make_alert('reading_deviation', NEW.record_id, 'ledger_readingdeviation', NEW.deviation_id, NULL);
  RETURN NULL;
END $$;
CREATE TRIGGER make_alert AFTER INSERT ON ledger_readingdeviation FOR EACH ROW EXECUTE FUNCTION imi_alert_on_reading_deviation();
"""


class Migration(migrations.Migration):
    dependencies = [("alerts", "0006_stop_resolved"), ("ledger", "0025_reading_deviation_rules")]
    operations = [
        migrations.RemoveConstraint(model_name="alert", name="alert_type"),
        migrations.AddConstraint(model_name="alert", constraint=models.CheckConstraint(
            condition=models.Q(alert_type__in=["may_not_commence", "critical_nc", "notifiable_disease", "stop_resolved", "reading_deviation"]),
            name="alert_type")),
        migrations.RunSQL(SQL, reverse_sql=None),
    ]
