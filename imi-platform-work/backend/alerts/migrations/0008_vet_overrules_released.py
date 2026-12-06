"""Vet slice 2 (design addendum 08 question 5, Louis 14 Nov 2026 "agree"): when a vet's own decision differs from the decision that
counted before it, AND that earlier decision had already let the carcass go (passed, or conditionally passed subject to freezing) or
had a disposal written, the regional manager gets an alert ('vet_overrules_released'). The alert TELLS; it changes nothing.
What "released or disposed of" means in the app is Claude's reading (TO BE CONFIRMED with Louis): see ledger/vet.py.
Development: the only recipient stays alerts@imi-dev.invalid (the '*' rule); no mail to a vet. The other labels are exactly those of 0007.
Older migrations are never edited. NOT REVERSIBLE on purpose (reverse_sql=None)."""
from django.db import migrations, models

SQL = r"""
CREATE OR REPLACE FUNCTION imi_alert_label(t text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE t WHEN 'may_not_commence' THEN 'Slaughter may NOT commence'
                WHEN 'critical_nc' THEN 'Critical non-conformance recorded (the inspector and the vet decide whether the line stops)'
                WHEN 'stop_resolved' THEN 'A stop recorded after the Morning was closed was resolved after the close (action taken recorded)'
                WHEN 'reading_deviation' THEN 'Deviation: fewer sterilizer or hand-wash readings than the abattoir''s own number (FSA decides on the inspection frequency; the system changes nothing)'
                WHEN 'vet_overrules_released' THEN 'The vet''s own decision differs from the earlier decision on a carcass that was already released or disposed of'
                ELSE 'Notifiable disease' END $$;

CREATE FUNCTION imi_alert_on_vet_decision() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE old ledger_vetdecision%ROWTYPE;
BEGIN
  IF NEW.mode = 'vet_own' AND NEW.replaces_id IS NOT NULL THEN
    SELECT * INTO old FROM ledger_vetdecision WHERE decision_id = NEW.replaces_id;
    IF old.outcome <> NEW.outcome
       AND (old.outcome IN ('passed', 'conditionally_passed_freezing') OR length(btrim(old.disposal)) > 0) THEN
      PERFORM imi_make_alert('vet_overrules_released', NEW.record_id, 'ledger_vetdecision', NEW.decision_id, NULL);
    END IF;
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER make_alert AFTER INSERT ON ledger_vetdecision FOR EACH ROW EXECUTE FUNCTION imi_alert_on_vet_decision();
"""

TYPES = ["may_not_commence", "critical_nc", "notifiable_disease", "stop_resolved", "reading_deviation", "vet_overrules_released"]


class Migration(migrations.Migration):
    dependencies = [("alerts", "0007_reading_deviation"), ("ledger", "0027_vet_decision_rules")]
    operations = [
        migrations.RemoveConstraint(model_name="alert", name="alert_type"),
        migrations.AddConstraint(model_name="alert", constraint=models.CheckConstraint(condition=models.Q(alert_type__in=TYPES), name="alert_type")),
        migrations.RunSQL(SQL, reverse_sql=None),
    ]
