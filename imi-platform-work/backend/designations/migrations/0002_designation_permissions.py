"""Who may see and do what on the People and designations tab and the Access page (Louis's design ROLES, and his rule of 7 Nov 2026:
"only head office and regional managers act on designations (file, copy, reminders); the PEO, the NEO and industry see the received
list and the certificate only, no submission dates or documents"). Older migrations are never edited.

- designations.read: head office, IMI manager, CEO, regional manager, assistant regional manager, PEO (its province), NEO (national),
  industry (its own abattoir only: who is on its own site). Also the shared staffing route (office/designations/staffing).
- designations.act: head office, IMI manager, regional manager, assistant regional manager (the design's 'ho' and 'rm' views). The CEO
  reads only (the same assumption as people/0112: the CEO decides nothing operational until Louis rules otherwise).
- access.read: the Access page (the role table) for every office role.
"""
from django.db import migrations

READ = ["ho", "imi_manager", "ceo", "rm", "arm", "peo", "neo", "industry"]
ACT = ["ho", "imi_manager", "rm", "arm"]
ACCESS = ["ho", "imi_manager", "ceo", "rm", "arm", "peo", "neo", "industry"]
GRANTS = [("designations.read", READ), ("designations.act", ACT), ("access.read", ACCESS)]


def add(apps, schema_editor):
    AppRole = apps.get_model("people", "AppRole")
    RolePermission = apps.get_model("people", "RolePermission")
    have = set(AppRole.objects.values_list("role_code", flat=True))
    for perm, roles in GRANTS:
        for role in roles:
            if role in have:
                RolePermission.objects.get_or_create(role_id=role, permission=perm)


def remove(apps, schema_editor):
    apps.get_model("people", "RolePermission").objects.filter(permission__in=[p for p, _ in GRANTS]).delete()


class Migration(migrations.Migration):
    dependencies = [("people", "0121_office_roles"), ("designations", "0001_initial")]
    operations = [migrations.RunPython(add, remove)]
