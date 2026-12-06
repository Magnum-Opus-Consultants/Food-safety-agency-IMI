"""Louis, 13 Nov 2026: a Critical non-conformance is recorded, alerts and shows to the manager, and it GATES NOTHING.

"... there's no absolute hold on any of the production when there is a critical. The line can be stopped by the inspector and the
veterinarian, but it is up to them. Our system will have to go on recording irrespective of the finding."

So the three database walls that were built on the Critical hold go:
- R9  (0004) a MAY decision refused while a Critical holds the line (IMI10)        -> removed from imi_guard_decision
- R11 (0004) a resolution refused while a Critical holds the line (IMI14)          -> removed from imi_guard_resolution
- D1  (0014) the close and the second signature refused under a stop with a hold (IMI19) -> triggers and function dropped
Kept exactly as they were: R10 (a MAY after the inspector's own NOT needs that NOT's resolution, IMI11), the decision sequence number,
R11's other rules (only the latest NOT, once, server time), R13 (Production locked by the inspector's own NOT, 0005/0009), R15 (a Critical
still makes its own hold row, which is now only the record of an open Critical; a release still needs written reasons but nothing waits
for it). Older migrations are never edited: this one replaces the functions."""
from django.db import migrations

SQL = r"""
CREATE OR REPLACE FUNCTION imi_guard_decision() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE prev ledger_decision%ROWTYPE;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  SELECT * INTO prev FROM ledger_decision WHERE record_id = NEW.record_id ORDER BY decision_seq DESC LIMIT 1;
  NEW.decision_seq := coalesce(prev.decision_seq, 0) + 1;
  IF NEW.verdict = 'may' THEN
    IF prev.verdict = 'not' AND NOT EXISTS (SELECT 1 FROM ledger_decisionresolution x WHERE x.decision_id = prev.decision_id) THEN
      RAISE EXCEPTION 'MAY refused: the earlier NOT has no resolution' USING ERRCODE = 'IMI11';
    END IF;
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION imi_guard_resolution() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d ledger_decision%ROWTYPE; latest uuid;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  SELECT * INTO d FROM ledger_decision WHERE decision_id = NEW.decision_id;
  SELECT decision_id INTO latest FROM ledger_decision WHERE record_id = d.record_id ORDER BY decision_seq DESC LIMIT 1;
  IF d.decision_id IS NULL OR d.record_id <> NEW.record_id OR d.verdict <> 'not' OR latest <> d.decision_id THEN
    RAISE EXCEPTION 'resolution refused: only the latest NOT can be resolved' USING ERRCODE = 'IMI16';
  END IF;
  NEW.resolved_at := now();             -- always the server's time
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS guard_close_with_stop ON ledger_morningresign;
DROP TRIGGER IF EXISTS guard_close_with_stop ON ledger_morningclose;
DROP FUNCTION IF EXISTS imi_guard_close_with_stop();
"""

# Not reversible on purpose: bringing the Critical gate back is a decision of Louis's, made with the older migrations in front of him.
REVERSE = migrations.RunSQL.noop


class Migration(migrations.Migration):
    dependencies = [("ledger", "0014_close_refused_with_stop_and_open_hold")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
