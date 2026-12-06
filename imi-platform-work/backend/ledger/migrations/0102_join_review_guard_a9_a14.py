"""Batch A part 2 integration (18 Nov 2026), merge hazard 1: ONE migration that re-creates the two functions both part-2 lines replace,
with BOTH changes joined. Older migrations are never edited.

- ledger/0061 (A9) replaced imi_guard_nc_review so the check-on-site rule reads the CORRECTED level: imi_car_level(NEW.nc_id) instead of
  n.level.
- ledger/0071 (A14) replaced imi_guard_nc_review so a counting effective VET check of the current round also satisfies "a Major or
  Critical needs an effective check on site", and imi_car_current_round so a counting vet 'not effective' starts a new round.
Merged side by side, Django applies one of them last and the other rule is lost without a sound (the test
ledger/tests/test_merge_joined_review_guard.py fails on the A9 rule in this graph). Here: A14's body with A9's one change, word for word
otherwise; imi_car_current_round is A14's (A9 did not change it). Every rule of ledger/0041 stays. The Fable-fix rules (ledger/0090-0093:
recipient type and own CAR at issue, returned needs a reply, no counting check before the issue, no due change on a closed CAR) are their
OWN trigger functions and are not touched.
Reverse: no operation. With this step undone, 0061 and 0071 are both still applied and the joined body stays correct for them; a further
step back runs 0071's and 0061's own reverses, which restore the ledger/0041 bodies.
"""
from django.db import migrations

SQL = r"""
CREATE OR REPLACE FUNCTION imi_car_current_round(nc uuid) RETURNS int LANGUAGE sql STABLE AS $$
  SELECT 1 + (SELECT count(*) FROM ledger_nccheck c WHERE c.nc_id = nc AND c.counts AND NOT c.effective)::int
           + (SELECT count(*) FROM ledger_ncvetcheck v WHERE v.nc_id = nc AND v.counts AND NOT v.effective)::int
           + (SELECT count(*) FROM ledger_ncreview r WHERE r.nc_id = nc AND r.outcome = 'returned')::int $$;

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
    IF imi_car_level(NEW.nc_id) <> 'Minor' AND NOT EXISTS (SELECT 1 FROM ledger_nccheck c WHERE c.nc_id = NEW.nc_id AND c.round_no = NEW.round_no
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


class Migration(migrations.Migration):
    dependencies = [("ledger", "0101_merge_a14"), ("people", "0100_merge_a9_and_a14")]
    operations = [migrations.RunSQL(SQL, migrations.RunSQL.noop)]
