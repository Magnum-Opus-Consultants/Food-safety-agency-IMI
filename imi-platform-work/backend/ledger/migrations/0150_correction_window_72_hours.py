"""Louis 19 Nov 2026: correction window 72 hours (it was 24). His words: "The 24-hour correction rule ... can be longer, inspector or vet
determines this"; asked to confirm: "72 hours". The head agent's interpretation: ONE window for every CAR, counted from when FSA received the
CAR (the raise's receipt), by server time. Older migrations are never edited: this one REPLACES the guard function of ledger/0061 with the
same body and only the window (and its refusal sentence) changed to 72 hours. The program's constant is carcorrect.CORRECTION_WINDOW_HOURS;
a test checks the two agree at the boundary (71 h 59 min accepted, 72 h 00 min and 72 h 01 min refused). The permission keeps its name
'nc.correct_24h'. Nothing else of the correction rule changes (who may correct, withdraw and re-raise after the window, revisions).
"""
from django.db import migrations

SQL = r"""
CREATE OR REPLACE FUNCTION imi_guard_nc_correction() RETURNS trigger LANGUAGE plpgsql AS $$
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
  IF arrived IS NULL OR now() >= arrived + interval '72 hours' THEN
    RAISE EXCEPTION 'the 72 hours for a correction are over: withdraw the CAR and raise a new one' USING ERRCODE = 'IMI9A';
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
"""

REVERSE = r"""
CREATE OR REPLACE FUNCTION imi_guard_nc_correction() RETURNS trigger LANGUAGE plpgsql AS $$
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
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0130_inspector_check_needs_a_reply")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
