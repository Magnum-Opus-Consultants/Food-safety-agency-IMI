"""Batch A part 2, PICKLIST (Louis, 17 Nov 2026: "yes"): the FSA people of the inspector's own abattoir, for the phone's Raise screen.

Picking a person links an FSA-staff CAR to him or her (`recipient_person`), so Louis's protections work: the recipient cannot review or
close his own CAR, his own reply does not count, his name is shown only to those allowed, and he gets an in-app line.

Who is on the list (the narrow, safe version): a person who is ACTIVE, HAS A LOGIN, and holds TODAY an inspector or veterinarian
assignment to THAT abattoir (abattoir scope). Never the caller himself. Only id, display name and role leave the server: no login name,
no e-mail address, no phone number (people/models.py holds none of those anyway). Read only; changes nothing.
Who may ask: an inspector (sync.morning), for the abattoirs in his own scope only. Every other role is refused by the route rule."""
import uuid

from django.db.models import Q
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Assignment
from .scope import abattoirs_in_scope

STAFF_ROLES = ("inspector", "veterinarian")


def staff_of(abattoir, on=None):
    """{person: [roles]} of the people on this abattoir's pick list today (see the module text). Used by the route AND by the raise
    (ledger/car.py), so the list on the phone and the flag on the server follow one rule."""
    on = on or timezone.localdate()
    rows = (Assignment.objects.filter(role_id__in=STAFF_ROLES, scope_type="abattoir", scope_value=abattoir.code,
                                      person__active=True, person__has_login=True)
            .filter(Q(valid_from__isnull=True) | Q(valid_from__lte=on))
            .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=on))
            .select_related("person"))
    out = {}
    for a in rows:
        out.setdefault(a.person, set()).add(a.role_id)
    return {p: sorted(r) for p, r in out.items()}


def on_staff_list(person, abattoir, on=None):
    return person is not None and person in staff_of(abattoir, on)


class PhoneStaffListView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "sync.morning"          # the inspector's permission: no other role holds it (people/0002, 0006, 0009, 0010)

    def get(self, request):
        me = request.user.person
        mine = abattoirs_in_scope(me, "sync.morning").filter(active=True)
        want = request.query_params.get("abattoir_id")
        if want is not None:
            try:
                uuid.UUID(want)
            except ValueError:
                return Response({"detail": "the abattoir id is not in the agreed shape"}, status=422)
            mine = mine.filter(pk=want)
            if not mine.exists():                  # another abattoir, or one that does not exist: the same answer
                return Response({"detail": "not your abattoir"}, status=403)
        lists = {}
        for ab in mine.order_by("code"):
            rows = [{"person_id": str(p.pk), "display_name": p.display_name, "role": ", ".join(roles)}
                    for p, roles in staff_of(ab).items() if p.pk != me.pk]
            lists[str(ab.pk)] = sorted(rows, key=lambda x: (x["display_name"].lower(), x["person_id"]))
        return Response({"person_id": str(me.pk), "fetched_at": timezone.now().isoformat(timespec="seconds"), "abattoirs": lists},
                        headers={"Cache-Control": "no-store"})

