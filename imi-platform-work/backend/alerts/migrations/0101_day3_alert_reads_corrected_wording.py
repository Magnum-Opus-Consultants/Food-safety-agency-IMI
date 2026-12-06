"""Batch A part 2 integration (18 Nov 2026), A9 x A12: the day-3 alerts to the regional manager name the CORRECTED level and area.

alerts/0022 (A12) built the alert text from the raised non-conformance row (n.level, n.area). After the regional manager's 24-hour
correction (A9, ledger/0060-0061) that is the OLD wording, against A9's rule "the corrected level counts everywhere" (addendum 11, 2.5).
The two trigger functions are re-created here reading imi_car_wording (ledger/0061: the latest correction, else the raise); the rest of
the text is word for word alerts/0022 (never a name, never the description). Older migrations are never edited.
Reverse: the alerts/0022 bodies.
"""
from django.db import migrations

SQL = r"""
CREATE OR REPLACE FUNCTION imi_alert_on_overdue() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE; code text; rtype text; w jsonb;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  w := imi_car_wording(NEW.nc_id);
  SELECT a.code INTO code FROM ledger_dailyrecord d JOIN people_abattoir a ON a.abattoir_id = d.abattoir_id WHERE d.record_id = NEW.record_id;
  SELECT recipient_type INTO rtype FROM ledger_ncissue WHERE nc_id = NEW.nc_id;
  PERFORM imi_make_car_alert('car_overdue_day3', NEW.record_id, 'alerts_ncoverduealert', NEW.row_id,
    code || ': CAR ' || n.car_number || ' OVERDUE ' || NEW.days_overdue || ' day(s) (round ' || NEW.round_no || ', due '
    || NEW.due_on::text || '): ' || (w ->> 'level') || ', ' || (w ->> 'area') || ', to the ' || imi_recipient_type_label(rtype)
    || '. The regional manager decides the next step; the system changes nothing.');
  RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION imi_alert_on_not_issued() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE; code text; rtype text; w jsonb;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  w := imi_car_wording(NEW.nc_id);
  SELECT a.code INTO code FROM ledger_dailyrecord d JOIN people_abattoir a ON a.abattoir_id = d.abattoir_id WHERE d.record_id = NEW.record_id;
  SELECT recipient_type INTO rtype FROM ledger_ncdetail WHERE nc_id = NEW.nc_id;
  PERFORM imi_make_car_alert('car_not_issued_day3', NEW.record_id, 'alerts_ncnotissuedalert', NEW.row_id,
    code || ': CAR ' || n.car_number || ' raised ' || (n.raised_at AT TIME ZONE 'Africa/Johannesburg')::date::text || ', NOT ISSUED for '
    || NEW.days_not_issued || ' day(s): ' || (w ->> 'level') || ', ' || (w ->> 'area') || ', to the ' || imi_recipient_type_label(rtype)
    || '. The regional manager may withdraw it or close it without reply; the system changes nothing.');
  RETURN NULL;
END $$;
"""

REVERSE = r"""
CREATE OR REPLACE FUNCTION imi_alert_on_overdue() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE; code text; rtype text;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  SELECT a.code INTO code FROM ledger_dailyrecord d JOIN people_abattoir a ON a.abattoir_id = d.abattoir_id WHERE d.record_id = NEW.record_id;
  SELECT recipient_type INTO rtype FROM ledger_ncissue WHERE nc_id = NEW.nc_id;
  PERFORM imi_make_car_alert('car_overdue_day3', NEW.record_id, 'alerts_ncoverduealert', NEW.row_id,
    code || ': CAR ' || n.car_number || ' OVERDUE ' || NEW.days_overdue || ' day(s) (round ' || NEW.round_no || ', due '
    || NEW.due_on::text || '): ' || n.level || ', ' || n.area || ', to the ' || imi_recipient_type_label(rtype)
    || '. The regional manager decides the next step; the system changes nothing.');
  RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION imi_alert_on_not_issued() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n ledger_nonconformance%ROWTYPE; code text; rtype text;
BEGIN
  SELECT * INTO n FROM ledger_nonconformance WHERE nc_id = NEW.nc_id;
  SELECT a.code INTO code FROM ledger_dailyrecord d JOIN people_abattoir a ON a.abattoir_id = d.abattoir_id WHERE d.record_id = NEW.record_id;
  SELECT recipient_type INTO rtype FROM ledger_ncdetail WHERE nc_id = NEW.nc_id;
  PERFORM imi_make_car_alert('car_not_issued_day3', NEW.record_id, 'alerts_ncnotissuedalert', NEW.row_id,
    code || ': CAR ' || n.car_number || ' raised ' || (n.raised_at AT TIME ZONE 'Africa/Johannesburg')::date::text || ', NOT ISSUED for '
    || NEW.days_not_issued || ' day(s): ' || n.level || ', ' || n.area || ', to the ' || imi_recipient_type_label(rtype)
    || '. The regional manager may withdraw it or close it without reply; the system changes nothing.');
  RETURN NULL;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("alerts", "0100_merge_a11_a12_and_fable_fixes"), ("ledger", "0102_join_review_guard_a9_a14")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
