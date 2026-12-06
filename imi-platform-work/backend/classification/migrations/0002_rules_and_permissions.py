"""Classification and APS tab (Louis's office design, More > Classification and APS): who may read and enter returns, and the database's
own guard.

Permissions (the design's ROLES: head office and the regional manager change things; the PEO and the NEO are read-only; industry sees only
its own abattoir; the classifier's evaluation is an FSA internal record the design hides from the PEO, the NEO and industry):
- 'classification.read'             : ho, imi_manager, ceo, rm, arm, peo, neo, industry, veterinarian (each in its own scope)
- 'classification.evaluations.read' : ho, imi_manager, ceo, rm, arm
- 'classification.write'            : ho, imi_manager, rm, arm (enter a month's return, change it with a reason)
The CEO reads but does not write (people/0112: sees everything, decides nothing, an assumption until Louis rules otherwise).

The database refuses to change or delete a return: a change is a NEW return that names the one it replaces.
"""
from django.db import migrations

READ = ["ho", "imi_manager", "ceo", "rm", "arm", "peo", "neo", "industry", "veterinarian"]
EVALS = ["ho", "imi_manager", "ceo", "rm", "arm"]
WRITE = ["ho", "imi_manager", "rm", "arm"]
PERMS = ["classification.read", "classification.evaluations.read", "classification.write"]

GUARD = """
CREATE OR REPLACE FUNCTION classification_return_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'classification: a return is never changed or deleted (enter a new return that replaces it)';
END $$;
CREATE TRIGGER cls_return_guard BEFORE UPDATE OR DELETE ON classification_classificationreturn
  FOR EACH ROW EXECUTE FUNCTION classification_return_guard();
CREATE TRIGGER aps_return_guard BEFORE UPDATE OR DELETE ON classification_apsreturn
  FOR EACH ROW EXECUTE FUNCTION classification_return_guard();
"""
UNGUARD = """
DROP TRIGGER IF EXISTS aps_return_guard ON classification_apsreturn;
DROP TRIGGER IF EXISTS cls_return_guard ON classification_classificationreturn;
DROP FUNCTION IF EXISTS classification_return_guard();
"""


def add(apps, schema_editor):
    RolePermission = apps.get_model("people", "RolePermission")
    have = set(apps.get_model("people", "AppRole").objects.values_list("role_code", flat=True))
    for perm, roles in (("classification.read", READ), ("classification.evaluations.read", EVALS), ("classification.write", WRITE)):
        for role in roles:
            if role in have:
                RolePermission.objects.get_or_create(role_id=role, permission=perm)


def remove(apps, schema_editor):
    apps.get_model("people", "RolePermission").objects.filter(permission__in=PERMS).delete()


class Migration(migrations.Migration):
    dependencies = [("classification", "0001_initial"), ("people", "0121_office_roles")]
    operations = [migrations.RunSQL(GUARD, UNGUARD), migrations.RunPython(add, remove)]
