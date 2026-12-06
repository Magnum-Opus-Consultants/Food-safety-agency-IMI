"""Self-check of the form-v2 build (14 Nov 2026), fixing ledger/0022 forward (0022 is never edited): only the LATEST decision can be
resolved (R11), so with two stops recorded after the close the earlier one could never be resolved and kept Production locked for
ever. Now: when the latest decision is a RESOLVED stop after the close, the lock reads the Morning's own decision (the latest decision
that is not a stop after the close); otherwise the latest decision, as always. NOT REVERSIBLE on purpose."""
from django.db import migrations

SQL = r"""
CREATE OR REPLACE FUNCTION imi_lock_verdict(rec uuid) RETURNS text LANGUAGE plpgsql STABLE AS $$
DECLARE latest ledger_decision%ROWTYPE; v text;
BEGIN
  SELECT * INTO latest FROM ledger_decision WHERE record_id = rec ORDER BY decision_seq DESC LIMIT 1;
  IF latest.decision_id IS NULL THEN RETURN NULL; END IF;
  IF imi_post_close_stop(rec, latest.decision_id) AND EXISTS (SELECT 1 FROM ledger_decisionresolution x WHERE x.decision_id = latest.decision_id) THEN
    SELECT d.verdict INTO v FROM ledger_decision d WHERE d.record_id = rec AND NOT imi_post_close_stop(rec, d.decision_id)
     ORDER BY d.decision_seq DESC LIMIT 1;
    RETURN v;
  END IF;
  RETURN latest.verdict;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0022_stop_after_close_resolved")]
    operations = [migrations.RunSQL(SQL, reverse_sql=None)]
