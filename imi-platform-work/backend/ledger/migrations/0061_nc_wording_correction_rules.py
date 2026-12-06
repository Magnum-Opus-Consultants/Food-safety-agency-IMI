"""Batch A part 2, item A9 (design addendum 11 v2.6, 2.3 step 8, 2.5, N2; D4, D5; Louis Q2) in the database. Older migrations are never
edited.

`ledger_ncwordingcorrection` (the regional manager's 24-hour correction of the wording AND the level):
- only by a person who holds 'nc.correct_24h' for the abattoir (the regional manager in scope) AND has a login (IMI31): the assistant
  regional manager, head office, the IMI manager and the inspector are refused;
- never the person who raised the CAR, never its FSA-staff recipient (IMI34);
- not on a withdrawn CAR (IMI35), not on a closed CAR (IMI36);
- ONLY within 24 hours of the non-conformance REACHING THE SERVER (the raise's receipt time), by SERVER time: 23 h 59 min 59 s after it
  is accepted, 24 h 00 min 00 s is refused (IMI9A). After that the CAR is withdrawn and a new one raised (Louis, Q2);
- it must change something (IMI9B); a Major or Critical needs an immediate action and every correction a reason (CHECK);
- the database writes the wording it replaced into `previous` (the hidden history), the running number and "after the issue".
`ledger_nccriticalstate` (N2): written by the database in the correction's own step: raised to Critical -> an 'open' row and the Critical
alert, ONCE per non-conformance whatever the number of rows (D4); lowered from Critical -> a 'closed' row "level corrected by the regional
manager"; the built hold and release tables are not touched.
`imi_guard_nc_review` (ledger/0041) is REPLACED only so the check-on-site rule reads the CORRECTED level (2.5: "the corrected level counts
everywhere"); everything else in it is unchanged.
Both tables append-only and chained. Reversible ONLY so the A1 upgrade test can step back to ledger 0027 in its rolled-back transaction.
"""
from django.db import migrations

REVIEW_GUARD = r"""
CREATE OR REPLACE FUNCTION imi_guard_nc_review() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE; ab uuid; rtype text; rperson uuid;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  IF NOT FOUND OR n.record_id <> NEW.record_id THEN
    RAISE EXCEPTION 'a review needs the non-conformance of this record' USING ERRCODE = 'IMI30';
  END IF;
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NOT imi_person_may_login(NEW.reviewed_by_id, CASE WHEN NEW.outcome = 'closed_no_reply' THEN 'nc.close_no_reply' ELSE 'nc.review' END, ab) THEN
    RAISE EXCEPTION 'this person may not review or close CARs of this abattoir' USING ERRCODE = 'IMI31';
  END IF;
  SELECT i.recipient_type, i.recipient_person_id INTO rtype, rperson FROM ledger_ncissue i WHERE i.nc_id = NEW.nc_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'a CAR is reviewed only after it was issued' USING ERRCODE = 'IMI36';
  END IF;
  IF NEW.reviewed_by_id = n.raised_by_id OR NEW.reviewed_by_id IS NOT DISTINCT FROM imi_car_recipient_person(NEW.nc_id) THEN
    RAISE EXCEPTION 'never the person who raised the CAR, never its recipient' USING ERRCODE = 'IMI34';
  END IF;
  IF rtype = 'fsa_staff' AND NOT (imi_person_role_in_scope(NEW.reviewed_by_id, 'rm', ab) OR imi_person_role_in_scope(NEW.reviewed_by_id, 'imi_manager', ab)) THEN
    RAISE EXCEPTION 'a CAR directed at FSA staff is closed only by the regional manager or the IMI manager' USING ERRCODE = 'IMI31';
  END IF;
  IF EXISTS (SELECT 1 FROM ledger_ncwithdrawal w WHERE w.nc_id = NEW.nc_id)
     OR EXISTS (SELECT 1 FROM ledger_ncreview r WHERE r.nc_id = NEW.nc_id AND r.outcome IN ('accepted', 'closed_no_reply')) THEN
    RAISE EXCEPTION 'the CAR is withdrawn or already closed' USING ERRCODE = 'IMI36';
  END IF;
  IF NEW.round_no <> imi_car_current_round(NEW.nc_id) THEN
    RAISE EXCEPTION 'a review is of the current round' USING ERRCODE = 'IMI36';
  END IF;
  IF NEW.outcome = 'accepted' THEN
    IF NOT EXISTS (SELECT 1 FROM ledger_ncreply y WHERE y.nc_id = NEW.nc_id AND y.round_no = NEW.round_no AND y.counts) THEN
      RAISE EXCEPTION 'accepted needs a reply of the current round' USING ERRCODE = 'IMI37';
    END IF;
    IF {LEVEL} <> 'Minor' AND NOT EXISTS (SELECT 1 FROM ledger_nccheck c WHERE c.nc_id = NEW.nc_id AND c.round_no = NEW.round_no
                                                AND c.counts AND c.effective)
       AND NOT (NEW.accepted_without_check AND rtype = 'fsa_staff') THEN
      RAISE EXCEPTION 'a Major or Critical needs an effective check on site in the current round' USING ERRCODE = 'IMI37';
    END IF;
  ELSIF NEW.accepted_without_check THEN
    RAISE EXCEPTION 'only an acceptance can be without an on-site check' USING ERRCODE = 'IMI37';
  END IF;
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
"""

SQL = r"""
ALTER TABLE ledger_ncwordingcorrection
  ADD CONSTRAINT nc_correction_reason CHECK (length(btrim(reason)) > 0),
  ADD CONSTRAINT nc_correction_description CHECK (length(btrim(description)) > 0),
  ADD CONSTRAINT nc_correction_category CHECK (length(btrim(category)) > 0),
  ADD CONSTRAINT nc_correction_immediate_action CHECK (level = 'Minor' OR length(btrim(coalesce(immediate_action, ''))) > 0);

-- the CAR's wording now: the latest correction, else the raise (with the regulation quoted from the raise details)
CREATE FUNCTION imi_car_wording(nc uuid) RETURNS jsonb LANGUAGE sql STABLE AS $$
  SELECT coalesce(
    (SELECT jsonb_build_object('area', c.area, 'category', c.category, 'level', c.level, 'description', c.description,
                               'immediate_action', c.immediate_action, 'clause', c.clause)
       FROM ledger_ncwordingcorrection c WHERE c.nc_id = nc ORDER BY c.correction_no DESC LIMIT 1),
    (SELECT jsonb_build_object('area', n.area, 'category', n.category, 'level', n.level, 'description', n.description,
                               'immediate_action', n.immediate_action, 'clause', coalesce(d.clause, ''))
       FROM ledger_nonconformance n LEFT JOIN ledger_ncdetail d ON d.nc_id = n.nc_id WHERE n.nc_id = nc)) $$;

CREATE FUNCTION imi_car_level(nc uuid) RETURNS text LANGUAGE sql STABLE AS $$ SELECT imi_car_wording(nc) ->> 'level' $$;

CREATE FUNCTION imi_guard_nc_correction() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE; ab uuid; arrived timestamptz; was jsonb;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  IF NOT FOUND OR n.record_id <> NEW.record_id THEN
    RAISE EXCEPTION 'a correction needs the non-conformance of this record' USING ERRCODE = 'IMI30';
  END IF;
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NOT imi_person_may_login(NEW.corrected_by_id, 'nc.correct_24h', ab) THEN
    RAISE EXCEPTION 'only the regional manager in scope corrects a CAR' USING ERRCODE = 'IMI31';
  END IF;
  IF NEW.corrected_by_id = n.raised_by_id OR NEW.corrected_by_id IS NOT DISTINCT FROM imi_car_recipient_person(NEW.nc_id) THEN
    RAISE EXCEPTION 'never the person who raised the CAR, never its recipient' USING ERRCODE = 'IMI34';
  END IF;
  IF EXISTS (SELECT 1 FROM ledger_ncwithdrawal w WHERE w.nc_id = NEW.nc_id) THEN
    RAISE EXCEPTION 'a withdrawn CAR is not corrected' USING ERRCODE = 'IMI35';
  END IF;
  IF EXISTS (SELECT 1 FROM ledger_ncreview r WHERE r.nc_id = NEW.nc_id AND r.outcome IN ('accepted', 'closed_no_reply')) THEN
    RAISE EXCEPTION 'a closed CAR is not corrected' USING ERRCODE = 'IMI36';
  END IF;
  SELECT received_at INTO arrived FROM ledger_messagereceipt WHERE message_id = n.message_id;
  IF arrived IS NULL OR now() >= arrived + interval '24 hours' THEN
    RAISE EXCEPTION 'the 24 hours for a correction are over: withdraw the CAR and raise a new one' USING ERRCODE = 'IMI9A';
  END IF;
  was := imi_car_wording(NEW.nc_id);
  IF was = jsonb_build_object('area', NEW.area, 'category', NEW.category, 'level', NEW.level, 'description', NEW.description,
                              'immediate_action', NEW.immediate_action, 'clause', NEW.clause) THEN
    RAISE EXCEPTION 'a correction must change something' USING ERRCODE = 'IMI9B';
  END IF;
  NEW.previous := was;
  NEW.correction_no := 1 + (SELECT count(*) FROM ledger_ncwordingcorrection c WHERE c.nc_id = NEW.nc_id);
  NEW.after_issue := EXISTS (SELECT 1 FROM ledger_ncissue i WHERE i.nc_id = NEW.nc_id);
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_nc_correction BEFORE INSERT ON ledger_ncwordingcorrection FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_correction();

-- 2.5 / N2: the level change's consequences, in the SAME step (fires after the 'chain' trigger: AFTER triggers run in name order)
CREATE FUNCTION imi_nc_correction_critical() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE was text := NEW.previous ->> 'level';
BEGIN
  IF NEW.level = 'Critical' AND was <> 'Critical' THEN
    INSERT INTO ledger_nccriticalstate (state_id, nc_id, record_id, correction_id, state, reason, recorded_at)
    VALUES (gen_random_uuid(), NEW.nc_id, NEW.record_id, NEW.correction_id, 'open', 'level raised to Critical by the regional manager', now());
    -- D4: the Critical alert is made ONCE per non-conformance (a Critical raise already made it; raised again: none)
    IF NOT EXISTS (SELECT 1 FROM alerts_alert a WHERE a.cause_table = 'ledger_nonconformance' AND a.cause_id = NEW.nc_id) THEN
      PERFORM imi_make_alert('critical_nc', NEW.record_id, 'ledger_nonconformance', NEW.nc_id, NULL);
    END IF;
  ELSIF was = 'Critical' AND NEW.level <> 'Critical' THEN
    INSERT INTO ledger_nccriticalstate (state_id, nc_id, record_id, correction_id, state, reason, recorded_at)
    VALUES (gen_random_uuid(), NEW.nc_id, NEW.record_id, NEW.correction_id, 'closed', 'level corrected by the regional manager', now());
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER critical_state AFTER INSERT ON ledger_ncwordingcorrection FOR EACH ROW EXECUTE FUNCTION imi_nc_correction_critical();

CREATE FUNCTION imi_guard_nc_critical_state() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE c ledger_ncwordingcorrection%ROWTYPE;
BEGIN
  SELECT * INTO c FROM ledger_ncwordingcorrection WHERE correction_id = NEW.correction_id;
  IF NOT FOUND OR c.nc_id <> NEW.nc_id OR c.record_id <> NEW.record_id
     OR (NEW.state = 'open') <> (c.level = 'Critical')
     OR (c.level = 'Critical') = ((c.previous ->> 'level') = 'Critical') THEN
    RAISE EXCEPTION 'Critical open changes only with a level correction to or from Critical' USING ERRCODE = 'IMI30';
  END IF;
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_nc_critical_state BEFORE INSERT ON ledger_nccriticalstate FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_critical_state();

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_ncwordingcorrection FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_ncwordingcorrection FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_nccriticalstate FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_nccriticalstate FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
INSERT INTO imi_chain_source VALUES ('nc_wording_correction', 'ledger_ncwordingcorrection', 'correction_id'),
                                    ('nc_critical_state', 'ledger_nccriticalstate', 'state_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_ncwordingcorrection FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('nc_wording_correction', 'correction_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_nccriticalstate FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('nc_critical_state', 'state_id');
""" + REVIEW_GUARD.replace("{LEVEL}", "imi_car_level(NEW.nc_id)")

REVERSE = REVIEW_GUARD.replace("{LEVEL}", "n.level") + r"""
DROP TRIGGER IF EXISTS chain ON ledger_nccriticalstate;
DROP TRIGGER IF EXISTS chain ON ledger_ncwordingcorrection;
ALTER TABLE imi_chain_source DISABLE TRIGGER no_change;
DELETE FROM imi_chain_source WHERE event_type IN ('nc_wording_correction', 'nc_critical_state');
ALTER TABLE imi_chain_source ENABLE TRIGGER no_change;
DROP TRIGGER IF EXISTS no_truncate ON ledger_nccriticalstate;
DROP TRIGGER IF EXISTS no_change ON ledger_nccriticalstate;
DROP TRIGGER IF EXISTS no_truncate ON ledger_ncwordingcorrection;
DROP TRIGGER IF EXISTS no_change ON ledger_ncwordingcorrection;
DROP TRIGGER IF EXISTS guard_nc_critical_state ON ledger_nccriticalstate;
DROP TRIGGER IF EXISTS critical_state ON ledger_ncwordingcorrection;
DROP TRIGGER IF EXISTS guard_nc_correction ON ledger_ncwordingcorrection;
DROP FUNCTION IF EXISTS imi_guard_nc_critical_state();
DROP FUNCTION IF EXISTS imi_nc_correction_critical();
DROP FUNCTION IF EXISTS imi_guard_nc_correction();
DROP FUNCTION IF EXISTS imi_car_level(uuid);
DROP FUNCTION IF EXISTS imi_car_wording(uuid);
ALTER TABLE ledger_ncwordingcorrection DROP CONSTRAINT IF EXISTS nc_correction_immediate_action, DROP CONSTRAINT IF EXISTS nc_correction_category,
  DROP CONSTRAINT IF EXISTS nc_correction_description, DROP CONSTRAINT IF EXISTS nc_correction_reason;
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0060_nc_wording_correction"), ("people", "0030_car_correct_24h_permission"),
                    ("alerts", "0011_morning_report_triggers")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
