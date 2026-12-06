"""Louis, 14 Nov 2026: "stop recorded must be resolved and action taken recorded" (with Fable r3 P2-3 and P2-4). Older migrations
(0009, 0012, 0016 among them) are NEVER edited: the functions are replaced here, forward only.

A "stop after the close" is a 'not' decision chained AFTER the Morning's close (the order is read from the ledger's own gap-free
numbers, never from clocks).
1. It can be resolved: the resolution on a closed Morning is refused EXCEPT for a stop after the close (imi_guard_closed_resolution
   replaces the plain imi_guard_closed on ledger_decisionresolution). The existing resolution guard still holds: written text (the
   action taken), only the latest NOT, once, server time. Nothing recorded is changed: the resolution is one new appended, chained row.
2. Its Production lock ends when it is resolved: imi_lock_verdict() is the verdict of the latest decision that is not a RESOLVED stop
   after the close (so the closed Morning's signed decision counts again). An unresolved stop locks Production as before (R13).
3. Fable P2-4: a stop after the close does not use up the ONE more decision after an approved correction: only a MAY after the close
   counts as that one; the approved correction must come after the Morning's outcome decision (the latest MAY, or the latest decision
   from before the close), not after a stop. The second signature covers the ONE more MAY (the latest MAY after the close), so a stop
   after the close puts no signature due and nobody signs another inspector's stop.
The Morning is NOT reopened: answers (imi_guard_entry, 0009 rule kept) and a second close stay refused; a MAY on a closed Morning still
needs an approved correction. NOT REVERSIBLE on purpose (reverse_sql=None)."""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_close_seq(rec uuid) RETURNS int LANGUAGE sql STABLE AS $$
  SELECT e.chain_seq FROM ledger_ledgerevent e WHERE e.record_id = rec AND e.event_type = 'morning_close' $$;

CREATE FUNCTION imi_post_close_stop(rec uuid, did uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM ledger_decision d JOIN ledger_ledgerevent e ON e.record_id = d.record_id AND e.event_type = 'decision' AND e.ref_id = d.decision_id
                  WHERE d.record_id = rec AND d.decision_id = did AND d.verdict = 'not' AND imi_close_seq(rec) IS NOT NULL AND e.chain_seq > imi_close_seq(rec)) $$;

CREATE FUNCTION imi_lock_verdict(rec uuid) RETURNS text LANGUAGE sql STABLE AS $$
  SELECT d.verdict FROM ledger_decision d
   WHERE d.record_id = rec
     AND NOT (imi_post_close_stop(rec, d.decision_id) AND EXISTS (SELECT 1 FROM ledger_decisionresolution x WHERE x.decision_id = d.decision_id))
   ORDER BY d.decision_seq DESC LIMIT 1 $$;

-- 1. a resolution on a closed Morning: only for a stop after the close
CREATE FUNCTION imi_guard_closed_resolution() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  IF imi_close_seq(NEW.record_id) IS NOT NULL AND NOT imi_post_close_stop(NEW.record_id, NEW.decision_id) THEN
    RAISE EXCEPTION 'Morning is closed: only a stop recorded after the close can be resolved' USING ERRCODE = 'IMI13';
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER guard_closed ON ledger_decisionresolution;
CREATE TRIGGER guard_closed BEFORE INSERT ON ledger_decisionresolution FOR EACH ROW EXECUTE FUNCTION imi_guard_closed_resolution();

-- 2. the Production lock reads imi_lock_verdict(); the closed-Morning rule for answers is exactly 0009's
CREATE OR REPLACE FUNCTION imi_guard_entry() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  IF NEW.part = 'production' THEN
    IF imi_lock_verdict(NEW.record_id) = 'not' THEN
      RAISE EXCEPTION 'Production capture refused: slaughter may NOT commence' USING ERRCODE = 'IMI12';
    END IF;
  END IF;
  IF NEW.part = 'morning' THEN
    IF NEW.via_correction_id IS NULL THEN
      IF EXISTS (SELECT 1 FROM ledger_morningclose c WHERE c.record_id = NEW.record_id) THEN
        RAISE EXCEPTION 'Morning is closed: use a correction request' USING ERRCODE = 'IMI13';
      END IF;
    ELSIF NOT EXISTS (SELECT 1 FROM ledger_correctionrequest q JOIN ledger_correctionoutcome o ON o.request_id = q.request_id
                       WHERE q.request_id = NEW.via_correction_id AND o.outcome = 'approved' AND q.record_id = NEW.record_id
                         AND q.item_key = NEW.item_key AND q.slot = NEW.slot) THEN
      RAISE EXCEPTION 'an entry via a correction needs an approved correction for this item' USING ERRCODE = 'IMI13';
    END IF;
  END IF;
  RETURN NEW;
END $$;

-- 3. the ONE more decision counts only a MAY after the close; a stop is never refused (as 0016)
CREATE OR REPLACE FUNCTION imi_guard_closed_decision() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE close_seq int; outcome_seq int;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  close_seq := imi_close_seq(NEW.record_id);
  IF close_seq IS NULL THEN RETURN NEW; END IF;                          -- not closed: the ordinary rules
  IF NEW.verdict = 'not' THEN RETURN NEW; END IF;                        -- a stop is never refused (Louis, 13 Nov 2026)
  IF EXISTS (SELECT 1 FROM ledger_decision d JOIN ledger_ledgerevent e ON e.record_id = d.record_id AND e.event_type = 'decision' AND e.ref_id = d.decision_id
              WHERE d.record_id = NEW.record_id AND d.verdict = 'may' AND e.chain_seq > close_seq) THEN
    RAISE EXCEPTION 'Morning is closed: only ONE more decision is allowed after a correction' USING ERRCODE = 'IMI13';
  END IF;
  SELECT max(e.chain_seq) INTO outcome_seq FROM ledger_decision d JOIN ledger_ledgerevent e ON e.record_id = d.record_id AND e.event_type = 'decision' AND e.ref_id = d.decision_id
   WHERE d.record_id = NEW.record_id AND (d.verdict = 'may' OR e.chain_seq < close_seq);
  IF NOT EXISTS (SELECT 1 FROM ledger_ledgerevent e JOIN ledger_correctionoutcome o ON o.request_id = e.ref_id
                  WHERE e.record_id = NEW.record_id AND e.event_type = 'correction_outcome' AND o.outcome = 'approved'
                    AND e.chain_seq > coalesce(outcome_seq, 0)) THEN
    RAISE EXCEPTION 'Morning is closed: a decision needs an approved correction after the last decision' USING ERRCODE = 'IMI13';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION imi_guard_resign() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE close_seq int; target ledger_decision%ROWTYPE;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  close_seq := imi_close_seq(NEW.record_id);
  IF close_seq IS NULL THEN RAISE EXCEPTION 'signing again refused: the Morning is not closed' USING ERRCODE = 'IMI13'; END IF;
  SELECT d.* INTO target FROM ledger_decision d JOIN ledger_ledgerevent e ON e.record_id = d.record_id AND e.event_type = 'decision' AND e.ref_id = d.decision_id
   WHERE d.record_id = NEW.record_id AND d.verdict = 'may' AND e.chain_seq > close_seq ORDER BY e.chain_seq DESC LIMIT 1;
  IF target.decision_id IS NULL OR target.decision_id <> NEW.decision_id THEN
    RAISE EXCEPTION 'signing again refused: the signature must cover the one more decision' USING ERRCODE = 'IMI13';
  END IF;
  IF NEW.content_hash <> target.facts_hash THEN
    RAISE EXCEPTION 'signing again refused: the signature covers other facts than the decision' USING ERRCODE = 'IMI13';
  END IF;
  RETURN NEW;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0021_day_settings_snapshot")]
    operations = [migrations.RunSQL(SQL, reverse_sql=None)]
