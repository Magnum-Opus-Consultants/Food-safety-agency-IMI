"""The writes of the Evaluations tab: start an evaluation, answer, reason, the two signatures (or the refusal), print. Each one writes a
history line (the design's histAdd('eval', ...), word for word where the design has the words) and the trail (updated_by, updated_at).

An evaluation is COMPLETE when every item is answered, the reason is chosen, the evaluator has signed and the person evaluated has signed
or a refusal with its reason is recorded ("so one refusal cannot block the record"). From then on it is FSA's record: nothing changes
(only a print is noted). While it is being filled in, the answers are locked once anyone has signed (withdraw the signatures first): a
signature always covers the answers as they stand.
"""
from django.db import transaction
from django.utils import timezone

from people.dbkind import current_kind

from . import logic
from .models import EvalFormVersion, Evaluation, EvaluationEvent

ANSWER_WORD = {"y": "Yes", "n": "No", "na": "N/A"}


class Refused(Exception):
    def __init__(self, status, detail):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _line(ev, me, what):
    EvaluationEvent.objects.create(evaluation=ev, actor=me, actor_name=me.display_name if me else "server", what=what)


def _touch(ev, me):
    ev.updated_by = me
    ev.updated_at = timezone.now()


def start(me, person, form_code, abattoir):
    """The open evaluation of this person on this form (one draft per person and form version), or a new one."""
    v = logic.current_version(form_code)
    if v is None:
        raise Refused(422, "no such form")
    if not v.built:
        raise Refused(422, "this form is received but not built yet: it cannot be filled in on the platform")
    with transaction.atomic():
        ev = Evaluation.objects.select_for_update().filter(person=person, form_version=v, status="draft").first()
        if ev is not None:
            return ev, False
        grade, _ = logic.grade_of(person, abattoir)
        ev = Evaluation.objects.create(person=person, abattoir=abattoir, form_version=v, grade=grade, entry="screen", status="draft",
                                       created_by=me, updated_by=me)
        _line(ev, me, f"Evaluation started: {v.content.get('title', v.form_no)} ({v.form_no}) for {person.display_name} at {abattoir.name}")
        return ev, True


def _signed(ev):
    return ev.evaluator_signed_at is not None or ev.evaluated_signed_at is not None or ev.refused


def _clear_signatures(ev):
    ev.evaluator = None
    ev.evaluator_signed_at = None
    ev.evaluated_signed_at = None
    ev.refused = False
    ev.refused_reason = ""
    ev.refused_at = None


def act(me, ev_id, body):
    """One action on an evaluation (body["action"]). Returns the evaluation. Raises Refused(status, detail)."""
    action = body.get("action")
    with transaction.atomic():
        ev = Evaluation.objects.select_for_update().select_related("form_version", "person", "abattoir").get(pk=ev_id)
        v = ev.form_version
        if action == "printed":
            _line(ev, me, "Printed (paper SOP layout)")
            return ev
        if ev.status != "draft":
            raise Refused(409, "this evaluation is complete: it is FSA's record and is not changed")
        now = timezone.now()
        items = {it["code"]: it for _, it in logic.items_of(v.content)}
        sc = logic.score(v, ev.answers)
        if action == "answer":
            code, val = body.get("code"), body.get("value") or ""
            if code not in items:
                raise Refused(422, "no such item on this form")
            if val not in ("", "y", "n", "na") or (val == "na" and not items[code]["na"]):
                raise Refused(422, "this answer is not allowed for this item")
            if _signed(ev):
                raise Refused(409, "signed: withdraw the signatures first, then change the answers")
            answers = dict(ev.answers or {})
            if val:
                answers[code] = val
            else:
                answers.pop(code, None)
            ev.answers = answers
            _line(ev, me, f"Answer {code}: {ANSWER_WORD[val] if val else 'cleared'}")
        elif action == "example":
            if current_kind() != "invented":
                raise Refused(409, "example answers are for the made-up database only")
            if _signed(ev):
                raise Refused(409, "signed: withdraw the signatures first, then change the answers")
            ex = v.content.get("example", {"no": [], "na": []})
            ev.answers = {c: ("na" if c in ex["na"] else "n" if c in ex["no"] else "y") for c in items}
            _line(ev, me, "Example answers filled in (demo)")
        elif action == "clear":
            ev.answers = {}
            _clear_signatures(ev)
            _line(ev, me, "All answers and signatures cleared")
        elif action == "reason":
            reason = body.get("reason") or ""
            if reason and reason not in logic.EV_REASONS:
                raise Refused(422, "choose one of the listed reasons")
            old = ev.reason
            ev.reason = reason
            _line(ev, me, f"Reason set: {reason or '(none)'}" + (f" (was {old})" if old else ""))
        elif action == "sign":
            key = body.get("key")
            if key not in ("s1", "s2", "refused"):
                raise Refused(422, "sign what: s1 (evaluator), s2 (person evaluated) or refused")
            if not sc["done"]:
                raise Refused(409, "The signatures open when every item is answered.")
            if key == "s1":
                if ev.evaluator_signed_at:
                    ev.evaluator_signed_at, ev.evaluator = None, None
                    _line(ev, me, "Evaluator's signature withdrawn")
                else:
                    ev.evaluator_signed_at, ev.evaluator = now, me
                    _line(ev, me, "Signed by the evaluator")
            elif key == "s2":
                if ev.refused:
                    raise Refused(409, "a refusal is recorded: withdraw it first")
                if ev.evaluated_signed_at:
                    ev.evaluated_signed_at = None
                    _line(ev, me, "Signature of the person evaluated withdrawn")
                else:
                    ev.evaluated_signed_at = now
                    _line(ev, me, "Signed by the person evaluated")
            else:
                if ev.evaluated_signed_at:
                    raise Refused(409, "the person evaluated has signed: withdraw that signature first")
                if ev.refused:
                    ev.refused, ev.refused_reason, ev.refused_at = False, "", None
                    _line(ev, me, "Refusal withdrawn")
                else:
                    ev.refused, ev.refused_at = True, now
                    _line(ev, me, "Person evaluated refused to sign")
        elif action == "why":
            if not ev.refused:
                raise Refused(409, "no refusal is recorded")
            why = (body.get("why") or "").strip()[:1000]
            ev.refused_reason = why
            _line(ev, me, "Reason for refusing to sign recorded: " + why)
        else:
            raise Refused(422, "unknown action")
        _touch(ev, me)
        _maybe_complete(ev, me, now)
        ev.save()
        return ev


def _maybe_complete(ev, me, now):
    v = ev.form_version
    sc = logic.score(v, ev.answers)
    signed = ev.evaluator_signed_at and (ev.evaluated_signed_at or (ev.refused and ev.refused_reason.strip()))
    if not (sc["done"] and sc["pct"] is not None and ev.reason and signed):
        return
    d = logic.today()
    ev.status = "complete"
    ev.marks, ev.na_count, ev.denominator = sc["y"], sc["na"], sc["denominator"]
    ev.band = sc["band"]
    ev.evaluated_on = d
    ev.year, ev.quarter = logic.quarter_of(d)
    ev.completed_at = now
    pct = f"{sc['pct']:.2f}".replace(".", ",")
    _line(ev, me, f"Evaluation complete: {pct} % · {ev.band} (Q{ev.quarter} {ev.year})")


def version_of(form_code):
    return EvalFormVersion.objects.filter(form_id=form_code).order_by("-version_no").first()
