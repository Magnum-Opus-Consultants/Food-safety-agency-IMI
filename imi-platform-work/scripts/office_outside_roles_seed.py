"""LOCAL / INVENTED ONLY: practice logins for the office website's outside roles (Louis's design: PEO, NEO, industry).
Run: python manage.py shell -c "exec(open('../scripts/office_outside_roles_seed.py').read())"   Refuses a database that is not invented."""
from people.models import Assignment, DatabaseKind, Person
assert DatabaseKind.objects.filter(kind="invented").exists(), "not an invented-data database"
for login, display, role, st, sv in [("peo", "Pieter PEO (practice)", "peo", "province", "Province North (practice)"),
                                     ("neo", "Nandi NEO (practice)", "neo", "national", ""),
                                     ("ind", "Industry user, Abattoir Alpha (practice)", "industry", "abattoir", "PR-ALPHA")]:
    p = Person.objects.filter(login_name__iexact=login).first() or Person.create_with_user(login, display, password=login + "1", is_invented=True)
    Assignment.objects.get_or_create(person=p, role_id=role, scope_type=st, scope_value=sv)
    print("practice login:", login, "password:", login + "1", "->", role, st, sv)
