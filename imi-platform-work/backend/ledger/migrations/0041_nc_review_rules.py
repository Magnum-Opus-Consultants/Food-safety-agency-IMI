"""Batch A part 1, item A8 (design addendum 11 v2.5, 2.3 steps 6, 11, 2.3.1, 2.4; D2 + Q1; Q4; R5-D1; Louis's second sheet answers 1
and 2) in the database. Older migrations are never edited.

`ledger_ncreview`:
- the CAR is issued, not withdrawn and not closed (IMI36); `round_no` is the CURRENT round (1 + every counting 'not effective' check +
  every 'returned' review) (IMI36);
- the reviewer holds 'nc.review' (accepted, returned) or 'nc.close_no_reply' (closed without reply) for the abattoir AND has a login
  (IMI31); never the person who raised it, never the FSA-staff recipient (IMI34);
- a CAR directed at FSA staff: only the regional manager in scope or the IMI manager (Louis, second sheet answer 1) (IMI31);
- 'accepted': the current round has a counting reply; for Major and Critical also an effective counting check in this round, OR (FSA-staff
  recipient only) 'accepted without on-site check' with a written review text (R5-D1) (IMI37);
- 'returned' and 'closed_no_reply' need a written reason; 'returned' a new due date (CHECK).
Server time. Append-only and chained. Reversible ONLY for the A1 upgrade test (rolled-back transaction).
"""
from django.db import migrations

SQL = r"""
ALTER TABLE ledger_ncreview
  ADD CONSTRAINT nc_review_reason CHECK (outcome = 'accepted' OR length(btrim(review_text)) > 0),
  ADD CONSTRAINT nc_review_without_check_reason CHECK (NOT accepted_without_check OR (outcome = 'accepted' AND length(btrim(review_text)) > 0));

CREATE FUNCTION imi_car_current_round(nc uuid) RETURNS int LANGUAGE sql STABLE AS $$
  SELECT 1 + (SELECT count(*) FROM ledger_nccheck c WHERE c.nc_id = nc AND c.counts AND NOT c.effective)::int
           + (SELECT count(*) FROM ledger_ncreview r WHERE r.nc_id = nc AND r.outcome = 'returned')::int $$;

CREATE FUNCTION imi_person_role_in_scope(p uuid, role text, ab uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM people_assignment a
      JOIN people_person pp ON pp.person_id = a.person_id AND pp.active AND pp.has_login
      JOIN people_abattoir x ON x.abattoir_id = ab
     WHERE a.person_id = p AND a.role_id = role
       AND (a.valid_from IS NULL OR a.valid_from <= (now() AT TIME ZONE 'Africa/Johannesburg')::date)
       AND (a.valid_to IS NULL OR a.valid_to >= (now() AT TIME ZONE 'Africa/Johannesburg')::date)
       AND (a.scope_type = 'national' OR (a.scope_type = 'province' AND a.scope_value = x.province)
            OR (a.scope_type = 'abattoir' AND a.scope_value = x.code))) $$;

CREATE FUNCTION imi_guard_nc_review() RETURNS trigger LANGUAGE plpgsql AS $$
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
    IF n.level <> 'Minor' AND NOT EXISTS (SELECT 1 FROM ledger_nccheck c WHERE c.nc_id = NEW.nc_id AND c.round_no = NEW.round_no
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
CREATE TRIGGER guard_nc_review BEFORE INSERT ON ledger_ncreview FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_review();

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_ncreview FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_ncreview FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
INSERT INTO imi_chain_source VALUES ('nc_review', 'ledger_ncreview', 'review_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_ncreview FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('nc_review', 'review_id');
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS chain ON ledger_ncreview;
ALTER TABLE imi_chain_source DISABLE TRIGGER no_change;
DELETE FROM imi_chain_source WHERE event_type = 'nc_review';
ALTER TABLE imi_chain_source ENABLE TRIGGER no_change;
DROP TRIGGER IF EXISTS no_truncate ON ledger_ncreview;
DROP TRIGGER IF EXISTS no_change ON ledger_ncreview;
DROP TRIGGER IF EXISTS guard_nc_review ON ledger_ncreview;
DROP FUNCTION IF EXISTS imi_guard_nc_review();
DROP FUNCTION IF EXISTS imi_person_role_in_scope(uuid, text, uuid);
DROP FUNCTION IF EXISTS imi_car_current_round(uuid);
ALTER TABLE ledger_ncreview DROP CONSTRAINT IF EXISTS nc_review_without_check_reason, DROP CONSTRAINT IF EXISTS nc_review_reason;
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0040_nc_review"), ("people", "0011_car_review_permissions")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
