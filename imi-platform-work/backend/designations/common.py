"""Small shared helpers for the office apps of builder C (designations, visits): the caller, his scope, his name in a history line."""
from django.http import Http404
from rest_framework.exceptions import PermissionDenied

from people.models import Abattoir
from people.scope import abattoirs_in_scope, current_assignments, permissions_of

NO_STORE = {"Cache-Control": "no-store"}
NINE = ["Eastern Cape", "Free State", "Gauteng", "KwaZulu-Natal", "Limpopo", "Mpumalanga", "North West", "Northern Cape", "Western Cape"]
VIEW_NAME = {"ceo": "FSA head office", "imi_manager": "FSA head office", "ho": "FSA head office", "rm": "Regional manager",
             "arm": "Assistant regional manager", "peo": "PEO / Department", "neo": "NEO", "industry": "Industry"}
ORDER = ["ceo", "imi_manager", "ho", "rm", "arm", "neo", "peo", "industry"]


def person_of(request):
    p = getattr(request.user, "person", None)
    if p is None or not p.active:
        raise PermissionDenied("no active person for this sign-in")
    return p


def can(person, permission):
    return permission in permissions_of(person)


def actor_name(person):
    """'Jana IMI Manager (practice), FSA head office': the person and the widest office role he holds, for a history line."""
    roles = set(current_assignments(person).values_list("role_id", flat=True))
    for r in ORDER:
        if r in roles:
            return f"{person.display_name}, {VIEW_NAME[r]}"
    return person.display_name


def provinces_for(person, permission):
    """(all provinces to list, the provinces in the caller's view): the nine always, plus any other province an abattoir is in."""
    extra = sorted(set(Abattoir.objects.exclude(province__in=NINE).values_list("province", flat=True)))
    everything = NINE + extra
    from people.scope import roles_with
    mine = roles_with(person, permission)
    if any(a.scope_type == "national" for a in mine):
        return everything, everything
    view = set()
    for a in mine:
        if a.scope_type == "province":
            view.add(a.scope_value)
        elif a.scope_type == "abattoir":
            view.update(Abattoir.objects.filter(code=a.scope_value).values_list("province", flat=True))
    return everything, [p for p in everything if p in view]


def scoped_object(qs, person, permission, pk, abattoir_attr="abattoir_id"):
    """The object with this pk if its abattoir is in the caller's scope for the permission; otherwise 404 (no leak)."""
    try:
        pk = int(str(pk))
    except ValueError:
        raise Http404("not found")
    obj = qs.filter(pk=pk).first()
    if obj is None or not abattoirs_in_scope(person, permission).filter(pk=getattr(obj, abattoir_attr)).exists():
        raise Http404("not found")
    return obj
