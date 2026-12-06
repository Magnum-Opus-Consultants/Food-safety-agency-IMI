"""Routes of the Evaluations tab under /api/v1/office/ (Louis's office design: renderEvalsMain, renderForms).

FSA-internal: every route needs 'evaluation.read' or 'evaluation.write' (evaluations/0004): head office, IMI manager, CEO (read), regional
manager and assistant (their provinces). PEO, NEO, industry, vets and inspectors hold neither: 403 on every route (core.access).
The scope is checked on the person (people.scope): a person outside the caller's view is answered 404, the same as one that does not exist.
"""
import uuid

from rest_framework.response import Response
from rest_framework.views import APIView

from people.models import Abattoir, Person
from people.scope import permissions_of

from . import actions, logic
from .models import EvalForm, Evaluation

READ = "evaluation.read"
WRITE = "evaluation.write"

# The design's FORM_REGISTER (species, person evaluated, form, have/new/none), word for word.
FORM_REGISTER = [
    ["Red meat", "Meat inspector", "SOP-MSA-RM-B004 (V5): 104 points", "have"],
    ["Red meat", "Meat examiner", "SOP-MSA-RM-B004 examiner form", "have"],
    ["Poultry", "Meat inspector", "Poultry meat inspector form: 98 points", "have"],
    ["Poultry", "Meat examiner (PME I / II)", "SOP-MSA-PM-B004-1 (V1): 43 points: built below", "new"],
    ["Ostrich", "Meat inspector", "Ostrich meat inspector form (older layout)", "have"],
    ["Ostrich", "Meat examiner", "Ostrich meat examiners' evaluation (received 4 Nov 2026): /47, control list of 23 marks, built below", "new"],
    ["Crocodile", "Meat inspector", "Crocodile meat inspectors' evaluation (received 4 Nov 2026): /74, built below", "new"],
    ["Crocodile", "Meat examiner", "", "none"],
    ["Game", "Meat inspector", "", "none"],
    ["Game", "Meat examiner", "", "none"],
]
NO_FORM = "No form exists (McAuley, 4 Nov 2026)"


def _me(request):
    return request.user.person


def _uuid(s):
    try:
        return uuid.UUID(str(s))
    except (TypeError, ValueError):
        return None


def _can_write(me):
    return WRITE in permissions_of(me)


class SummaryView(APIView):
    """GET office/evaluations/summary (shared route, contract): { people, q3_overdue, q4_due, by_abattoir: [{code, overdue}] }."""
    http_method_names = ["get", "options"]
    required_permission = READ

    def get(self, request):
        return Response(logic.summary(_me(request)))


class OverviewView(APIView):
    """GET office/evaluations/overview: the list of people with their quarters (renderEvalsMain), in the caller's scope."""
    http_method_names = ["get", "options"]
    required_permission = READ

    def get(self, request):
        me = _me(request)
        rows, past, cur = logic.overview_rows(me, READ)
        allp, mine = logic.provinces(me, READ)
        return Response({"today": logic.today().isoformat(), "quarters": past, "current": cur, "previous": past[-1],
                         "people": rows, "provinces": allp, "scope_provinces": mine, "can_write": _can_write(me),
                         "evaluator_default": logic.EVALUATOR_DEFAULT})


class FormsView(APIView):
    """GET office/evaluations/forms: the form register and the current version of every form (the built ones with their items)."""
    http_method_names = ["get", "options"]
    required_permission = READ

    def get(self, request):
        forms = {}
        for code, v in logic.current_versions().items():
            f = v.form
            forms[code] = {"form_code": code, "label": f.label, "species": f.species, "grades": f.grades.split(","),
                           "version_id": str(v.pk), "version_no": v.version_no, "form_no": v.form_no, "built": v.built,
                           "total": v.total, "doc": [v.doc_no, v.revision, v.issued, v.effective], **v.content}
        return Response({"register": FORM_REGISTER, "no_form": NO_FORM, "forms": forms, "reasons": logic.EV_REASONS,
                         "bands": [{"min": m, "label": lb, "action": ac} for m, lb, ac in logic.BANDS]})


class PersonView(APIView):
    """GET office/evaluations/people/<person_id>: one person's evaluations (complete and being filled in), newest first."""
    http_method_names = ["get", "options"]
    required_permission = READ

    def get(self, request, person_id):
        me = _me(request)
        pid = _uuid(person_id)
        person = Person.objects.filter(pk=pid).first() if pid else None
        abs_ = logic.person_abattoirs(me, READ, person) if person else []
        if not abs_:
            return Response({"detail": "no such person in your view"}, status=404)
        grade, role_name = logic.grade_of(person, abs_[0])
        evs = (Evaluation.objects.filter(person=person).select_related("form_version", "evaluator", "abattoir")
               .defer("form_version__content").order_by("-evaluated_on", "-created_at"))
        dform = logic.designated_form(grade, abs_[0])
        return Response({"person": {"person_id": str(person.pk), "name": person.display_name, "grade": grade, "role_name": role_name,
                                    "abattoirs": [{"code": a.code, "name": a.name, "province": a.province} for a in abs_],
                                    "designated_form": dform},
                         "evaluations": [logic.summary_line(e) for e in evs if e.status == "complete"],
                         "drafts": [logic.summary_line(e) for e in evs if e.status == "draft"],
                         "can_write": _can_write(me)})


class DraftView(APIView):
    """POST office/evaluations/draft {person_id, form_code, abattoir_code?}: the evaluation being filled in for this person on this form
    (made on the first call). 'evaluation.write', the person in the caller's scope, a built form."""
    http_method_names = ["post", "options"]
    required_permission = WRITE

    def post(self, request):
        me = _me(request)
        body = request.data if isinstance(request.data, dict) else {}
        pid = _uuid(body.get("person_id"))
        form_code = body.get("form_code")
        if pid is None or not isinstance(form_code, str) or not EvalForm.objects.filter(pk=form_code).exists():
            return Response({"detail": "person_id and form_code are needed"}, status=422)
        person = Person.objects.filter(pk=pid).first()
        abs_ = logic.person_abattoirs(me, WRITE, person) if person else []
        if not abs_:
            return Response({"detail": "no such person in your view"}, status=404)
        ab = abs_[0]
        want = body.get("abattoir_code")
        if want:
            ab = next((a for a in abs_ if a.code == want), None)
            if ab is None:
                return Response({"detail": "this person is not evaluated at that abattoir in your view"}, status=422)
        try:
            ev, made = actions.start(me, person, form_code, ab)
        except actions.Refused as e:
            return Response({"detail": e.detail}, status=e.status)
        ev = Evaluation.objects.select_related("form_version", "person", "abattoir", "evaluator").get(pk=ev.pk)
        return Response(logic.detail(ev, can_edit=True), status=201 if made else 200)


def _load(me, eval_id, permission):
    eid = _uuid(eval_id)
    ev = Evaluation.objects.select_related("form_version", "person", "abattoir", "evaluator").filter(pk=eid).first() if eid else None
    if ev is None or not logic.may_see_evaluation(me, permission, ev):
        return None
    return ev


class EvaluationView(APIView):
    """GET office/evaluations/e/<evaluation_id>: one evaluation with its answers, score, signatures and history."""
    http_method_names = ["get", "options"]
    required_permission = READ

    def get(self, request, eval_id):
        me = _me(request)
        ev = _load(me, eval_id, READ)
        if ev is None:
            return Response({"detail": "no such evaluation in your view"}, status=404)
        can = _can_write(me) and logic.may_see_evaluation(me, WRITE, ev)
        return Response(logic.detail(ev, can_edit=can))


class ActView(APIView):
    """POST office/evaluations/e/<evaluation_id>/act {action, ...}: answer {code, value}, example, clear, reason {reason},
    sign {key: s1|s2|refused}, why {why}. 'evaluation.write', the evaluation in the caller's scope."""
    http_method_names = ["post", "options"]
    required_permission = WRITE

    def post(self, request, eval_id):
        me = _me(request)
        body = request.data if isinstance(request.data, dict) else {}
        ev = _load(me, eval_id, WRITE)
        if ev is None:
            return Response({"detail": "no such evaluation in your view"}, status=404)
        if body.get("action") == "printed":
            return Response({"detail": "a print is noted with office/evaluations/e/<id>/printed"}, status=422)
        try:
            actions.act(me, ev.pk, body)
        except actions.Refused as e:
            return Response({"detail": e.detail}, status=e.status)
        ev = Evaluation.objects.select_related("form_version", "person", "abattoir", "evaluator").get(pk=ev.pk)
        return Response(logic.detail(ev, can_edit=True))


class PrintedView(APIView):
    """POST office/evaluations/e/<evaluation_id>/printed: the history line "Printed (paper SOP layout)". Whoever may read the evaluation
    may print it (the design does not lock the print view for a read-only role)."""
    http_method_names = ["post", "options"]
    required_permission = READ

    def post(self, request, eval_id):
        me = _me(request)
        ev = _load(me, eval_id, READ)
        if ev is None:
            return Response({"detail": "no such evaluation in your view"}, status=404)
        actions.act(me, ev.pk, {"action": "printed"})
        ev = Evaluation.objects.select_related("form_version", "person", "abattoir", "evaluator").get(pk=ev.pk)
        return Response(logic.detail(ev, can_edit=_can_write(me) and logic.may_see_evaluation(me, WRITE, ev)))


__all__ = ["Abattoir"]
