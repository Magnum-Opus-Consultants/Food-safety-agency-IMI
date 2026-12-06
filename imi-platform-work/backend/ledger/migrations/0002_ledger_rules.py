"""The ledger's database rules (design 03 section 3): R1 in a CHECK, append-only guards, the hash chain, imi_verify_chain().

The chain: every chained table gets an AFTER INSERT trigger that takes the per-record lock, the next gap-free number, and
writes ledger_ledgerevent with row_hash = sha256(prev_hash || content_hash || chain_seq). content_hash is SHA-256 of the
row as JSON (with its reading, for an entry), always rendered in UTC so the same row always gives the same text.
imi_verify_chain(record) recomputes everything and returns the FIRST line that does not fit (empty = all good).
This is tamper-EVIDENCE, not tamper-proof (design 2.5): the table owner can switch triggers off; the check then finds it.
"""
from django.db import migrations

SQL = r"""
ALTER TABLE ledger_reading
  ADD CONSTRAINT reading_direction CHECK (direction IN ('max', 'min')),
  ADD CONSTRAINT reading_result CHECK (result IN ('ok', 'out')),
  ADD CONSTRAINT reading_r1 CHECK ((direction = 'max' AND ((value_num <= limit_num) = (result = 'ok')))
                                OR (direction = 'min' AND ((value_num >= limit_num) = (result = 'ok'))));

-- 1. Append-only (imi_refuse_change() was made by formdefs 0002).
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_dailyrecord FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_dailyrecord FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_messagereceipt FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_messagereceipt FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_ledgerevent FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_ledgerevent FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_entry FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_entry FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_reading FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_reading FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

-- 2. Which table and key each event type comes from (grows as items add chained tables).
CREATE TABLE imi_chain_source (event_type text PRIMARY KEY, table_name text NOT NULL, pk_column text NOT NULL);
INSERT INTO imi_chain_source VALUES ('entry', 'ledger_entry', 'entry_id');
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON imi_chain_source FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();

CREATE FUNCTION imi_event_content_hash(etype text, ref uuid) RETURNS bytea LANGUAGE plpgsql AS $$
DECLARE src imi_chain_source%ROWTYPE; j text; extra text := '';
BEGIN
  PERFORM set_config('TimeZone', 'UTC', true);   -- the same row must always give the same text
  SELECT * INTO src FROM imi_chain_source WHERE event_type = etype;
  IF NOT FOUND THEN RAISE EXCEPTION 'unknown chain event type %', etype; END IF;
  EXECUTE format('SELECT to_jsonb(t)::text FROM %I t WHERE %I = $1', src.table_name, src.pk_column) INTO j USING ref;
  IF j IS NULL THEN RETURN NULL; END IF;
  IF etype = 'entry' THEN
    SELECT coalesce(to_jsonb(r)::text, '') INTO extra FROM ledger_reading r WHERE r.entry_id = ref;
    extra := coalesce(extra, '');
  END IF;
  RETURN sha256(convert_to(j || '|' || extra, 'UTF8'));
END $$;

CREATE FUNCTION imi_genesis(rec uuid) RETURNS bytea LANGUAGE sql IMMUTABLE AS $$
  SELECT sha256(convert_to('IMI-genesis:' || rec::text, 'UTF8')) $$;

CREATE FUNCTION imi_chain_trigger() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE rec uuid; ref uuid; seq int; prev bytea; ch bytea;
BEGIN
  rec := (to_jsonb(NEW) ->> 'record_id')::uuid;
  ref := (to_jsonb(NEW) ->> TG_ARGV[1])::uuid;
  PERFORM pg_advisory_xact_lock(hashtextextended(rec::text, 0));
  SELECT e.chain_seq, e.row_hash INTO seq, prev FROM ledger_ledgerevent e WHERE e.record_id = rec ORDER BY e.chain_seq DESC LIMIT 1;
  seq := coalesce(seq, 0) + 1;
  prev := coalesce(prev, imi_genesis(rec));
  ch := imi_event_content_hash(TG_ARGV[0], ref);
  INSERT INTO ledger_ledgerevent (record_id, chain_seq, event_type, ref_id, content_hash, prev_hash, row_hash, recorded_at)
  VALUES (rec, seq, TG_ARGV[0], ref, ch, prev, sha256(prev || ch || int4send(seq)), now());
  RETURN NULL;
END $$;

CREATE TRIGGER chain AFTER INSERT ON ledger_entry FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('entry', 'entry_id');

CREATE FUNCTION imi_verify_chain(rec uuid) RETURNS TABLE (bad_seq int, problem text) LANGUAGE plpgsql AS $$
DECLARE e record; expect int := 1; prev bytea := imi_genesis(rec); ch bytea;
BEGIN
  FOR e IN SELECT * FROM ledger_ledgerevent WHERE record_id = rec ORDER BY chain_seq LOOP
    IF e.chain_seq <> expect THEN bad_seq := expect; problem := 'line missing'; RETURN NEXT; RETURN; END IF;
    IF e.prev_hash <> prev THEN bad_seq := e.chain_seq; problem := 'chain broken (previous fingerprint differs)'; RETURN NEXT; RETURN; END IF;
    ch := imi_event_content_hash(e.event_type, e.ref_id);
    IF ch IS NULL THEN bad_seq := e.chain_seq; problem := 'the line''s row is gone'; RETURN NEXT; RETURN; END IF;
    IF ch <> e.content_hash THEN bad_seq := e.chain_seq; problem := 'content changed'; RETURN NEXT; RETURN; END IF;
    IF e.row_hash <> sha256(prev || ch || int4send(e.chain_seq)) THEN bad_seq := e.chain_seq; problem := 'line fingerprint wrong'; RETURN NEXT; RETURN; END IF;
    prev := e.row_hash;
    expect := expect + 1;
  END LOOP;
  RETURN;
END $$;
"""

REVERSE = r"""
DROP FUNCTION IF EXISTS imi_verify_chain(uuid);
DROP TRIGGER IF EXISTS chain ON ledger_entry;
DROP FUNCTION IF EXISTS imi_chain_trigger();
DROP FUNCTION IF EXISTS imi_genesis(uuid);
DROP FUNCTION IF EXISTS imi_event_content_hash(text, uuid);
DROP TABLE IF EXISTS imi_chain_source;
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0001_initial"), ("formdefs", "0002_freeze_published")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
