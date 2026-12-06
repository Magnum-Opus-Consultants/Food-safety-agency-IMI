"""Who may do what, and where. A person's permissions come only from current assignments and the role table."""
import datetime

from django.db.models import Q
from django.utils import timezone

from .models import Abattoir, Assignment, RolePermission


def _today():
    return timezone.localdate()


def current_assignments(person, on=None):
    if person is None or not person.active or not getattr(person, "has_login", True):
        return Assignment.objects.none()             # a listed person with no login (a vet who is not a user) holds nothing
    on = on or _today()
    return (Assignment.objects.filter(person=person)
            .filter(Q(valid_from__isnull=True) | Q(valid_from__lte=on))
            .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=on)))


def permissions_of(person, on=None):
    roles = set(current_assignments(person, on).values_list("role_id", flat=True))
    if not roles:
        return set()
    return set(RolePermission.objects.filter(role_id__in=roles).values_list("permission", flat=True))


def roles_with(person, permission, on=None):
    """The current assignments of this person whose role carries the permission."""
    roles = set(RolePermission.objects.filter(permission=permission).values_list("role_id", flat=True))
    return [a for a in current_assignments(person, on) if a.role_id in roles]


def abattoirs_in_scope(person, permission, on=None):
    """Queryset of abattoirs this person may act on with this permission (empty = none)."""
    q = Q(pk__in=[])
    for a in roles_with(person, permission, on):
        if a.scope_type == "national":
            return Abattoir.objects.all()
        if a.scope_type == "province":
            q |= Q(province=a.scope_value)
        elif a.scope_type == "abattoir":
            q |= Q(code=a.scope_value)
    return Abattoir.objects.filter(q)


def in_scope(person, permission, abattoir_id, on=None):
    return abattoirs_in_scope(person, permission, on).filter(pk=abattoir_id).exists()


__all__ = ["permissions_of", "roles_with", "abattoirs_in_scope", "in_scope", "current_assignments", "datetime"]
