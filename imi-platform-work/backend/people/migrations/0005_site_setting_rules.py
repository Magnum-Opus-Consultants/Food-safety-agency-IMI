"""Form v2 (design addendum 08 3.2, R20; Louis Q2 of 14 Nov 2026): the site reading numbers in the database. Older migrations are never edited.
- New permission site.settings.write for the regional manager (rm) and head office (ho) ONLY. Never the inspector.
- A line needs a reason; only a person holding site.settings.write for that abattoir may write it (IMI17); server time; append-only.
NOT REVERSIBLE on purpose (reverse_sql=None)."""
from django.db import migrations

SQL = r"""
ALTER TABLE people_siteitemsetting ADD CONSTRAINT site_setting_reason_required CHECK (length(btrim(reason)) > 0);

CREATE FUNCTION imi_guard_site_setting() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NOT imi_person_may(NEW.set_by_id, 'site.settings.write', NEW.abattoir_id) THEN
    RAISE EXCEPTION 'only the regional manager or head office sets an abattoir''s reading numbers' USING ERRCODE = 'IMI17';
  END IF;
  NEW.set_at := clock_timestamp();      -- the real moment (two lines in one transaction still keep their order)
  RETURN NEW;
END $$;
CREATE TRIGGER guard_site_setting BEFORE INSERT ON people_siteitemsetting FOR EACH ROW EXECUTE FUNCTION imi_guard_site_setting();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE ON people_siteitemsetting FOR EACH ROW EXECUTE FUNCTION imi_refuse_change();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON people_siteitemsetting FOR EACH STATEMENT EXECUTE FUNCTION imi_refuse_change();
"""


def add_permission(apps, schema_editor):
    RolePermission = apps.get_model("people", "RolePermission")
    for role in ("rm", "ho"):
        RolePermission.objects.get_or_create(role_id=role, permission="site.settings.write")


class Migration(migrations.Migration):
    dependencies = [("people", "0004_site_item_setting"), ("ledger", "0007_conflict_guards"), ("formdefs", "0002_freeze_published")]
    operations = [migrations.RunSQL(SQL, reverse_sql=None), migrations.RunPython(add_permission, migrations.RunPython.noop)]
