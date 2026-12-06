"""C4 (Louis, 16 Nov 2026, "All agree"): the regional manager is ALSO alerted ('vet_overrules_released') when a vet's own decision
changes 'partially condemned' to 'condemned': the rest of that carcass had already been released (Fable check of vet-slice2, P2-1).
The earlier cases stay exactly as in 0008: the outcome differs AND the earlier decision was passed, or conditionally passed subject to
freezing, or had a disposal written (Louis's C1 reading of "released or disposed of"). A vet decision with the same outcome gives no
alert. The alert TELLS; it changes nothing. Only the trigger function is replaced; the alert types and labels are unchanged (0008).
Older migrations are never edited. NOT REVERSIBLE on purpose (reverse_sql=None), as 0008."""
from django.db import migrations

SQL = r"""
CREATE OR REPLACE FUNCTION imi_alert_on_vet_decision() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE old ledger_vetdecision%ROWTYPE;
BEGIN
  IF NEW.mode = 'vet_own' AND NEW.replaces_id IS NOT NULL THEN
    SELECT * INTO old FROM ledger_vetdecision WHERE decision_id = NEW.replaces_id;
    IF old.outcome <> NEW.outcome
       AND (old.outcome IN ('passed', 'conditionally_passed_freezing') OR length(btrim(old.disposal)) > 0
            OR (old.outcome = 'partially_condemned' AND NEW.outcome = 'condemned')) THEN
      PERFORM imi_make_alert('vet_overrules_released', NEW.record_id, 'ledger_vetdecision', NEW.decision_id, NULL);
    END IF;
  END IF;
  RETURN NULL;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("alerts", "0008_vet_overrules_released")]
    operations = [migrations.RunSQL(SQL, reverse_sql=None)]
