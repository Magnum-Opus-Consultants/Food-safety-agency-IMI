"""Real sign-in S2 (Louis, 19 Nov 2026, on who manages whose account: "regional managers/assistant regional managers - inspectors; imi
manager - all and ceo - everyone"). Older migrations are never edited.

- New role 'ceo': sees everything (the read permissions of head office, national) and manages every account. It does NOT approve or
  correct CARs, decide corrections, acknowledge alerts or set site numbers (an ASSUMPTION until Louis rules otherwise).
- 'accounts.manage': assistant regional manager, regional manager, IMI manager, CEO. WHOM each may manage is decided in the program
  (people.accounts: rm and arm inspectors in their own province only; the IMI manager everyone but the CEO; the CEO everyone; nobody
  himself). Head office reads the accounts but manages none.
"""
from django.db import migrations

CEO = ("ceo", "Chief executive officer (sees everything, manages every account)")
CEO_PERMS = ["setup.read", "form.read", "record.read", "ledger.read", "alert.read", "accounts.read", "accounts.manage"]
MANAGE = ["arm", "rm", "imi_manager"]


def add(apps, schema_editor):
    AppRole = apps.get_model("people", "AppRole")
    RolePermission = apps.get_model("people", "RolePermission")
    AppRole.objects.get_or_create(role_code=CEO[0], defaults={"label": CEO[1]})
    for perm in CEO_PERMS:
        RolePermission.objects.get_or_create(role_id="ceo", permission=perm)
    for role in MANAGE:
        RolePermission.objects.get_or_create(role_id=role, permission="accounts.manage")


def remove(apps, schema_editor):
    RolePermission = apps.get_model("people", "RolePermission")
    RolePermission.objects.filter(role_id="ceo").delete()
    RolePermission.objects.filter(permission="accounts.manage").delete()
    apps.get_model("people", "AppRole").objects.filter(role_code="ceo").delete()


class Migration(migrations.Migration):
    dependencies = [("people", "0111_accounts_read_permission")]
    operations = [migrations.RunPython(add, remove)]
