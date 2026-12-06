"""Louis's office website design (IMI website mock-up - DEMO COPY for Department, 6 Nov 2026, its "Viewing as" roles): three outside
roles the office website shows, each READ-ONLY unless stated. Older migrations are never edited.

- 'peo'      PEO / Department of a province (scope: province): read-only; its province's records, non-compliances, staffing and
             designations. FSA's internal evaluations are not shown (the office page hides them; no evaluation permission is given).
- 'neo'      NEO (National Executive Officer) (scope: national): read-only; all 9 provinces.
- 'industry' Industry (scope: abattoir): ONLY its own abattoir; may answer its own corrective actions (that permission is added with the
             non-compliance work, not here).
The tab-specific permissions (HAS, evaluations, designations, ...) are added by each office app's own migration.
"""
from django.db import migrations

ROLES = [
    ("peo", "PEO / Department of a province (read-only)"),
    ("neo", "NEO, National Executive Officer (read-only, all provinces)"),
    ("industry", "Industry: its own abattoir only"),
]
READ = ["setup.read", "form.read", "record.read", "ledger.read", "alert.read", "report.read"]
PERMS = {"peo": READ, "neo": READ, "industry": ["setup.read", "form.read", "record.read", "report.read"]}


def add(apps, schema_editor):
    AppRole = apps.get_model("people", "AppRole")
    RolePermission = apps.get_model("people", "RolePermission")
    for code, label in ROLES:
        AppRole.objects.get_or_create(role_code=code, defaults={"label": label})
        for perm in PERMS[code]:
            RolePermission.objects.get_or_create(role_id=code, permission=perm)


def remove(apps, schema_editor):
    RolePermission = apps.get_model("people", "RolePermission")
    AppRole = apps.get_model("people", "AppRole")
    codes = [c for c, _ in ROLES]
    RolePermission.objects.filter(role_id__in=codes).delete()
    AppRole.objects.filter(role_code__in=codes).delete()


class Migration(migrations.Migration):
    dependencies = [("people", "0120_slaughterline_line_no_rules")]
    operations = [migrations.RunPython(add, remove)]
