"""Review fix F-S5 (13 Nov 2026): imi_verify_chain also names a row of a chained table that has NO ledger line.

Before: the check walked the ledger lines only. Somebody able to switch the chain trigger off could put a row (an answer,
a decision, a close) into a chained table without a line; the check passed, and the program read the row as the NEWEST
answer (no ledger number sorts last). Now, after the lines, every chained table is searched for rows of this record with
no line; the first one found is returned as line 0 with the table and the row's number.
Still tamper-EVIDENCE, not tamper-proof (design 2.5): removing the LAST lines together with their rows cannot be seen
from inside the database; that needs the last fingerprint kept outside the server (the design's "recommended extra").
"""
from django.db import migrations

SQL = r"""
CREATE OR REPLACE FUNCTION imi_verify_chain(rec uuid) RETURNS TABLE (bad_seq int, problem text) LANGUAGE plpgsql AS $$
DECLARE e record; src record; orphan uuid; expect int := 1; prev bytea := imi_genesis(rec); ch bytea;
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
  FOR src IN SELECT s.event_type, s.table_name, s.pk_column FROM imi_chain_source s ORDER BY s.event_type LOOP
    EXECUTE format('SELECT t.%I FROM %I t WHERE t.record_id = $1 AND NOT EXISTS (SELECT 1 FROM ledger_ledgerevent x'
                   ' WHERE x.record_id = $1 AND x.event_type = $2 AND x.ref_id = t.%I) LIMIT 1',
                   src.pk_column, src.table_name, src.pk_column) INTO orphan USING rec, src.event_type;
    IF orphan IS NOT NULL THEN
      bad_seq := 0; problem := format('a row of %s has no ledger line (%s)', src.table_name, orphan); RETURN NEXT; RETURN;
    END IF;
  END LOOP;
  RETURN;
END $$;
"""

REVERSE = r"""
CREATE OR REPLACE FUNCTION imi_verify_chain(rec uuid) RETURNS TABLE (bad_seq int, problem text) LANGUAGE plpgsql AS $$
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


class Migration(migrations.Migration):
    dependencies = [("ledger", "0009_close_and_correction_guards")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
