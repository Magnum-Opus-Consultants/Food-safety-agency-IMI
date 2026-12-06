"""Louis, 13 Nov 2026 (answer 3), in the database. After an approved correction puts a CLOSED Morning's decision out of date, the
inspector may record the decision ONE more time and sign again; everything else stays closed.

- imi_guard_closed_decision() replaces the plain "closed: refused" guard on ledger_decision (0009). On a closed Morning a decision
  is allowed only when (a) no decision was chained after the close yet (ONE more time), and (b) an APPROVED correction outcome was
  chained after the latest decision (so the decision really was put out of date by a correction, not by wish). Order is read from
  the ledger's own gap-free numbers (both rows are chained under the per-record lock), never from clocks. The other decision
  rules (R8 reasons, R9 line hold, R10 resolution) still run in imi_guard_decision.
- A resolution on a closed Morning stays refused (imi_guard_closed on ledger_decisionresolution is unchanged).
- ledger_morningresign: the ONE second signature (primary key = the record). Its guard: the Morning is closed; the signature
  names the LATEST decision; that decision was chained after the close (it is the one more decision); the signature's fingerprint
  equals that decision's fingerprint. Append-only and chained.
"""
from django.db import migrations

SQL = r"""
DROP TRIGGER guard_closed ON ledger_decision;

CREATE FUNCTION imi_guard_closed_decision() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE close_seq int; last_decision_seq int;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  SELECT e.chain_seq INTO close_seq FROM ledger_ledgerevent e WHERE e.record_id = NEW.record_id AND e.event_type = 'morning_close';
  IF close_seq IS NULL THEN RETURN NEW; END IF;                          -- not closed: the ordinary rules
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
CREATE TRIGGER guard_closed BEFORE INSERT ON ledger_decision FOR EACH ROW EXECUTE FUNCTION imi_guard_closed_decision();

CREATE FUNCTION imi_guard_resign() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE close_seq int; latest ledger_decision%ROWTYPE; dec_seq int;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  SELECT e.chain_seq INTO close_seq FROM ledger_ledgerevent e WHERE e.record_id = NEW.record_id AND e.event_type = 'morning_close';
  IF close_seq IS NULL THEN RAISE EXCEPTION 'signing again refused: the Morning is not closed' USING ERRCODE = 'IMI13'; END IF;
  SELECT * INTO latest FROM ledger_decision WHERE record_id = NEW.record_id ORDER BY decision_seq DESC LIMIT 1;
  IF latest.decision_id IS NULL OR latest.decision_id <> NEW.decision_id THEN
    RAISE EXCEPTION 'signing again refused: the signature must cover the latest decision' USING ERRCODE = 'IMI13';
  END IF;
  SELECT e.chain_seq INTO dec_seq FROM ledger_ledgerevent e WHERE e.record_id = NEW.record_id AND e.event_type = 'decision' AND e.ref_id = NEW.decision_id;
  IF dec_seq IS NULL OR dec_seq < close_seq THEN
    RAISE EXCEPTION 'signing again refused: the signature must follow the one more decision' USING ERRCODE = 'IMI13';
  END IF;
  IF NEW.content_hash <> latest.facts_hash THEN
    RAISE EXCEPTION 'signing again refused: the signature covers other facts than the decision' USING ERRCODE = 'IMI13';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_resign BEFORE INSERT ON ledger_morningresign FOR EACH ROW EXECUTE FUNCTION imi_guard_resign();

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_morningresign FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_morningresign FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
INSERT INTO imi_chain_source VALUES ('morning_resign', 'ledger_morningresign', 'record_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_morningresign FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('morning_resign', 'record_id');
"""

# Not reversible on purpose: imi_chain_source is append-only (like the other chain migrations, 0009 and 0007).
REVERSE = migrations.RunSQL.noop


class Migration(migrations.Migration):
    dependencies = [("ledger", "0011_morningresign")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
