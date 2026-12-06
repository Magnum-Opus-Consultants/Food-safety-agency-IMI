"""A published form version is FROZEN in the database (design 03 section 3 B): its items cannot be changed, deleted or
added to, and the version row itself can change only from published to retired. Drafts stay editable."""
from django.db import migrations

SQL = r"""
CREATE FUNCTION imi_form_item_freeze() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE st text;
BEGIN
  IF TG_OP IN ('UPDATE', 'DELETE') THEN
    SELECT state INTO st FROM formdefs_formversion WHERE form_version_id = OLD.form_version_id;
    IF st IN ('published', 'retired') THEN
      RAISE EXCEPTION 'form item of a % version is frozen: % refused', st, TG_OP USING ERRCODE = 'IMI02';
    END IF;
  END IF;
  IF TG_OP IN ('INSERT', 'UPDATE') THEN
    SELECT state INTO st FROM formdefs_formversion WHERE form_version_id = NEW.form_version_id;
    IF st IN ('published', 'retired') THEN
      RAISE EXCEPTION 'form item of a % version is frozen: % refused', st, TG_OP USING ERRCODE = 'IMI02';
    END IF;
  END IF;
  IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER form_item_freeze BEFORE INSERT OR UPDATE OR DELETE ON formdefs_formitem
  FOR EACH ROW EXECUTE FUNCTION imi_form_item_freeze();

CREATE FUNCTION imi_form_version_freeze() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF OLD.state IN ('published', 'retired') THEN
      RAISE EXCEPTION 'a % form version cannot be deleted', OLD.state USING ERRCODE = 'IMI02';
    END IF;
    RETURN OLD;
  END IF;
  IF OLD.state = 'retired' THEN
    RAISE EXCEPTION 'a retired form version is frozen' USING ERRCODE = 'IMI02';
  END IF;
  IF OLD.state = 'published' THEN
    IF NOT (NEW.state = 'retired'
            AND NEW.form_version_id = OLD.form_version_id AND NEW.form_code = OLD.form_code AND NEW.version_no = OLD.version_no
            AND NEW.placeholder = OLD.placeholder AND NEW.source_document = OLD.source_document AND NEW.content_hash = OLD.content_hash
            AND NEW.signed_off_by IS NOT DISTINCT FROM OLD.signed_off_by AND NEW.signed_off_on IS NOT DISTINCT FROM OLD.signed_off_on
            AND NEW.published_at IS NOT DISTINCT FROM OLD.published_at) THEN
      RAISE EXCEPTION 'a published form version is frozen: only published -> retired is allowed' USING ERRCODE = 'IMI02';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER form_version_freeze BEFORE UPDATE OR DELETE ON formdefs_formversion
  FOR EACH ROW EXECUTE FUNCTION imi_form_version_freeze();
-- Used by every append-only table from here on (design section 3, guard 1).
CREATE FUNCTION imi_refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'append-only: % on % is refused', TG_OP, TG_TABLE_NAME USING ERRCODE = 'IMI01'; END $$;
CREATE TRIGGER form_no_truncate BEFORE TRUNCATE ON formdefs_formitem FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER form_version_no_truncate BEFORE TRUNCATE ON formdefs_formversion FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS form_no_truncate ON formdefs_formitem;
DROP TRIGGER IF EXISTS form_version_no_truncate ON formdefs_formversion;
DROP FUNCTION IF EXISTS imi_refuse_change();
DROP TRIGGER IF EXISTS form_version_freeze ON formdefs_formversion;
DROP TRIGGER IF EXISTS form_item_freeze ON formdefs_formitem;
DROP FUNCTION IF EXISTS imi_form_version_freeze();
DROP FUNCTION IF EXISTS imi_form_item_freeze();
"""


class Migration(migrations.Migration):
    dependencies = [("formdefs", "0001_initial")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
