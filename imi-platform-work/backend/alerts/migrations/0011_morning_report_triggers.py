"""Batch A part 1, item A13 (design addendum 11 v2.5, A13 and B2; Louis, 12 Nov 2026) in the database. Older migrations are never edited.

The Morning report mail is queued by the DATABASE, in the same transaction as its cause, one row per ACTIVE report recipient (never the
alert recipient rules):
  - a Morning close (ledger_morningclose)                         -> kind 'closed'
  - the second signature (ledger_morningresign)                   -> kind 'updated'
  - an APPROVED correction (ledger_correctionoutcome 'approved')  -> kind 'updated'
Nothing else queues one (a page refresh, a decision, a CAR step). The development list holds ONLY the reserved test address.
Reversible ONLY for the A1 upgrade test (rolled-back transaction).
"""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_queue_report(rec uuid, k text, ctable text, cid uuid) RETURNS void LANGUAGE sql AS $$
  INSERT INTO alerts_morningreportmail (record_id, kind, cause_table, cause_id, recipient_label, recipient_address, state, attempts,
                                        next_attempt_at, created_at)
  SELECT rec, k, ctable, cid, r.label, r.address, 'queued', 0, now(), now() FROM alerts_reportrecipient r WHERE r.active $$;

CREATE FUNCTION imi_report_on_close() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN PERFORM imi_queue_report(NEW.record_id, 'closed', 'ledger_morningclose', NEW.record_id); RETURN NULL; END $$;
CREATE TRIGGER report_mail AFTER INSERT ON ledger_morningclose FOR EACH ROW EXECUTE FUNCTION imi_report_on_close();

CREATE FUNCTION imi_report_on_resign() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN PERFORM imi_queue_report(NEW.record_id, 'updated', 'ledger_morningresign', NEW.record_id); RETURN NULL; END $$;
CREATE TRIGGER report_mail AFTER INSERT ON ledger_morningresign FOR EACH ROW EXECUTE FUNCTION imi_report_on_resign();

CREATE FUNCTION imi_report_on_correction() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.outcome = 'approved' THEN
    PERFORM imi_queue_report(NEW.record_id, 'updated', 'ledger_correctionoutcome', NEW.request_id);
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER report_mail AFTER INSERT ON ledger_correctionoutcome FOR EACH ROW EXECUTE FUNCTION imi_report_on_correction();

CREATE TRIGGER no_delete BEFORE DELETE ON alerts_morningreportmail FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS no_delete ON alerts_morningreportmail;
DROP TRIGGER IF EXISTS report_mail ON ledger_correctionoutcome;
DROP TRIGGER IF EXISTS report_mail ON ledger_morningresign;
DROP TRIGGER IF EXISTS report_mail ON ledger_morningclose;
DROP FUNCTION IF EXISTS imi_report_on_correction();
DROP FUNCTION IF EXISTS imi_report_on_resign();
DROP FUNCTION IF EXISTS imi_report_on_close();
DROP FUNCTION IF EXISTS imi_queue_report(uuid, text, text, uuid);
"""

TEST_ADDRESS = "morning-report@imi-dev.invalid"


def seed(apps, schema_editor):
    """Development: ONLY the reserved test address. The pilot's three real addresses are set on the live server with Louis's word."""
    R = apps.get_model("alerts", "ReportRecipient")
    if not R.objects.exists():
        R.objects.create(label="Test address (pilot: CEO, IMI manager, operational manager)", address=TEST_ADDRESS)


def unseed(apps, schema_editor):
    apps.get_model("alerts", "ReportRecipient").objects.filter(address=TEST_ADDRESS).delete()


class Migration(migrations.Migration):
    dependencies = [("alerts", "0010_morning_report_mail"), ("ledger", "0041_nc_review_rules")]
    operations = [migrations.RunSQL(SQL, REVERSE), migrations.RunPython(seed, unseed)]
