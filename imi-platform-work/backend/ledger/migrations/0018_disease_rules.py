"""Form v2 (design addendum 08 3.5, R25, R26) in the database: the notifiable-disease steps and case numbers are append-only and chained;
a typed 'notified at' time more than 5 minutes after the server's own time is refused (IMI20); the server's own time is always the
database's. Cases above the batch size are refused by the CHECK of 0017. Older migrations are never edited.
NOT REVERSIBLE on purpose (reverse_sql=None): the append-only guards of a ledger table are not taken off by an unapply."""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_guard_disease_notification() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.notified_at IS NOT NULL AND NEW.notified_at > now() + interval '5 minutes' THEN
    RAISE EXCEPTION 'a notified-at time in the future is refused' USING ERRCODE = 'IMI20';
  END IF;
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_disease_notification BEFORE INSERT ON ledger_diseasenotification FOR EACH ROW EXECUTE FUNCTION imi_guard_disease_notification();

CREATE FUNCTION imi_server_time_recorded_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  NEW.recorded_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER server_time BEFORE INSERT ON ledger_diseasereport FOR EACH ROW EXECUTE FUNCTION imi_server_time_recorded_at();

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_diseasenotification FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_diseasenotification FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_diseasereport FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_diseasereport FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

INSERT INTO imi_chain_source VALUES
  ('disease_notification', 'ledger_diseasenotification', 'notification_id'),
  ('disease_report', 'ledger_diseasereport', 'report_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_diseasenotification FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('disease_notification', 'notification_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_diseasereport FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('disease_report', 'report_id');
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0017_disease_steps_and_case_numbers")]
    operations = [migrations.RunSQL(SQL, reverse_sql=None)]
