"""Hygiene (HAS) tab (Louis's office design, More > Hygiene (HAS)): who may read and enter audits, and the database's own guard.

Permissions (the design's ROLES: head office and the regional manager change things; the PEO and the NEO are read-only; industry sees only
its own abattoir and answers its own corrective actions):
- 'has.read'  : ho, imi_manager, ceo, rm, arm, peo, neo, industry, veterinarian (each in its own scope: people.scope)
- 'has.write' : ho, imi_manager, rm, arm (enter an audit typed from the HAS report, correct one, withdraw one)
The CEO reads but does not write (people/0112: sees everything, decides nothing, an assumption until Louis rules otherwise).

The database refuses to delete an audit or a category score, to change a score, and to change an audit except to withdraw it once
(who, when and why). A correction is a NEW audit that names the one it replaces.
"""
from django.db import migrations

READ = ["ho", "imi_manager", "ceo", "rm", "arm", "peo", "neo", "industry", "veterinarian"]
WRITE = ["ho", "imi_manager", "rm", "arm"]

GUARD = """
CREATE OR REPLACE FUNCTION has_audit_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'has: an audit is never deleted (withdraw it with a reason)';
  END IF;
  IF OLD.withdrawn_at IS NOT NULL THEN
    RAISE EXCEPTION 'has: a withdrawn audit is never changed';
  END IF;
  IF (NEW.audit_id, NEW.abattoir_id, NEW.form_code, NEW.audit_date, NEW.assessor, NEW.verified_by, NEW.source_reference, NEW.origin,
      NEW.final_score, NEW.rating, NEW.entered_by_id, NEW.entered_note, NEW.entered_at, NEW.replaces_id, NEW.change_reason)
     IS DISTINCT FROM
     (OLD.audit_id, OLD.abattoir_id, OLD.form_code, OLD.audit_date, OLD.assessor, OLD.verified_by, OLD.source_reference, OLD.origin,
      OLD.final_score, OLD.rating, OLD.entered_by_id, OLD.entered_note, OLD.entered_at, OLD.replaces_id, OLD.change_reason) THEN
    RAISE EXCEPTION 'has: an audit is never changed (enter a correction that replaces it)';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER has_audit_guard BEFORE UPDATE OR DELETE ON has_hasaudit FOR EACH ROW EXECUTE FUNCTION has_audit_guard();

CREATE OR REPLACE FUNCTION has_score_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'has: a category score is never changed or deleted (enter a correction of the audit)';
END $$;
CREATE TRIGGER has_score_guard BEFORE UPDATE OR DELETE ON has_hascategoryscore FOR EACH ROW EXECUTE FUNCTION has_score_guard();
"""
UNGUARD = """
DROP TRIGGER IF EXISTS has_score_guard ON has_hascategoryscore; DROP FUNCTION IF EXISTS has_score_guard();
DROP TRIGGER IF EXISTS has_audit_guard ON has_hasaudit; DROP FUNCTION IF EXISTS has_audit_guard();
"""


def add(apps, schema_editor):
    RolePermission = apps.get_model("people", "RolePermission")
    AppRole = apps.get_model("people", "AppRole")
    have = set(AppRole.objects.values_list("role_code", flat=True))
    for role in READ:
        if role in have:
            RolePermission.objects.get_or_create(role_id=role, permission="has.read")
    for role in WRITE:
        if role in have:
            RolePermission.objects.get_or_create(role_id=role, permission="has.write")


def remove(apps, schema_editor):
    apps.get_model("people", "RolePermission").objects.filter(permission__in=["has.read", "has.write"]).delete()


class Migration(migrations.Migration):
    dependencies = [("has", "0001_initial"), ("people", "0121_office_roles")]
    operations = [migrations.RunSQL(GUARD, UNGUARD), migrations.RunPython(add, remove)]
