"""Who may see and change the four office tabs of this app, as the design's ROLES (IMI website mock-up, 6 Nov 2026):

- 'notes.read', 'notes.write'   Your input (FSA's internal notes area, "Louis and FSA staff"): head office, IMI manager, CEO, regional
                                manager and assistant regional manager. Hidden from the PEO, the NEO and industry (and vets).
- 'layouts.read'                Report layouts ("FSA's internal design work"): the same FSA roles.
- 'questions.read'              Questions ("Louis's open questions for the build"): head office, IMI manager and CEO only (the design
                                hides it from the regional manager as well).
- 'compliance.read'             Compliance (the legal basis, privacy, the terms of use, how figures are worked out): everyone who uses
                                the platform, the read-only Department roles and industry included, and inspectors (the terms of use
                                name them).
- 'texts.manage'                Keep the fixed texts up to date (Compliance sections, the notes from the pages, Report layouts) and the
                                Questions: head office and the IMI manager. The CEO reads them (as 0112: the CEO decides nothing until
                                Louis rules otherwise); regional managers do not keep FSA-wide texts.
The read-only roles get no write permission. Older migrations are never edited.
"""
from django.db import migrations

FSA = ["ho", "imi_manager", "ceo", "rm", "arm"]
PERMS = {
    "notes.read": FSA,
    "notes.write": FSA,
    "layouts.read": FSA,
    "questions.read": ["ho", "imi_manager", "ceo"],
    "compliance.read": FSA + ["peo", "neo", "industry", "veterinarian", "inspector"],
    "texts.manage": ["ho", "imi_manager"],
}


def add(apps, schema_editor):
    AppRole = apps.get_model("people", "AppRole")
    RolePermission = apps.get_model("people", "RolePermission")
    have = set(AppRole.objects.values_list("role_code", flat=True))
    for perm, roles in PERMS.items():
        for role in roles:
            if role in have:
                RolePermission.objects.get_or_create(role_id=role, permission=perm)


def remove(apps, schema_editor):
    apps.get_model("people", "RolePermission").objects.filter(permission__in=list(PERMS)).delete()


class Migration(migrations.Migration):
    dependencies = [("officecontent", "0002_append_only_rules"), ("people", "0121_office_roles")]
    operations = [migrations.RunPython(add, remove)]
