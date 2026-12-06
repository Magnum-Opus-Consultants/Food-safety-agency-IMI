"""Routes of the Hygiene (HAS) tab (Louis's office design, More > Hygiene (HAS)), under /api/v1/office/.

Read: 'has.read' (head office, IMI manager, CEO, regional manager and assistant, PEO, NEO, industry, vet), each in its own scope
(people.scope). Enter, correct, withdraw: 'has.write' (head office, IMI manager, regional manager and assistant), in scope. The read-only
roles (PEO, NEO), industry (its own abattoir's hygiene is not its to score), the vet and the CEO (sees everything, decides nothing:
people/0112) never write.
"""
import datetime
import re
import uuid
from decimal import Decimal

from django.db import transaction
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from people.models import Abattoir
from people.scope import abattoirs_in_scope, in_scope, permissions_of

from . import scoring as S
from .models import HasAudit, HasCategoryScore

SA = datetime.timezone(datetime.timedelta(hours=2))
SPECIES_NAME = {"R": "Red meat", "P": "Poultry", "G": "Game", "O": "Ostrich"}
TEXT_MAX = {"assessor": 200, "verified_by": 200, "source_reference": 100}
REASON_MAX = 1000
EARLIEST = datetime.date(2015, 1, 1)
NUM = re.compile(r"^\d{1,3}(\.\d{1,2})?$")
NO_STORE = {"Cache-Control": "no-store"}


def today_sa():
    return timezone.now().astimezone(SA).date()


def _person(request):
    p = getattr(request.user, "person", None)
    if p is None or not p.active:
        raise PermissionDenied("no active person for this sign-in")
    return p


def _refuse(code, detail, status=422):
    return Response({"reason_code": code, "detail": detail}, status=status)


def _iso(t):
    return t.astimezone(SA).isoformat(timespec="seconds") if t else None


# ---------------- which abattoirs, and of what kind ----------------
def kinds_of(abattoirs):
    """{abattoir_id: {"species": "R"|"P"|"G"|"O", "client": bool}}. people.Abattoir knows red meat and poultry only; the register tab
    keeps an abattoir's own kind (the design's `sp`: R, P, G game, O ostrich) and whether it is an FSA client (register.models.AbattoirProfile
    `kind`, `fsa_client`): read from there when the abattoir has a profile (read only, never written here). No profile: FSA client, red
    meat or poultry from people.Abattoir."""
    out = {a.pk: {"species": "P" if a.species_group == "poultry" else "R", "client": True} for a in abattoirs}
    try:
        from register.models import AbattoirProfile     # the register tab's own record of an abattoir (another builder's app)
    except ImportError:
        return out
    for pr in AbattoirProfile.objects.filter(abattoir_id__in=list(out)).only("abattoir_id", "kind", "fsa_client"):
        if pr.kind in ("R", "P", "G", "O"):
            out[pr.abattoir_id]["species"] = pr.kind
        out[pr.abattoir_id]["client"] = bool(pr.fsa_client)
    return out


def fsa_abattoirs(person, permission):
    """The FSA client abattoirs in the person's scope for this permission (active), with their kind."""
    abs_ = list(abattoirs_in_scope(person, permission).filter(active=True).prefetch_related("lines").order_by("province", "name"))
    kinds = kinds_of(abs_)
    return [(a, kinds[a.pk]) for a in abs_ if kinds[a.pk]["client"]]


def current_audits(abattoir_ids):
    """The audits that count (not withdrawn, not replaced by a correction), newest audit date first."""
    return (HasAudit.objects.filter(abattoir_id__in=abattoir_ids, withdrawn_at__isnull=True, replaced_by__isnull=True)
            .select_related("entered_by").prefetch_related("category_scores").order_by("abattoir_id", "-audit_date", "-entered_at"))


def latest_by_abattoir(abattoir_ids):
    out = {}
    for a in current_audits(abattoir_ids):
        out.setdefault(a.abattoir_id, a)
    return out


# ---------------- the answer shapes ----------------
def audit_json(a, today, detail=False):
    sc = a.scores
    d = {
        "audit_id": str(a.audit_id), "audit_date": a.audit_date.isoformat(), "final": a.final_score, "rating": a.rating,
        "rating_label": S.RATING_LABEL[a.rating], "gold": a.rating == "gold",
        "days_old": (today - a.audit_date).days, "overdue": (today - a.audit_date).days > S.OVERDUE_DAYS,
        "form_code": a.form_code,
        "categories": [{"letter": k, "score": float(v)} for k, v in zip(S.LETTERS, sc)] if sc is not None else None,
        "lowest": S.lowest(sc),
        "assessor": a.assessor, "verified_by": a.verified_by, "source_reference": a.source_reference, "origin": a.origin,
        "entered_by": a.entered_by.display_name if a.entered_by_id else a.entered_note, "entered_at": _iso(a.entered_at),
    }
    if detail:
        replaced_by = getattr(a, "replaced_by", None)          # the correction that replaced it (reverse one-to-one), or None
        d.update({
            "status": "withdrawn" if a.withdrawn_at else "replaced" if replaced_by is not None else "current",
            "replaces": str(a.replaces_id) if a.replaces_id else None, "change_reason": a.change_reason,
            "replaced_by": str(replaced_by.audit_id) if replaced_by is not None else None,
            "withdrawn_at": _iso(a.withdrawn_at), "withdrawn_by": a.withdrawn_by.display_name if a.withdrawn_by_id else None,
            "withdrawn_reason": a.withdrawn_reason,
            "weights": {c.category: float(c.weight) for c in a.category_scores.all()} if sc is not None else None,
        })
    return d


def status_of(kind, audit):
    if kind["species"] in ("G", "O"):
        return "form"
    return "ok" if audit is not None else "none"


class LatestView(APIView):
    """GET office/has/latest: the latest HAS per FSA abattoir in the caller's scope (the shared route of the office build contract):
    {"abattoirs": [{"code", "name", "province", "audit_date", "final", "rating", "lowest": {"category", "score"}}]}.
    rating: gold / below (Below Gold) / low (Below 70 %) / unrated (poultry: final score only) / none (No HAS received) / form (game and
    ostrich: Form to confirm). With each row also rating_label, overdue (older than 92 days) and species."""
    http_method_names = ["get", "options"]
    required_permission = "has.read"

    def get(self, request):
        person = _person(request)
        today = today_sa()
        rows = fsa_abattoirs(person, "has.read")
        latest = latest_by_abattoir([a.pk for a, _ in rows])
        out = []
        for ab, kind in rows:
            au = latest.get(ab.pk) if kind["species"] in ("R", "P") else None
            st = status_of(kind, au)
            rating = au.rating if au is not None else st
            out.append({"code": ab.code, "name": ab.name, "province": ab.province,
                        "audit_date": au.audit_date.isoformat() if au else None, "final": au.final_score if au else None,
                        "rating": rating, "lowest": S.lowest(au.scores) if au else None,
                        "rating_label": S.RATING_LABEL[rating], "overdue": bool(au and (today - au.audit_date).days > S.OVERDUE_DAYS),
                        "species": kind["species"]})
        return Response({"abattoirs": out}, headers=NO_STORE)


class OverviewView(APIView):
    """GET office/has/overview: everything the Hygiene (HAS) tab shows, in the caller's scope: the form (categories and weights), each FSA
    abattoir with its latest audit (all categories), how many audits are on file, and whether the caller may enter one for it."""
    http_method_names = ["get", "options"]
    required_permission = "has.read"

    def get(self, request):
        person = _person(request)
        today = today_sa()
        perms = permissions_of(person)
        rows = fsa_abattoirs(person, "has.read")
        ids = [a.pk for a, _ in rows]
        latest = latest_by_abattoir(ids)
        writable = set(abattoirs_in_scope(person, "has.write").values_list("pk", flat=True)) if "has.write" in perms else set()
        counts = {}
        for ab_id in HasAudit.objects.filter(abattoir_id__in=ids, withdrawn_at__isnull=True, replaced_by__isnull=True).values_list("abattoir_id", flat=True):
            counts[ab_id] = counts.get(ab_id, 0) + 1
        out = []
        for ab, kind in rows:
            au = latest.get(ab.pk) if kind["species"] in ("R", "P") else None
            out.append({"code": ab.code, "name": ab.name, "province": ab.province, "species": kind["species"],
                        "species_name": SPECIES_NAME[kind["species"]], "status": status_of(kind, au),
                        "audit": audit_json(au, today) if au else None, "audits_on_file": counts.get(ab.pk, 0),
                        "can_enter": ab.pk in writable and kind["species"] in ("R", "P")})
        return Response({"today": today.isoformat(), "form": S.form_definition(), "can_enter": any(r["can_enter"] for r in out),
                         "abattoirs": out}, headers=NO_STORE)


class HistoryView(APIView):
    """GET office/has/abattoirs/<code>/audits: every audit of one abattoir on file, newest first, with corrections and withdrawals."""
    http_method_names = ["get", "options"]
    required_permission = "has.read"

    def get(self, request, code):
        person = _person(request)
        ab = Abattoir.objects.filter(code=code).first()
        if ab is None:
            raise Http404
        if not in_scope(person, "has.read", ab.pk):
            raise PermissionDenied("this abattoir is not in your scope")
        today = today_sa()
        kind = kinds_of([ab])[ab.pk]
        audits = (HasAudit.objects.filter(abattoir=ab).select_related("entered_by", "withdrawn_by", "replaced_by")
                  .prefetch_related("category_scores").order_by("-audit_date", "-entered_at"))
        can = "has.write" in permissions_of(person) and in_scope(person, "has.write", ab.pk) and kind["species"] in ("R", "P")
        return Response({"abattoir": {"code": ab.code, "name": ab.name, "province": ab.province, "species": kind["species"],
                                      "species_name": SPECIES_NAME[kind["species"]], "can_enter": can},
                         "audits": [audit_json(a, today, detail=True) for a in audits]}, headers=NO_STORE)


# ---------------- writing ----------------
def _number(v):
    """A score as typed: 0 to 100 with at most two decimals ("96", "94,5", 94.25). Returns a Decimal or None."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        v = repr(v)
    if not isinstance(v, str):
        return None
    t = v.strip().replace(",", ".")
    if not NUM.match(t):
        return None
    d = Decimal(t)
    return d if 0 <= d <= 100 else None


def _text(d, key, required):
    v = d.get(key, "")
    if v is None:
        v = ""
    if not isinstance(v, str):
        return None, _refuse("malformed", f"{key} must be text")
    v = v.strip()
    if required and not v:
        words = {"assessor": "Name who audited (the assessor on the HAS report).",
                 "source_reference": "Give the HAS system's report number (or the paper report's reference)."}
        return None, _refuse(f"{key}_required", words[key])
    if len(v) > TEXT_MAX[key]:
        return None, _refuse(f"{key}_too_long", f"At most {TEXT_MAX[key]} characters.")
    return v, None


class AuditNewView(APIView):
    """POST office/has/audits/new: enter one audit typed from the HAS report, or a CORRECTION of one (replaces + reason).
    Body: {"abattoir_code", "audit_date" (YYYY-MM-DD), "assessor", "verified_by", "source_reference",
           red meat: "scores": {"A": .., ..., "J": ..} (0 to 100, two decimals at most); poultry: "final": ..;
           a correction: "replaces": audit_id, "reason"}.
    The platform does the arithmetic (has/scoring.py) and stores the form code with the audit and the weight with every score."""
    http_method_names = ["post", "options"]
    required_permission = "has.write"
    KEYS = {"abattoir_code", "audit_date", "assessor", "verified_by", "source_reference", "scores", "final", "replaces", "reason"}

    def post(self, request):
        person = _person(request)
        d = request.data
        if not isinstance(d, dict) or set(d) - self.KEYS:
            return _refuse("malformed", "the request does not have the agreed shape")
        ab = Abattoir.objects.filter(code=str(d.get("abattoir_code") or ""), active=True).first()
        if ab is None:
            raise Http404
        if not in_scope(person, "has.write", ab.pk):
            raise PermissionDenied("this abattoir is not in your scope")
        kind = kinds_of([ab])[ab.pk]
        if kind["species"] not in ("R", "P"):
            return _refuse("form_to_confirm", "The HAS form for game and ostrich is not confirmed yet: nothing can be entered for this abattoir.")
        try:
            audit_date = datetime.date.fromisoformat(str(d.get("audit_date") or ""))
        except ValueError:
            return _refuse("bad_date", "Give the audit date (the date on the HAS report).")
        if audit_date > today_sa():
            return _refuse("future_date", "The audit date cannot be after today.")
        if audit_date < EARLIEST:
            return _refuse("bad_date", f"The audit date cannot be before {EARLIEST.year}.")
        vals = {}
        for key, required in (("assessor", True), ("verified_by", False), ("source_reference", True)):
            vals[key], bad = _text(d, key, required)
            if bad:
                return bad
        if kind["species"] == "R":
            sc = d.get("scores")
            if d.get("final") not in (None, ""):
                return _refuse("malformed", "A red meat audit gives the category scores; the platform works out the final score.")
            if not isinstance(sc, dict) or set(sc) != set(S.LETTERS):
                return _refuse("scores_required", "Give every category score, A to J.")
            scores = []
            for k in S.LETTERS:
                n = _number(sc[k])
                if n is None:
                    return _refuse("bad_score", f"Category {k}: a score from 0 to 100 with at most two decimals.")
                scores.append(n)
            final = S.final_score(scores)
            rating = S.rating_of(final, scores)
            form = S.FORM_RED
        else:
            if d.get("scores") not in (None, {}):
                return _refuse("malformed", "Poultry shows the final score only until its categories and weights are confirmed.")
            n = _number(d.get("final"))
            if n is None:
                return _refuse("bad_score", "The final score: a number from 0 to 100 with at most two decimals.")
            scores, final, rating, form = None, float(n), S.rating_of(float(n), None), S.FORM_POULTRY
        replaces_id = d.get("replaces")
        reason = d.get("reason") or ""
        if not isinstance(reason, str) or len(reason) > REASON_MAX:
            return _refuse("malformed", f"The reason may have at most {REASON_MAX} characters.")
        reason = reason.strip()
        with transaction.atomic():
            Abattoir.objects.select_for_update().filter(pk=ab.pk).first()      # one writer per abattoir at a time
            old = None
            if replaces_id:
                try:
                    old = HasAudit.objects.select_related("replaced_by").filter(pk=uuid.UUID(str(replaces_id)), abattoir=ab).first()
                except ValueError:
                    old = None
                if old is None:
                    return _refuse("not_found", "The audit to correct is not on file for this abattoir.", 404)
                if old.withdrawn_at is not None or hasattr(old, "replaced_by"):
                    return _refuse("not_current", "That audit was already corrected or withdrawn: reload the page.", 409)
                if not reason:
                    return _refuse("reason_required", "Write why the audit is corrected.")
            elif reason:
                return _refuse("malformed", "A reason is given only with a correction.")
            dup = (HasAudit.objects.filter(abattoir=ab, withdrawn_at__isnull=True, replaced_by__isnull=True,
                                           source_reference__iexact=vals["source_reference"]))
            if old is not None:
                dup = dup.exclude(pk=old.pk)
            if dup.exists():
                return _refuse("already_entered", f"An audit with report number {vals['source_reference']} is already on file for "
                                                  "this abattoir. Correct that one instead.", 409)
            a = HasAudit.objects.create(abattoir=ab, form_code=form, audit_date=audit_date, final_score=final, rating=rating,
                                        entered_by=person, replaces=old, change_reason=reason if old else "", **vals)
            if scores is not None:
                HasCategoryScore.objects.bulk_create([HasCategoryScore(audit=a, category=k, score=s, weight=S.WEIGHTS[k])
                                                      for k, s in zip(S.LETTERS, scores)])
        a = HasAudit.objects.select_related("entered_by").prefetch_related("category_scores").get(pk=a.pk)
        return Response({"audit": audit_json(a, today_sa(), detail=True)}, status=201)


class AuditWithdrawView(APIView):
    """POST office/has/audits/<audit_id>/withdraw {"reason"}: an audit entered in error is withdrawn (kept, marked, with who, when, why)."""
    http_method_names = ["post", "options"]
    required_permission = "has.write"

    def post(self, request, audit_id):
        person = _person(request)
        try:
            a = HasAudit.objects.select_related("abattoir").filter(pk=uuid.UUID(str(audit_id))).first()
        except ValueError:
            a = None
        if a is None:
            raise Http404
        if not in_scope(person, "has.write", a.abattoir_id):
            raise PermissionDenied("this abattoir is not in your scope")
        d = request.data
        if not isinstance(d, dict) or set(d) - {"reason"}:
            return _refuse("malformed", "the request does not have the agreed shape")
        reason = d.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            return _refuse("reason_required", "Write why the audit is withdrawn.")
        if len(reason) > REASON_MAX:
            return _refuse("malformed", f"The reason may have at most {REASON_MAX} characters.")
        with transaction.atomic():
            Abattoir.objects.select_for_update().filter(pk=a.abattoir_id).first()
            a = HasAudit.objects.select_related("replaced_by").get(pk=a.pk)
            if a.withdrawn_at is not None or hasattr(a, "replaced_by"):
                return _refuse("not_current", "That audit was already corrected or withdrawn: reload the page.", 409)
            HasAudit.objects.filter(pk=a.pk).update(withdrawn_at=timezone.now(), withdrawn_by=person, withdrawn_reason=reason.strip())
        a = HasAudit.objects.select_related("entered_by", "withdrawn_by").prefetch_related("category_scores").get(pk=a.pk)
        return Response({"audit": audit_json(a, today_sa(), detail=True)})
