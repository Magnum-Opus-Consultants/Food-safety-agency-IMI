"""Routes of 'My visits' (under /api/v1/office/). Read: visits.read (head office, IMI manager, CEO, regional managers); write (start,
answer, sign, submit, close without saving, remove or put back a stop, raise a staffing finding): visits.write; approve a change to a
locked visit: visits.approve (the regional manager; Louis 8 Nov 2026: "the assistant regional manager may submit a visit alone; only the
regional manager approves a change afterwards"). Every abattoir is checked against the caller's scope. Every write leaves a history line.
"""
import uuid

from django.db import transaction
from django.http import Http404
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from designations.common import NO_STORE, actor_name, can, person_of
from people.models import Abattoir
from people.scope import abattoirs_in_scope, current_assignments

from . import logic as L
from .models import PlanRemoval, StaffingFinding, Visit, VisitEvent

READ, WRITE, APPROVE = "visits.read", "visits.write", "visits.approve"
ACTING_WORD = {"rm": "Regional manager", "arm": "Assistant regional manager", "ho": "FSA head office"}


def acting_of(person):
    roles = set(current_assignments(person).values_list("role_id", flat=True))
    return "rm" if "rm" in roles else "arm" if "arm" in roles else "ho"


def bad(code, text, status=400):
    return Response({"detail": code, "text": text}, status=status, headers=NO_STORE)


def abattoir_in_scope(person, permission, code):
    a = abattoirs_in_scope(person, permission).filter(code=str(code or "")).first()
    if a is None:
        raise Http404("not found")
    return a


def event(v, person, what):
    VisitEvent.objects.create(visit=v, who=person, who_name=actor_name(person) if person else "Platform", what=what)


def when(t):
    t = timezone.localtime(t)
    return f"{t.day} {t.strftime('%b %Y %H:%M')}"


def visit_json(v, person):
    d = L.duty(v.abattoir) if v.status == "in_progress" else (v.on_duty or L.duty(v.abattoir))
    cars = L.cars_of([v.abattoir_id]).get(v.abattoir_id, []) if v.status == "in_progress" else []
    prev = v.previous or {}
    if v.status != "in_progress":           # the previous findings as they stood when the visit was submitted
        cars = [{"id": k, "car": x.get("car", ""), "level": x.get("level", ""), "what": x.get("what", "")} for k, x in prev.items()]
    sc = L.score(v, d)
    mine = v.by_id == person.pk
    out = {
        "id": str(v.visit_id), "code": v.abattoir.code, "name": v.abattoir.name, "province": v.abattoir.province, "status": v.status,
        "type": v.visit_type, "acting": v.acting, "acting_word": ACTING_WORD[v.acting], "by": v.by_name,
        "planned": v.planned_on.isoformat() if v.planned_on else None, "done_on": L.d_nice(v.done_on) if v.done_on else None,
        "answers": v.answers or {}, "notes": v.notes or {}, "findings": v.findings or {},
        "previous": {k: (x or {}).get("answer", "") for k, x in prev.items()}, "cars": cars,
        "signed_official": bool(v.signed_official_at), "signed_manager": bool(v.signed_manager_at),
        "duty": d, "score": sc, "problems": L.problems(v, cars) if v.status == "in_progress" else [],
        "change_requested": bool(v.change_requested_at),
        "can_edit": v.status == "in_progress" and mine and can(person, WRITE),
        "can_request_change": v.status == "submitted" and can(person, WRITE) and not can(person, APPROVE) and not v.change_requested_at,
        "can_approve": v.status == "submitted" and bool(v.change_requested_at) and can(person, APPROVE),
        "history": [{"at": when(e.at), "who": e.who_name, "what": e.what} for e in v.events.all()],
    }
    return out


def visit_in_scope(person, permission, vid):
    try:
        u = uuid.UUID(str(vid))
    except ValueError:
        raise Http404("not found")
    v = Visit.objects.select_related("abattoir").filter(pk=u).first()
    if v is None or not abattoirs_in_scope(person, permission).filter(pk=v.abattoir_id).exists():
        raise Http404("not found")
    return v


# ------------------------------------------------------------------ reading

class PlanView(APIView):
    """GET office/visits/plan: the visitor's attention list, his suggested stops, the abattoirs for the on-duty card, his visit in
    progress and the visits submitted in the last 120 days."""
    http_method_names = ["get", "options"]
    required_permission = READ

    def get(self, request):
        person = person_of(request)
        ids = [a.pk for a in abattoirs_in_scope(person, READ).filter(active=True)]
        cars = L.cars_of(ids)                 # once, for the plan and the attention card
        stops, abs_, _cars = L.plan(person, cars)
        acting = acting_of(person)
        open_v = Visit.objects.filter(by=person, status="in_progress").order_by("-started_at").first()
        since = L.today() - L.datetime.timedelta(days=120)
        recent = (Visit.objects.filter(abattoir_id__in=ids, status="submitted", done_on__gte=since).select_related("abattoir")
                  .order_by("-done_on", "-submitted_at")[:30])
        return Response({
            "can_write": can(person, WRITE), "can_approve": can(person, APPROVE), "acting": acting, "acting_word": ACTING_WORD[acting],
            "attention": L.attention_counts(person, cars), "stops": stops,
            "abattoirs": [{"code": a.code, "name": a.name, "province": a.province} for a in abs_],
            "open_visit": str(open_v.visit_id) if open_v else None,
            "recent": [{"id": str(v.visit_id), "name": v.abattoir.name, "province": v.abattoir.province, "done_on": L.d_nice(v.done_on),
                        "type": v.visit_type, "by": v.by_name, "score": float(v.score) if v.score is not None else None,
                        "findings": len(v.findings or {}), "change_requested": bool(v.change_requested_at)} for v in recent],
            "types": L.VISIT_TYPES, "questions": L.QUESTIONS, "previous_options": L.PREVIOUS, "sign_text": L.SIGN_TEXT,
        }, headers=NO_STORE)


class DutyView(APIView):
    """GET office/visits/duty?abattoir=CODE: who was on duty at the abattoir on its last slaughter day (the on-duty card)."""
    http_method_names = ["get", "options"]
    required_permission = READ

    def get(self, request):
        person = person_of(request)
        a = abattoir_in_scope(person, READ, request.query_params.get("abattoir"))
        return Response(L.duty(a), headers=NO_STORE)


class VisitView(APIView):
    """GET office/visits/<id>: one visit (in progress, or submitted and locked) with its checklist, score and history."""
    http_method_names = ["get", "options"]
    required_permission = READ

    def get(self, request, vid):
        person = person_of(request)
        return Response(visit_json(visit_in_scope(person, READ, vid), person), headers=NO_STORE)


# ------------------------------------------------------------------ writing

def _body(request):
    return request.data if isinstance(request.data, dict) else {}


class PlanRemoveView(APIView):
    """POST office/visits/plan/remove {abattoir}: remove a suggested stop; POST office/visits/plan/restore {abattoir}: put it back."""
    http_method_names = ["post", "options"]
    required_permission = WRITE
    restore = False

    def post(self, request):
        person = person_of(request)
        a = abattoir_in_scope(person, WRITE, _body(request).get("abattoir"))
        live = PlanRemoval.objects.filter(person=person, abattoir=a, restored_at__isnull=True).first()
        if self.restore and live:
            live.restored_at = timezone.now()
            live.save(update_fields=["restored_at"])
        elif not self.restore and not live:
            PlanRemoval.objects.create(person=person, abattoir=a)
        return Response({"ok": True}, headers=NO_STORE)


class PlanRestoreView(PlanRemoveView):
    restore = True


class StartView(APIView):
    """POST office/visits/start {abattoir}: start a visit (its type from why the stop was suggested); one open visit per abattoir."""
    http_method_names = ["post", "options"]
    required_permission = WRITE

    def post(self, request):
        person = person_of(request)
        a = abattoir_in_scope(person, WRITE, _body(request).get("abattoir"))
        with transaction.atomic():
            v = Visit.objects.filter(by=person, abattoir=a, status="in_progress").first()
            if v is None:
                stops, _abs, _cars = L.plan(person)
                stop = next((s for s in stops if s["code"] == a.code), None)
                (_a, b, st, _c), = L.staffing_rows([a])
                r = L.reason(a, b, st, L.cars_of([a.pk]), L.last_visits([a.pk]).get(a.pk))
                acting = acting_of(person)
                v = Visit.objects.create(abattoir=a, by=person, by_name=actor_name(person), acting=acting, visit_type=r["type"],
                                         why=r["why"], planned_on=(L.datetime.date.fromisoformat(stop["day"]) if stop and stop.get("day") else None),
                                         planned_time=(stop or {}).get("time", ""), updated_by=person)
                event(v, person, f"Visit started ({v.visit_type}) as {ACTING_WORD[acting].lower()}")
        return Response(visit_json(v, person), headers=NO_STORE)


class _Edit(APIView):
    """A change to the caller's own visit in progress."""
    http_method_names = ["post", "options"]
    required_permission = WRITE

    def post(self, request, vid):
        person = person_of(request)
        with transaction.atomic():
            v = visit_in_scope(person, WRITE, vid)
            v = Visit.objects.select_for_update().select_related("abattoir").get(pk=v.pk)
            r = self.edit(person, v, _body(request))
            if r is not None:
                return r
            v.updated_at, v.updated_by = timezone.now(), person
            v.save()
        return Response(visit_json(v, person), headers=NO_STORE)

    def mine_open(self, person, v):
        if v.status != "in_progress":
            return bad("locked", "The visit is submitted and locked.", 409)
        if v.by_id != person.pk:
            return bad("not_yours", "Only the person who started the visit can change it.", 403)
        return None


class SaveView(_Edit):
    """POST office/visits/<id>/save with one of: {type}, {answer: [q, y|p|n|na|""]}, {note: [q, text]}, {finding: [q, severity|""]},
    {previous: [CAR id, answer|""]}."""

    def edit(self, person, v, b):
        r = self.mine_open(person, v)
        if r:
            return r
        if "type" in b:
            t = str(b["type"])
            if t not in L.VISIT_TYPES:
                return bad("bad_type", "Not a visit type on the list.")
            if t != v.visit_type:
                event(v, person, f"Visit type changed: {v.visit_type} to {t}")
                v.visit_type = t
        elif "answer" in b:
            q, a = (list(b["answer"]) + ["", ""])[:2]
            if q not in L.QIDS or a not in L.ANSWERS + [""]:
                return bad("bad_answer", "Not a question or an answer on the list.")
            ans = dict(v.answers or {})
            if a:
                ans[q] = a
            else:
                ans.pop(q, None)
            v.answers = ans
            if a != "n":
                f = dict(v.findings or {})
                f.pop(q, None)
                v.findings = f
        elif "note" in b:
            q, t = (list(b["note"]) + ["", ""])[:2]
            if q not in L.QIDS:
                return bad("bad_question", "Not a question on the list.")
            v.notes = {**(v.notes or {}), q: str(t)[:1000]}
        elif "finding" in b:
            q, s = (list(b["finding"]) + ["", ""])[:2]
            if q not in L.QIDS or s not in L.SEVERITIES + [""]:
                return bad("bad_finding", "Not a question or a severity on the list.")
            if s and (v.answers or {}).get(q) != "n":
                return bad("not_a_no", "A severity is chosen only for a No.")
            f = dict(v.findings or {})
            if s:
                f[q] = s
            else:
                f.pop(q, None)
            v.findings = f
        elif "previous" in b:
            nid, a = (list(b["previous"]) + ["", ""])[:2]
            car = next((n for n in L.cars_of([v.abattoir_id]).get(v.abattoir_id, []) if n["id"] == nid), None)
            if car is None or a not in L.PREVIOUS + [""]:
                return bad("bad_previous", "Not an open finding at this abattoir, or not an answer on the list.")
            p = dict(v.previous or {})
            p[nid] = {"answer": a, "car": car["car"], "level": car["level"], "what": car["what"]}
            v.previous = p
        else:
            return bad("nothing", "Nothing to save.")
        return None


class SignView(_Edit):
    """POST office/visits/<id>/sign {who: "official" | "manager"}: sign, or withdraw the signature (both sign before submitting)."""

    def edit(self, person, v, b):
        r = self.mine_open(person, v)
        if r:
            return r
        who = b.get("who")
        if who == "official":
            if v.signed_official_at:
                v.signed_official_at, v.signed_official_by = None, None
                event(v, person, "FSA official's signature withdrawn")
            else:
                v.signed_official_at, v.signed_official_by = timezone.now(), person
                event(v, person, "Signed by the FSA official")
        elif who == "manager":
            if v.signed_manager_at:
                v.signed_manager_at = None
                event(v, person, "Abattoir manager's signature withdrawn")
            else:
                v.signed_manager_at = timezone.now()
                event(v, person, "Signed by the abattoir manager")
        else:
            return bad("bad_signer", "Choose who signs.")
        return None


class SubmitView(_Edit):
    """POST office/visits/<id>/submit: refused while anything is still to do; then locked, with the score and the on-duty card kept."""

    def edit(self, person, v, b):
        r = self.mine_open(person, v)
        if r:
            return r
        cars = L.cars_of([v.abattoir_id]).get(v.abattoir_id, [])
        todo = L.problems(v, cars)
        if todo:
            return bad("not_ready", "Still to do: " + ", ".join(todo) + ".", 409)
        d = L.duty(v.abattoir)
        sc = L.score(v, d)
        keep = {n["id"] for n in cars}
        v.previous = {k: x for k, x in (v.previous or {}).items() if k in keep}
        v.on_duty, v.score, v.points, v.answered, v.na_count = d, sc["pct"], sc["points"], sc["answered"], sc["na"]
        v.status, v.done_on, v.submitted_at = "submitted", L.today(), timezone.now()
        event(v, person, "Submitted and locked")
        return None


class DiscardView(_Edit):
    """POST office/visits/<id>/discard: "Close without saving" (the visit is kept as closed without saving, for the trail)."""

    def edit(self, person, v, b):
        r = self.mine_open(person, v)
        if r:
            return r
        v.status = "discarded"
        event(v, person, "Closed without saving")
        return None


class RequestChangeView(_Edit):
    """POST office/visits/<id>/request-change: the assistant regional manager asks for a change to a locked visit."""

    def edit(self, person, v, b):
        if v.status != "submitted":
            return bad("not_locked", "Only a submitted visit needs a change request.", 409)
        if v.change_requested_at:
            return bad("already", "A change is already requested.", 409)
        v.change_requested_at, v.change_requested_by = timezone.now(), person
        event(v, person, "Change requested (the regional manager approves)")
        return None


class ApproveChangeView(_Edit):
    """POST office/visits/<id>/approve-change: the regional manager approves; the visit opens again for the change (both sign again)."""
    required_permission = APPROVE

    def post(self, request, vid):
        person = person_of(request)
        visit_in_scope(person, APPROVE, vid)
        return super().post(request, vid)

    def edit(self, person, v, b):
        if v.status != "submitted" or not v.change_requested_at:
            return bad("no_request", "There is no change request to approve.", 409)
        v.status, v.change_requested_at, v.change_requested_by = "in_progress", None, None
        v.signed_official_at = v.signed_official_by = v.signed_manager_at = None
        v.done_on = v.submitted_at = None
        event(v, person, "Change approved: the visit is open for the change; both sign and submit again")
        return None


class StaffingFindingView(APIView):
    """POST office/visits/staffing-finding {abattoir}: "Raise staffing finding" when fewer designated people were on duty than required."""
    http_method_names = ["post", "options"]
    required_permission = WRITE

    def post(self, request):
        person = person_of(request)
        a = abattoir_in_scope(person, WRITE, _body(request).get("abattoir"))
        d = L.duty(a)
        if not d["gap"]:
            return bad("no_gap", "The number required was on duty: there is no staffing finding to raise.")
        f, made = StaffingFinding.objects.get_or_create(abattoir=a, day=L.datetime.date.fromisoformat(d["day"]),
                                                        defaults={"required": d["required"], "counting": d["counting"], "gap": d["gap"],
                                                                  "raised_by": person})
        return Response({"made": made, "day": d["day_text"], "gap": f.gap, "raised_by": f.raised_by.display_name}, headers=NO_STORE)


__all__ = ["Abattoir"]
