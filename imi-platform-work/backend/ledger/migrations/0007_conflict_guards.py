"""Item 13 in the database: conflicts, settlements and history are append-only; a settlement is chained; ONLY a person
whose current role carries 'conflict.settle' for this abattoir (the regional manager) may settle (IMI17)."""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_person_may(p uuid, perm text, ab uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM people_assignment a
      JOIN people_rolepermission rp ON rp.role_id = a.role_id AND rp.permission = perm
      JOIN people_person pp ON pp.person_id = a.person_id AND pp.active
      JOIN people_abattoir x ON x.abattoir_id = ab
     WHERE a.person_id = p
       AND (a.valid_from IS NULL OR a.valid_from <= (now() AT TIME ZONE 'Africa/Johannesburg')::date)
       AND (a.valid_to IS NULL OR a.valid_to >= (now() AT TIME ZONE 'Africa/Johannesburg')::date)
       AND (a.scope_type = 'national' OR (a.scope_type = 'province' AND a.scope_value = x.province)
            OR (a.scope_type = 'abattoir' AND a.scope_value = x.code))) $$;

CREATE FUNCTION imi_guard_settlement() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE ab uuid;
BEGIN
  SELECT abattoir_id INTO ab FROM ledger_dailyrecord WHERE record_id = NEW.record_id;
  IF NOT imi_person_may(NEW.settled_by_id, 'conflict.settle', ab) THEN
    RAISE EXCEPTION 'only the regional manager of this abattoir may settle a conflict' USING ERRCODE = 'IMI17';
  END IF;
  NEW.settled_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER guard_settlement BEFORE INSERT ON ledger_conflictsettlement FOR EACH ROW EXECUTE FUNCTION imi_guard_settlement();

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_conflictcase FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_conflictcase FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_conflictsettlement FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_conflictsettlement FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON ledger_historyentry FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON ledger_historyentry FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

INSERT INTO imi_chain_source VALUES ('conflict_settlement', 'ledger_conflictsettlement', 'case_id');
CREATE TRIGGER chain AFTER INSERT ON ledger_conflictsettlement FOR EACH ROW EXECUTE FUNCTION imi_chain_trigger('conflict_settlement', 'case_id');
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0006_conflictcase_historyentry_conflictsettlement")]
    operations = [migrations.RunSQL(SQL, migrations.RunSQL.noop)]
