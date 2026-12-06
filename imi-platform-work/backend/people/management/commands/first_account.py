"""The FIRST account on a new database (real sign-in S4; design 2.10; Louis 19 Nov 2026: "yes" to Ethan running it on the server with
Petrus present).

    manage.py first_account --display "<display name>" --role imi_manager|ceo [--operator "<full name>"] [--login <login name>]
    manage.py first_account ... --additional --reason "<why>"      (a further first-hand account, e.g. head office, when others exist)

- The login name (it may be the person's ID number) is ASKED FOR, hidden and twice, when --login is left out (fix batch 7, P3-1,
  Fable 23 Nov 2026), so it never lands in the shell history. An ID number typed with spaces or dashes is taken as the digits.
- Refuses when any account exists, unless --additional with a reason is given.
- Asks for the full name of the person at the keyboard (or takes --operator) and refuses an empty name. That name, the computer's user
  name and the time go into the account history ("first_account").
- Makes the person with NO usable password and shows a ONE-TIME SET-UP CODE once on the screen. The person types it on the set-up
  page with his login name and chooses his own password on the spot. The code is never a command option (so never in the shell
  history), never written to a file, never mailed. This command never shows a password: there is none to show.
"""
import getpass
import json

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from people.accounts import display_name_problem, database_is_real
from people.dbkind import current_kind
from people.history import account_change
from people.ids import login_name_problem, mask_login, normalise_digits
from people.models import Assignment, Person
from people.setupcodes import issue_code

FIRST_ROLES = ("imi_manager", "ceo")          # national, and may then make every other account on the office page
ADDITIONAL_ROLES = FIRST_ROLES + ("ho",)

BACKUP_KEY_NOTE = """
THE BACKUP KEY (decided by Louis, 19 Nov 2026): the key that locks the nightly backup of this database is held by Petrus and Louis.
It is NEVER kept on this server and never written into the program or a file here. It is typed in only when a backup is made or
restored. If either of them can no longer hold it, Louis names the second person before the next backup."""


class Command(BaseCommand):
    help = "Make the first account on a new database: no password, a one-time set-up code shown once."

    def add_arguments(self, parser):
        parser.add_argument("--login", default=None, help="the login name; better left out: it is then asked for, hidden (it may be "
                                                         "the person's ID number, and an option lands in the shell history)")
        parser.add_argument("--display", required=True, help="the name shown on screens, e.g. 'P Pool'")
        parser.add_argument("--role", required=True, choices=ADDITIONAL_ROLES)
        parser.add_argument("--operator", default=None, help="full name of the person at the keyboard (asked for if left out)")
        parser.add_argument("--additional", action="store_true", help="accounts exist already: make one more by hand (needs --reason)")
        parser.add_argument("--reason", default="", help="why (required with --additional)")

    def handle(self, *args, **o):
        operator = o["operator"] if o["operator"] is not None else input("Full name of the person at the keyboard: ")
        operator = " ".join((operator or "").split())
        if len(operator) < 3:
            raise CommandError("refused: type the FULL NAME of the person at the keyboard (it goes into the account history)")
        if o["login"] is None:
            first = getpass.getpass("Login name of the new account (it may be the ID number; not shown): ")
            again = getpass.getpass("The same login name again: ")
            if normalise_digits(first) != normalise_digits(again):
                raise CommandError("refused: the two login names differ. Nothing was made; run it again.")
            o["login"] = first
        o["login"] = normalise_digits(o["login"])
        reason = " ".join((o["reason"] or "").split())
        if current_kind() != "real":
            raise CommandError("refused: this database is not marked real. The first account goes into the real database only "
                               "(manage.py set_database_kind real --operator \"...\").")
        if Person.objects.exists():
            if not o["additional"]:
                raise CommandError("refused: accounts exist already. From now on accounts are made on the office page by a manager. "
                                   "Only for a further first-hand account: --additional --reason \"...\"")
            if len(reason) < 3:
                raise CommandError("refused: --additional needs --reason \"...\"")
        if o["role"] not in FIRST_ROLES and not o["additional"]:
            raise CommandError(f"refused: the first account is one of {', '.join(FIRST_ROLES)} (it must be able to make the others)")
        problem = login_name_problem(o["login"])
        if problem:
            raise CommandError(f"refused: {problem}")
        problem = display_name_problem(o["display"], database_is_real())
        if problem:
            raise CommandError(f"refused: {problem}")
        if Person.objects.filter(login_name__iexact=o["login"]).exists():
            raise CommandError("refused: that login name is already in use")
        who = f"{operator} (first_account on the server; computer user {getpass.getuser()})"
        why = reason or "the first account on this database"
        with account_change(None, why, who):
            p = Person.create_with_user(o["login"], o["display"].strip(), password=None, is_invented=not database_is_real())
            Assignment.objects.create(person=p, role_id=o["role"], scope_type="national", scope_value="")
            with connection.cursor() as cur:
                cur.execute("SELECT imi_write_account_event(%s, 'first_account', %s::jsonb)",
                            [p.pk, json.dumps({"operator": operator, "computer_user": getpass.getuser(), "role": o["role"],
                                               "additional": bool(o["additional"])})])
            shown, row = issue_code(p, issued_by=None, reason=why, operator=who)
        w = self.stdout.write
        w(f"Account made: {o['display'].strip()} (login {mask_login(o['login'])}), role {o['role']}, national. No password is set.")
        w("")
        w(f"ONE-TIME SET-UP CODE (shown once, works once, until {row.expires_at:%Y-%m-%d %H:%M} UTC):   {shown}")
        w("")
        w(f"Give it to {o['display'].strip()} NOW, face to face. He opens the set-up page, types his login name, this code and his OWN")
        w("new password (at least 12 characters; a few words with spaces are fine). Nobody else types it for him.")
        w("Then open his account on the office page: the history must show 'setup_code_used' ONCE, by him, minutes after 'first_account'.")
        w("If it shows a use he did not make, switch the account off and run this again with --additional.")
        w(BACKUP_KEY_NOTE)
