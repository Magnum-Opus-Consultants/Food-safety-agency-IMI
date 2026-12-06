"""Fable review part 2 (18 Nov 2026), P3-2; Louis, 18 Nov 2026 ("go with your recommendation on both"), in the database. Older migrations
are never edited.

A Critical made by the regional manager's level correction (ledger/0061, N2) has no built hold, so the inspector cannot release it and
"Critical open" stayed for good. It now ENDS when the CAR is closed (an 'accepted' or 'closed_no_reply' review) or withdrawn:
- an AFTER INSERT trigger on `ledger_ncreview` and on `ledger_ncwithdrawal` writes ONE `ledger_nccriticalend` row in the SAME step, only
  while the Critical is open BY A CORRECTION (worked out as in N2: the latest, in chain order, of the built hold, the built release, the
  `nc_critical_state` rows and this table), and at most once per non-conformance (unique; ON CONFLICT DO NOTHING, so a close or a
  withdrawal is never refused because of it);
- the guard lets a row in only in that end state (the matching review or withdrawal exists) and only while the Critical is open by a
  correction; the database writes the reason and the time;
- it gates nothing and makes NO alert; the built hold and release tables are not touched, and a Critical raised at the raise and never
  corrected keeps part 1's behaviour (the inspector's release ends it);
- append-only and chained to the CAR's day. Reversible ONLY so the A1 upgrade test can step back in its rolled-back transaction.
"""
from django.db import migrations

SQL = r"""
-- N2, worked out in the database: is this non-conformance's "Critical open" open BECAUSE of a level correction right now?
CREATE FUNCTION imi_car_critical_open_by_correction(nc uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT coalesce((
    SELECT ev.is_open AND ev.by_correction FROM (
      SELECT e.chain_seq, true AS is_open, false AS by_correction
        FROM ledger_linehold h JOIN ledger_ledgerevent e ON e.event_type = 'non_conformance' AND e.ref_id = h.nc_id WHERE h.nc_id = nc
      UNION ALL
      SELECT e.chain_seq, false, false
        FROM ledger_linehold h JOIN ledger_linerelease r ON r.hold_id = h.hold_id
        JOIN ledger_ledgerevent e ON e.event_type = 'line_release' AND e.ref_id = r.hold_id WHERE h.nc_id = nc
      UNION ALL
      SELECT e.chain_seq, s.state = 'open', true
        FROM ledger_nccriticalstate s JOIN ledger_ledgerevent e ON e.event_type = 'nc_critical_state' AND e.ref_id = s.state_id
       WHERE s.nc_id = nc
      UNION ALL
      SELECT e.chain_seq, false, false
        FROM ledger_nccriticalend x JOIN ledger_ledgerevent e ON e.event_type = 'nc_critical_end' AND e.ref_id = x.end_id WHERE x.nc_id = nc
    ) ev ORDER BY ev.chain_seq DESC LIMIT 1), false) $$;

CREATE FUNCTION imi_guard_nc_critical_end() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  IF NOT FOUND OR n.record_id <> NEW.record_id THEN
    RAISE EXCEPTION 'the end of Critical open needs the non-conformance of this record' USING ERRCODE = 'IMI30';
  END IF;
  IF NOT ((NEW.cause = 'withdrawn' AND EXISTS (SELECT 1 FROM ledger_ncwithdrawal w WHERE w.nc_id = NEW.nc_id))
          OR (NEW.cause IN ('accepted', 'closed_no_reply')
              AND EXISTS (SELECT 1 FROM ledger_ncreview r WHERE r.nc_id = NEW.nc_id AND r.outcome = NEW.cause))) THEN
    RAISE EXCEPTION 'Critical open ends with the CAR only when the CAR is closed or withdrawn' USING ERRCODE = 'IMI30';
  END IF;
  IF NOT imi_car_critical_open_by_correction(NEW.nc_id) THEN
    RAISE EXCEPTION 'only a Critical open by a level correction ends with the CAR' USING ERRCODE = 'IMI30';
  END IF;
  NEW.reason := CASE NEW.cause WHEN 'accepted' THEN 'the CAR was closed (accepted)'
                               WHEN 'closed_no_reply' THEN 'the CAR was closed without reply'
                               ELSE 'the CAR was withdrawn' END;
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_nc_critical_end BEFORE INSERT ON ledger_nccriticalend FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_critical_end();

-- the close or the withdrawal writes it in its own step (AFTER triggers run in name order: after 'chain', so the CAR's end comes first)
CREATE FUNCTION imi_nc_critical_end() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE why text;
BEGIN
  IF TG_TABLE_NAME = 'ledger_ncreview' THEN
    IF NEW.outcome NOT IN ('accepted', 'closed_no_reply') THEN
      RETURN NULL;
    END IF;
    why := NEW.outcome;
  ELSE
    why := 'withdrawn';
  END IF;
  IF imi_car_critical_open_by_correction(NEW.nc_id) THEN
    INSERT INTO ledger_nccriticalend (end_id, nc_id, record_id, cause, reason, recorded_at)
    SELECT gen_random_uuid(), n.nc_id, n.record_id, why, '', now() FROM ledger_nonconformance n WHERE n.nc_id = NEW.nc_id
    ON CONFLICT (nc_id) DO NOTHING;
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER critical_end AFTER INSERT ON ledger_ncreview FOR EACH ROW EXECUTE FUNCTION imi_nc_critical_end();
CREATE TRIGGER critical_end AFTER INSERT ON ledger_ncwithdrawal FOR EACH ROW EXECUTE FUNCTION imi_nc_critical_end();

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_nccriticalend FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_nccriticalend FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
INSERT INTO imi_chain_source VALUES ('nc_critical_end', 'ledger_nccriticalend', 'end_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_nccriticalend FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('nc_critical_end', 'end_id');
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS chain ON ledger_nccriticalend;
ALTER TABLE imi_chain_source DISABLE TRIGGER no_change;
DELETE FROM imi_chain_source WHERE event_type = 'nc_critical_end';
ALTER TABLE imi_chain_source ENABLE TRIGGER no_change;
DROP TRIGGER IF EXISTS no_truncate ON ledger_nccriticalend;
DROP TRIGGER IF EXISTS no_change ON ledger_nccriticalend;
DROP TRIGGER IF EXISTS critical_end ON ledger_ncwithdrawal;
DROP TRIGGER IF EXISTS critical_end ON ledger_ncreview;
DROP TRIGGER IF EXISTS guard_nc_critical_end ON ledger_nccriticalend;
DROP FUNCTION IF EXISTS imi_nc_critical_end();
DROP FUNCTION IF EXISTS imi_guard_nc_critical_end();
DROP FUNCTION IF EXISTS imi_car_critical_open_by_correction(uuid);
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0120_nc_critical_end")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
