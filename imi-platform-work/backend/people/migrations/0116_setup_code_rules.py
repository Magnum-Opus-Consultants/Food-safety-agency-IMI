"""Real sign-in S3 (design 19 Nov 2026, 2.5 and 2.9): the set-up codes' database rules.

- Never deleted (DELETE, TRUNCATE refused). The only change allowed: used_at OR cancelled_at set once, from empty; nothing else.
- Every code given, used or cancelled writes its account history line (never the code or its hash).
"""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_setup_code_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.code_id IS DISTINCT FROM OLD.code_id OR NEW.person_id IS DISTINCT FROM OLD.person_id OR NEW.code_hash IS DISTINCT FROM OLD.code_hash
     OR NEW.issued_by_id IS DISTINCT FROM OLD.issued_by_id OR NEW.issued_at IS DISTINCT FROM OLD.issued_at
     OR NEW.expires_at IS DISTINCT FROM OLD.expires_at
     OR (OLD.used_at IS NOT NULL AND NEW.used_at IS DISTINCT FROM OLD.used_at)
     OR (OLD.cancelled_at IS NOT NULL AND NEW.cancelled_at IS DISTINCT FROM OLD.cancelled_at) THEN
    RAISE EXCEPTION 'a set-up code is never changed: it is only used or cancelled, once' USING ERRCODE = 'IMI01';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard BEFORE UPDATE ON people_setupcode FOR EACH ROW EXECUTE FUNCTION imi_setup_code_guard();
CREATE TRIGGER no_delete BEFORE DELETE ON people_setupcode FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON people_setupcode FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

CREATE FUNCTION imi_setup_code_history() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    PERFORM imi_write_account_event(NEW.person_id, 'setup_code_given',
            jsonb_build_object('code_id', NEW.code_id, 'issued_by', NEW.issued_by_id, 'expires_at', NEW.expires_at));
  ELSIF NEW.used_at IS NOT NULL AND OLD.used_at IS NULL THEN
    PERFORM imi_write_account_event(NEW.person_id, 'setup_code_used', jsonb_build_object('code_id', NEW.code_id));
  ELSIF NEW.cancelled_at IS NOT NULL AND OLD.cancelled_at IS NULL THEN
    PERFORM imi_write_account_event(NEW.person_id, 'setup_code_cancelled', jsonb_build_object('code_id', NEW.code_id));
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER history AFTER INSERT OR UPDATE ON people_setupcode FOR EACH ROW EXECUTE FUNCTION imi_setup_code_history();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS history ON people_setupcode; DROP FUNCTION IF EXISTS imi_setup_code_history();
DROP TRIGGER IF EXISTS guard ON people_setupcode; DROP TRIGGER IF EXISTS no_delete ON people_setupcode;
DROP TRIGGER IF EXISTS no_truncate ON people_setupcode; DROP FUNCTION IF EXISTS imi_setup_code_guard();
"""


class Migration(migrations.Migration):
    dependencies = [("people", "0115_setupcode")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
