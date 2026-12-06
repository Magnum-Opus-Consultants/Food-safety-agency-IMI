"""Deny by default, enforced twice (design 03 section 6, note 04).

1. Every API view declares `required_permission` (one permission or a tuple of alternatives). A view that does not,
   and is not one of the listed open doors, is a start-up ERROR (Django system check): runserver refuses to start.
2. `RouteRequires` (the REST framework's default permission) lets a request in only when the caller is signed in as an
   ACTIVE person whose current assignments carry the permission (role table: no row, no access). The SCOPE (which
   abattoir) is then checked by each view on the object it touches.
"""
from django.core import checks
from django.urls import URLPattern, URLResolver, get_resolver
from rest_framework.permissions import BasePermission

OPEN_ROUTES = {"Healthz", "Readyz", "LoginView", "CsrfView", "SetupCodeView"}   # each also says AllowAny in its own code
# SetupCodeView (real sign-in S3, design 2.5): a person sets his own password with a one-time code; the code is the proof, the wrong-tries
# waits apply, and the door is open only where the sign-in door is (people.signin).


def _walk(patterns, prefix=""):
    for p in patterns:
        if isinstance(p, URLResolver):
            yield from _walk(p.url_patterns, prefix + str(p.pattern))
        elif isinstance(p, URLPattern):
            yield prefix + str(p.pattern), p.callback


def api_routes():
    out = []
    for pattern, cb in _walk(get_resolver().url_patterns):
        view = getattr(cb, "view_class", None) or getattr(cb, "cls", None)
        if pattern.startswith("api/") and view is not None:
            out.append((pattern, view))
    return out


def check_routes_declare_permissions(extra=()):
    from rest_framework.views import APIView   # lazy: the REST framework loads this module while it starts
    errors = []
    for pattern, view in list(api_routes()) + list(extra):
        if view.__name__ in OPEN_ROUTES:
            continue
        if not issubclass(view, APIView) or not getattr(view, "required_permission", None):
            errors.append(checks.Error(f"route {pattern} ({view.__name__}) declares no required_permission", id="imi.E001"))
    return errors


@checks.register()
def _route_check(app_configs, **kwargs):
    return check_routes_declare_permissions()


def person_permissions(request):
    cached = getattr(request, "_imi_perms", None)
    if cached is not None:
        return cached
    from people.scope import permissions_of
    p = getattr(request.user, "person", None) if request.user and request.user.is_authenticated else None
    perms = permissions_of(p) if p is not None and p.active else set()
    request._imi_perms = perms
    return perms


class RouteRequires(BasePermission):
    message = "not permitted"

    def has_permission(self, request, view):
        need = getattr(view, "required_permission", None)
        if not need:
            return False                                   # never open by accident
        if not (request.user and request.user.is_authenticated):
            return False
        need = (need,) if isinstance(need, str) else tuple(need)
        return bool(person_permissions(request) & set(need))
