"""Item 7: the database's own walls for the decision, the resolution, non-conformances and line holds.

R8  CHECK: 'not' always needs reasons; 'may' needs reasons when anything failed.
R9  trigger: 'may' refused while a Critical non-conformance holds the line (IMI10).
R10 trigger: 'may' refused after a 'not' that has no resolution (IMI11).
R11 CHECK + trigger: a resolution needs text; only the LATEST decision, only a 'not', once (IMI16); refused while held (IMI14).
R15 CHECKs + trigger: description always; immediate action for Major and Critical; a Critical makes its own line hold;
    a release needs a reason. Everything is append-only and chained.
"""
from django.db import migrations

SQL = r"""
ALTER TABLE ledger_decision ADD CONSTRAINT decision_r8_reasons CHECK (
  (verdict = 'not' AND length(btrim(coalesce(reasons, ''))) > 0)
  OR (verdict = 'may' AND (fails_count = 0 OR length(btrim(coalesce(reasons, ''))) > 0)));
ALTER TABLE ledger_decisionresolution ADD CONSTRAINT resolution_text_required CHECK (length(btrim(resolution_text)) > 0);
ALTER TABLE ledger_nonconformance
  ADD CONSTRAINT nc_description_required CHECK (length(btrim(description)) > 0),
  ADD CONSTRAINT nc_immediate_action CHECK (level = 'Minor' OR length(btrim(coalesce(immediate_action, ''))) > 0);
ALTER TABLE ledger_linerelease ADD CONSTRAINT release_reason_required CHECK (length(btrim(reason)) > 0);

CREATE FUNCTION imi_open_holds(rec uuid) RETURNS int LANGUAGE sql STABLE AS $$
  SELECT count(*)::int FROM ledger_linehold h WHERE h.record_id = rec
     AND NOT EXISTS (SELECT 1 FROM ledger_linerelease r WHERE r.hold_id = h.hold_id) $$;

CREATE FUNCTION imi_guard_decision() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE prev ledger_decision%ROWTYPE;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  SELECT * INTO prev FROM ledger_decision WHERE record_id = NEW.record_id ORDER BY decision_seq DESC LIMIT 1;
  NEW.decision_seq := coalesce(prev.decision_seq, 0) + 1;
  IF NEW.verdict = 'may' THEN
    IF imi_open_holds(NEW.record_id) > 0 THEN
      RAISE EXCEPTION 'MAY refused: a Critical non-conformance holds the line' USING ERRCODE = 'IMI10';
    END IF;
    IF prev.verdict = 'not' AND NOT EXISTS (SELECT 1 FROM ledger_decisionresolution x WHERE x.decision_id = prev.decision_id) THEN
      RAISE EXCEPTION 'MAY refused: the earlier NOT has no resolution' USING ERRCODE = 'IMI11';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_decision BEFORE INSERT ON ledger_decision FOR EACH ROW EXECUTE FUNCTION imi_guard_decision();

CREATE FUNCTION imi_guard_resolution() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d ledger_decision%ROWTYPE; latest uuid;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.record_id::text, 0));
  SELECT * INTO d FROM ledger_decision WHERE decision_id = NEW.decision_id;
  SELECT decision_id INTO latest FROM ledger_decision WHERE record_id = d.record_id ORDER BY decision_seq DESC LIMIT 1;
  IF d.decision_id IS NULL OR d.record_id <> NEW.record_id OR d.verdict <> 'not' OR latest <> d.decision_id THEN
    RAISE EXCEPTION 'resolution refused: only the latest NOT can be resolved' USING ERRCODE = 'IMI16';
  END IF;
  IF imi_open_holds(NEW.record_id) > 0 THEN
    RAISE EXCEPTION 'resolution refused: a Critical non-conformance holds the line' USING ERRCODE = 'IMI14';
  END IF;
  NEW.resolved_at := now();             -- always the server's time
  RETURN NEW;
END $$;
CREATE TRIGGER guard_resolution BEFORE INSERT ON ledger_decisionresolution FOR EACH ROW EXECUTE FUNCTION imi_guard_resolution();

CREATE FUNCTION imi_make_hold() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.level = 'Critical' THEN
    INSERT INTO ledger_linehold (hold_id, nc_id, record_id, opened_at) VALUES (gen_random_uuid(), NEW.nc_id, NEW.record_id, now());
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER make_hold AFTER INSERT ON ledger_nonconformance FOR EACH ROW EXECUTE FUNCTION imi_make_hold();

CREATE FUNCTION imi_guard_release() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM ledger_linehold h WHERE h.hold_id = NEW.hold_id AND h.record_id = NEW.record_id) THEN
    RAISE EXCEPTION 'release refused: no such hold in this record' USING ERRCODE = 'IMI18';
  END IF;
  NEW.released_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_release BEFORE INSERT ON ledger_linerelease FOR EACH ROW EXECUTE FUNCTION imi_guard_release();

-- append-only and chained
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_decision FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_decision FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_decisionresolution FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_decisionresolution FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_nonconformance FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_nonconformance FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_linehold FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_linehold FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_linerelease FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_linerelease FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

INSERT INTO imi_chain_source VALUES
  ('decision', 'ledger_decision', 'decision_id'),
  ('resolution', 'ledger_decisionresolution', 'decision_id'),
  ('non_conformance', 'ledger_nonconformance', 'nc_id'),
  ('line_release', 'ledger_linerelease', 'hold_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_decision FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('decision', 'decision_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_decisionresolution FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('resolution', 'decision_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_nonconformance FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('non_conformance', 'nc_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_linerelease FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('line_release', 'hold_id');
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0003_decision_linehold_linerelease_nonconformance_and_more")]
    operations = [migrations.RunSQL(SQL, migrations.RunSQL.noop)]
