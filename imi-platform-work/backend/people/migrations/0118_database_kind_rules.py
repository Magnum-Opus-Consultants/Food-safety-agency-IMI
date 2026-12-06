"""Real sign-in S5 (design 19 Nov 2026, 2.11; Louis 19 Nov 2026: real and made-up rows never in one database).

1. The mark is set ONCE (one row, id 1) and never changed or removed (UPDATE, DELETE, TRUNCATE refused). Setting it writes an account
   history line ('database_marked').
2. people_person and people_abattoir: a row whose is_invented does not fit the mark is REFUSED when it is written (insert, or a change
   of is_invented). A database with no mark takes no person and no abattoir at all: the mark comes first.
3. A database that already holds people or abattoirs, ALL made up (an existing development or practice database), is marked
   'invented' here. An empty database stays unmarked (seed_invented, practice_seed, the test runner or set_database_kind mark it).
   A database holding real rows, or a mix, is left unmarked: a person must look at it.
"""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_database_kind() RETURNS text LANGUAGE sql STABLE AS $$ SELECT kind FROM people_databasekind WHERE id = 1 $$;

CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON people_databasekind FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON people_databasekind FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();

CREATE FUNCTION imi_database_kind_history() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM imi_write_account_event(NULL, 'database_marked', jsonb_build_object('kind', NEW.kind, 'set_by', NEW.set_by));
  RETURN NULL;
END $$;
CREATE TRIGGER history AFTER INSERT ON people_databasekind FOR EACH ROW EXECUTE FUNCTION imi_database_kind_history();

CREATE FUNCTION imi_kind_check() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE k text := imi_database_kind();
BEGIN
  IF k IS NULL THEN
    RAISE EXCEPTION 'this database is not yet marked real or made-up: mark it first (set_database_kind, seed_invented)'
      USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.is_invented AND k = 'real' THEN
    RAISE EXCEPTION 'refused: a made-up row cannot go into a database of real people (%)', TG_TABLE_NAME USING ERRCODE = 'check_violation';
  END IF;
  IF NOT NEW.is_invented AND k = 'invented' THEN
    RAISE EXCEPTION 'refused: a real row cannot go into a database of made-up people (%)', TG_TABLE_NAME USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER kind_check BEFORE INSERT OR UPDATE OF is_invented ON people_person FOR EACH ROW EXECUTE FUNCTION imi_kind_check();
CREATE TRIGGER kind_check BEFORE INSERT OR UPDATE OF is_invented ON people_abattoir FOR EACH ROW EXECUTE FUNCTION imi_kind_check();

INSERT INTO people_databasekind (id, kind, set_at, set_by)
SELECT 1, 'invented', now(), 'migration people/0118: every existing person and abattoir was made up'
WHERE (EXISTS (SELECT 1 FROM people_person) OR EXISTS (SELECT 1 FROM people_abattoir))
  AND NOT EXISTS (SELECT 1 FROM people_person WHERE NOT is_invented)
  AND NOT EXISTS (SELECT 1 FROM people_abattoir WHERE NOT is_invented);
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS kind_check ON people_person; DROP TRIGGER IF EXISTS kind_check ON people_abattoir;
DROP FUNCTION IF EXISTS imi_kind_check();
DROP TRIGGER IF EXISTS history ON people_databasekind; DROP FUNCTION IF EXISTS imi_database_kind_history();
DROP TRIGGER IF EXISTS no_change ON people_databasekind; DROP TRIGGER IF EXISTS no_truncate ON people_databasekind;
DROP FUNCTION IF EXISTS imi_database_kind();
"""


class Migration(migrations.Migration):
    dependencies = [("people", "0117_databasekind")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
