"""Codex round 2, finding D (14 Nov 2026). Louis, 13 Nov 2026 (Instructions log, point 10 of doc 41): "a stop is never refused,
information always flows in". In the database:

1. R7 for MAY only. The check constraint decision_r7_nothing_missing (0003: every decision had missing_count = 0) becomes
   decision_r7_may_nothing_missing: a MAY still needs nothing missing; a NOT (a stop, with written reasons: R8, unchanged) may be
   recorded while answers are still missing, and its row keeps how many were missing.
2. A stop on a CLOSED Morning. imi_guard_closed_decision() (0012) refused every decision on a closed Morning except the ONE more
   decision after an approved correction. It now lets a NOT through at once (after taking the same per-record lock); a MAY keeps
   exactly the 0012 rule. What a stop on a closed Morning does: it is ONE NEW ledger_decision row, chained after the close by the
   existing chain trigger (append-only, hash chain unchanged). It changes no row already recorded: the close, its signature, the
   answers and the earlier decisions stay exactly as they were, and the Morning stays closed (answers, a second close and a
   resolution on a closed Morning are still refused, imi_guard_closed on ledger_decisionresolution is untouched). Like every NOT it
   raises the may_not_commence alert and locks Production (R13, the inspector's own NOT). Being a decision after the close, it
   counts as the one decision after the close (0012's "ONE more" rule): a later MAY on that record stays refused.
3. The close signs a COMPLETE Morning. Before, this held by itself (every decision needed a complete Morning and the close needs a
   current decision). Now the close is refused while the latest decision was recorded with answers missing (guard_close_complete).

Older migrations are never edited. NOT REVERSIBLE, on purpose and explicitly (reverse_sql=None: Django refuses to unapply it):
putting back the refusal of a stop is a decision of Louis's. This also means the database can no longer be rolled back past 0015
by accident (Codex round 2 appendix: 0015's RunSQL.noop let Django mark it unapplied while its effects stayed installed)."""
from django.db import migrations, models
from django.db.models import Q

SQL = r"""
CREATE OR REPLACE FUNCTION imi_guard_closed_decision() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE close_seq int; last_decision_seq int;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  SELECT e.chain_seq INTO close_seq FROM ledger_ledgerevent e WHERE e.record_id = NEW.record_id AND e.event_type = 'morning_close';
  IF close_seq IS NULL THEN RETURN NEW; END IF;                          -- not closed: the ordinary rules
  IF NEW.verdict = 'not' THEN RETURN NEW; END IF;                        -- a stop is never refused (Louis, 13 Nov 2026)
  SELECT max(e.chain_seq) INTO last_decision_seq FROM ledger_ledgerevent e WHERE e.record_id = NEW.record_id AND e.event_type = 'decision';
  IF last_decision_seq > close_seq THEN
    RAISE EXCEPTION 'Morning is closed: only ONE more decision is allowed after a correction' USING ERRCODE = 'IMI13';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM ledger_ledgerevent e JOIN ledger_correctionoutcome o ON o.request_id = e.ref_id
                  WHERE e.record_id = NEW.record_id AND e.event_type = 'correction_outcome' AND o.outcome = 'approved'
                    AND e.chain_seq > last_decision_seq) THEN
    RAISE EXCEPTION 'Morning is closed: a decision needs an approved correction after the last decision' USING ERRCODE = 'IMI13';
  END IF;
  RETURN NEW;
END $$;

CREATE FUNCTION imi_guard_close_complete() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE latest ledger_decision%ROWTYPE;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  SELECT * INTO latest FROM ledger_decision WHERE record_id = NEW.record_id ORDER BY decision_seq DESC LIMIT 1;
  IF latest.decision_id IS NOT NULL AND latest.missing_count <> 0 THEN
    RAISE EXCEPTION 'Morning close refused: the Morning is incomplete' USING ERRCODE = 'IMI13';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_close_complete BEFORE INSERT ON ledger_morningclose FOR EACH ROW EXECUTE FUNCTION imi_guard_close_complete();
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0015_critical_gates_nothing")]
    operations = [
        migrations.RemoveConstraint(model_name="decision", name="decision_r7_nothing_missing"),
        migrations.AddConstraint(model_name="decision",
                                 constraint=models.CheckConstraint(condition=Q(missing_count=0) | Q(verdict="not"), name="decision_r7_may_nothing_missing")),
        migrations.RunSQL(SQL, reverse_sql=None),          # explicitly irreversible (see above)
    ]
