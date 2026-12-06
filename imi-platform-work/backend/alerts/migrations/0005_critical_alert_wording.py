"""Louis, 13 Nov 2026 (D9): "Line will not be stopped with a critical - inspectors and vet's decision."

A Critical non-conformance is recorded and alerts, but it does not by itself stop the line. The alert's text (the e-mail subject
and the manager page line) said "the line is held", which told the reader the line had stopped. It now says what happened:
the Critical was recorded, and the inspector and the vet decide whether the line stops. Only the label function changes; every
other alert rule is untouched (the alert is still made by the database in its cause's transaction)."""
from django.db import migrations

SQL = r"""
CREATE OR REPLACE FUNCTION imi_alert_label(t text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE t WHEN 'may_not_commence' THEN 'Slaughter may NOT commence'
                WHEN 'critical_nc' THEN 'Critical non-conformance recorded (the inspector and the vet decide whether the line stops)'
                ELSE 'Notifiable disease' END $$;
"""

REVERSE = r"""
CREATE OR REPLACE FUNCTION imi_alert_label(t text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE t WHEN 'may_not_commence' THEN 'Slaughter may NOT commence'
                WHEN 'critical_nc' THEN 'Critical non-conformance: the line is held'
                ELSE 'Notifiable disease' END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("alerts", "0004_second_mail_on_confirmed")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
