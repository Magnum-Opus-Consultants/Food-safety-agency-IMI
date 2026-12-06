"""Batch A part 2, item A14 (design addendum 11 v2.6, 2.3 step 5, 2.4, 2.6; D3, P2-1, P2-12, N3) in the database. Older migrations are
never edited: the two functions of ledger/0041 that read the checks are REPLACED here (CREATE OR REPLACE), with the vet's checks added.

`ledger_ncvetcheck`:
- of the CAR's OWN record (IMI30); typed only by a person who holds 'vet.nc_check' for that abattoir AND has a login (IMI31);
- only on an issued CAR (IMI70);
- 'not effective' always carries a new due date (CHECK, ledger/0070); round 1 or more;
- a line marked as counting must be of the CURRENT round, on a CAR neither withdrawn nor closed, and not by the FSA-staff recipient
  himself (IMI71): the program never sends such a line, the database refuses it on its own.
- server time; append-only and chained (to the CAR's day).
`ledger_nccheck` (the inspector's check): a new extra guard (no new column, no change to its rows): a line marked as counting is refused
when a counting VET check of that round already exists (IMI71): Louis's ruling, the vet's check counts over the inspector's.
`imi_car_current_round`: 1 + counting 'not effective' checks (inspector AND vet) + 'returned' reviews.
`imi_guard_nc_review`: 'accepted' of a Major or Critical needs an effective counting check of the current round by the inspector OR the
vet (the rest unchanged from ledger/0041).
NOTE FOR THE MERGE: if another part-2 branch also replaces imi_guard_nc_review or imi_car_current_round, the two bodies must be joined
by hand in the merge migration. Reversible ONLY for the A1 upgrade test (rolled-back transaction).
"""
from django.db import migrations

SQL = r"""
ALTER TABLE ledger_ncvetcheck ADD CONSTRAINT nc_vet_check_round CHECK (round_no >= 1);

CREATE OR REPLACE FUNCTION imi_car_current_round(nc uuid) RETURNS int LANGUAGE sql STABLE AS $$
  SELECT 1 + (SELECT count(*) FROM ledger_nccheck c WHERE c.nc_id = nc AND c.counts AND NOT c.effective)::int
           + (SELECT count(*) FROM ledger_ncvetcheck v WHERE v.nc_id = nc AND v.counts AND NOT v.effective)::int
           + (SELECT count(*) FROM ledger_ncreview r WHERE r.nc_id = nc AND r.outcome = 'returned')::int $$;

CREATE FUNCTION imi_guard_nc_vet_check() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE ab uuid;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM ledger_nonconformance n WHERE n.nc_id = NEW.nc_id AND n.record_id = NEW.record_id) THEN
    RAISE EXCEPTION 'a CAR step needs the non-conformance of this record' USING ERRCODE = 'IMI30';
  END IF;
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NOT imi_person_may_login(NEW.vet_id, 'vet.nc_check', ab) THEN
    RAISE EXCEPTION 'only a signed-in vet of this abattoir checks a CAR on the vet page' USING ERRCODE = 'IMI31';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM ledger_ncissue i WHERE i.nc_id = NEW.nc_id) THEN
    RAISE EXCEPTION 'the vet checks a CAR only after it was issued' USING ERRCODE = 'IMI70';
  END IF;
  IF NEW.counts AND (NEW.round_no <> imi_car_current_round(NEW.nc_id)
                     OR EXISTS (SELECT 1 FROM ledger_ncwithdrawal w WHERE w.nc_id = NEW.nc_id)
                     OR EXISTS (SELECT 1 FROM ledger_ncreview r WHERE r.nc_id = NEW.nc_id AND r.outcome IN ('accepted', 'closed_no_reply'))
                     OR NEW.vet_id IS NOT DISTINCT FROM imi_car_recipient_person(NEW.nc_id)) THEN
    RAISE EXCEPTION 'a counting check is of the current round of an open CAR, never by its recipient' USING ERRCODE = 'IMI71';
  END IF;
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_nc_vet_check BEFORE INSERT ON ledger_ncvetcheck FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_vet_check();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_ncvetcheck FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_ncvetcheck FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
INSERT INTO imi_chain_source VALUES ('nc_vet_check', 'ledger_ncvetcheck', 'check_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_ncvetcheck FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('nc_vet_check', 'check_id');

CREATE FUNCTION imi_guard_nc_check_vet_first() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.counts AND EXISTS (SELECT 1 FROM ledger_ncvetcheck v WHERE v.nc_id = NEW.nc_id AND v.round_no = NEW.round_no AND v.counts) THEN
    RAISE EXCEPTION 'the vet''s check of this round counts: the inspector''s cannot' USING ERRCODE = 'IMI71';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_nc_check_vet_first BEFORE INSERT ON ledger_nccheck FOR EACH ROW EXECUTE FUNCTION imi_guard_nc_check_vet_first();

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
    IF n.level <> 'Minor' AND NOT EXISTS (SELECT 1 FROM ledger_nccheck c WHERE c.nc_id = NEW.nc_id AND c.round_no = NEW.round_no
                                                AND c.counts AND c.effective)
                          AND NOT EXISTS (SELECT 1 FROM ledger_ncvetcheck v WHERE v.nc_id = NEW.nc_id AND v.round_no = NEW.round_no
                                                AND v.counts AND v.effective)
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

REVERSE = r"""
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

CREATE OR REPLACE FUNCTION imi_car_current_round(nc uuid) RETURNS int LANGUAGE sql STABLE AS $$
  SELECT 1 + (SELECT count(*) FROM ledger_nccheck c WHERE c.nc_id = nc AND c.counts AND NOT c.effective)::int
           + (SELECT count(*) FROM ledger_ncreview r WHERE r.nc_id = nc AND r.outcome = 'returned')::int $$;

DROP TRIGGER IF EXISTS guard_nc_check_vet_first ON ledger_nccheck;
DROP FUNCTION IF EXISTS imi_guard_nc_check_vet_first();
DROP TRIGGER IF EXISTS chain ON ledger_ncvetcheck;
ALTER TABLE imi_chain_source DISABLE TRIGGER no_change;
DELETE FROM imi_chain_source WHERE event_type = 'nc_vet_check';
ALTER TABLE imi_chain_source ENABLE TRIGGER no_change;
DROP TRIGGER IF EXISTS no_truncate ON ledger_ncvetcheck;
DROP TRIGGER IF EXISTS no_change ON ledger_ncvetcheck;
DROP TRIGGER IF EXISTS guard_nc_vet_check ON ledger_ncvetcheck;
DROP FUNCTION IF EXISTS imi_guard_nc_vet_check();
ALTER TABLE ledger_ncvetcheck DROP CONSTRAINT IF EXISTS nc_vet_check_round;
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0070_nc_vet_check"), ("people", "0040_vet_nc_check_permission")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
