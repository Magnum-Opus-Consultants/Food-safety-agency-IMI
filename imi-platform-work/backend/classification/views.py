"""Routes of the Classification and APS tab (Louis's office design, More > Classification and APS), under /api/v1/office/.

Read: 'classification.read' (head office, IMI manager, CEO, regional manager and assistant, PEO, NEO, industry, vet), each in its own
scope. The classifier's evaluation (twice a year) is an FSA internal record: only with 'classification.evaluations.read' (head office, IMI
manager, CEO, regional manager and assistant); the design hides it from the PEO, the NEO and industry. Enter or change a month's return:
'classification.write' (head office, IMI manager, regional manager and assistant), in scope. Read-only roles never write.
"""
import datetime

from django.db import transaction
from django.http import Http404
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from has.views import NO_STORE, _iso, _person, _refuse, fsa_abattoirs, kinds_of, today_sa
from people.models import Abattoir
from people.scope import abattoirs_in_scope, in_scope, permissions_of

from .models import ApsReturn, ClassificationReturn

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
EARLIEST = datetime.date(2015, 1, 1)
COUNT_MAX = 1_000_000
REASON_MAX = 1000
CLASSIFIER_MAX = 200


def month_label(d):
    return f"{MONTHS[d.month - 1]} {d.year}"


def month_of(text):
    """'2026-10' -> date(2026, 10, 1), or None."""
    try:
        y, m = str(text or "").split("-")
        if len(y) != 4 or len(m) != 2:
            return None
        return datetime.date(int(y), int(m), 1)
    except ValueError:
        return None


def this_month():
    t = today_sa()
    return datetime.date(t.year, t.month, 1)


def months_back(n=24):
    d = this_month()
    out = []
    for _ in range(n):
        out.append(d)
        d = (d - datetime.timedelta(days=1)).replace(day=1)
    return out


def daily_records_cattle_many(abattoir_ids, month):
    """{abattoir_id: cattle slaughtered in the month according to the daily records}, for the abattoirs whose daily records of that month
    have a cattle count (the others are absent). The Production head counts of species Cattle, read the way ledger.production.current_rows
    reads them (per day and row the latest applied entry in ledger order counts; a cleared row is gone), for all the abattoirs in ONE query.
    Read only (ledger)."""
    try:
        from django.db.models import OuterRef, Subquery

        from ledger.models import Entry, LedgerEvent
    except ImportError:
        return {}
    nxt = (month + datetime.timedelta(days=32)).replace(day=1)
    seq = LedgerEvent.objects.filter(record_id=OuterRef("record_id"), event_type="entry", ref_id=OuterRef("entry_id")).values("chain_seq")[:1]
    rows = {}
    try:
        qs = (Entry.objects.filter(record__abattoir_id__in=list(abattoir_ids), record__record_date__gte=month, record__record_date__lt=nxt,
                                   part="production", item_key="prod.count", status="applied")
              .annotate(chain_seq=Subquery(seq)).order_by("record_id", "chain_seq")
              .values_list("record__abattoir_id", "record_id", "slot", "value_json"))
        for ab_id, rec_id, slot, v in qs:
            k = (ab_id, rec_id, slot)
            if (v or {}).get("cleared"):
                rows.pop(k, None)
            else:
                rows[k] = v or {}
    except Exception:                                    # noqa: BLE001 - the ledger is its own app; never break this tab over it
        return {}
    out = {}
    for (ab_id, _, _), v in rows.items():
        if v.get("species") == "Cattle" and isinstance(v.get("head"), int) and not isinstance(v.get("head"), bool):
            out[ab_id] = out.get(ab_id, 0) + v["head"]
    return out


def daily_records_cattle(abattoir, month):
    """Cattle slaughtered in the month according to the daily records, or None when no daily record of that month has a cattle count."""
    return daily_records_cattle_many([abattoir.pk], month).get(abattoir.pk)


def has_cattle(ab):
    """Does the abattoir slaughter cattle (a line with Cattle; an abattoir with no line listed is taken to)? A pig or sheep abattoir never
    has a cattle classification return."""
    lines = list(ab.lines.all())
    return not lines or any("Cattle" in (ln.species or []) for ln in lines)


def _who(r):
    return r.entered_by.display_name if r.entered_by_id else r.entered_note


def cls_json(r, show_eval):
    d = {"return_id": str(r.return_id), "slaughtered": r.slaughtered, "a": r.class_a, "ab": r.class_ab, "b": r.class_b, "c": r.class_c,
         "classifier": r.classifier, "entered_by": _who(r), "entered_at": _iso(r.entered_at), "change_reason": r.change_reason,
         "replaces": str(r.replaces_id) if r.replaces_id else None}
    if show_eval:
        d["evaluation_due"] = r.evaluation_due.strftime("%Y-%m") if r.evaluation_due else None
        d["evaluation_due_label"] = f"{MONTHS[r.evaluation_due.month - 1][:3]} {r.evaluation_due.year}" if r.evaluation_due else None
    return d


def aps_json(r):
    return {"return_id": str(r.return_id), "quality": r.quality_deviations, "brine": r.brine_deviations,
            "labelling": r.labelling_deviations, "check_sheet_signed": r.check_sheet_signed, "entered_by": _who(r),
            "entered_at": _iso(r.entered_at), "change_reason": r.change_reason, "replaces": str(r.replaces_id) if r.replaces_id else None}


def _chains(model, abattoir_ids, month):
    """{abattoir_id: [current, earlier, ...]} for the month (newest first)."""
    out = {}
    for r in model.objects.filter(abattoir_id__in=abattoir_ids, month=month).select_related("entered_by").order_by("-entered_at"):
        out.setdefault(r.abattoir_id, []).append(r)
    return out


class OverviewView(APIView):
    """GET office/classification/overview?month=YYYY-MM: the month's classification (red meat FSA clients) and APS (poultry FSA clients)
    in the caller's scope, each with its current return and the earlier versions. Without a month: the newest month with a return in
    scope, else last month."""
    http_method_names = ["get", "options"]
    required_permission = "classification.read"

    def get(self, request):
        person = _person(request)
        perms = permissions_of(person)
        show_eval = "classification.evaluations.read" in perms
        rows = fsa_abattoirs(person, "classification.read")
        red = [a for a, k in rows if k["species"] == "R"]
        pou = [a for a, k in rows if k["species"] == "P"]
        month = month_of(request.query_params.get("month"))
        if request.query_params.get("month") and (month is None or month > this_month() or month < EARLIEST):
            return _refuse("bad_month", "Choose a month (YYYY-MM) from 2015 up to this month.")
        if month is None:
            newest = [m for m in (ClassificationReturn.objects.filter(abattoir__in=red).order_by("-month").values_list("month", flat=True).first(),
                                  ApsReturn.objects.filter(abattoir__in=pou).order_by("-month").values_list("month", flat=True).first()) if m]
            month = max(newest) if newest else (this_month() - datetime.timedelta(days=1)).replace(day=1)
        writable = set(abattoirs_in_scope(person, "classification.write").values_list("pk", flat=True)) if "classification.write" in perms else set()
        cls = _chains(ClassificationReturn, [a.pk for a in red], month)
        cattle = daily_records_cattle_many([a.pk for a in red], month)
        aps = _chains(ApsReturn, [a.pk for a in pou], month)
        cls_rows = []
        for a in red:
            chain = cls.get(a.pk, [])
            cls_rows.append({"code": a.code, "name": a.name, "province": a.province, "can_enter": a.pk in writable, "has_cattle": has_cattle(a),
                             "current": cls_json(chain[0], show_eval) if chain else None,
                             "history": [cls_json(r, show_eval) for r in chain[1:]],
                             "daily_records_cattle": cattle.get(a.pk)})
        aps_rows = []
        for a in pou:
            chain = aps.get(a.pk, [])
            aps_rows.append({"code": a.code, "name": a.name, "province": a.province, "can_enter": a.pk in writable,
                             "current": aps_json(chain[0]) if chain else None, "history": [aps_json(r) for r in chain[1:]]})
        return Response({"month": month.strftime("%Y-%m"), "month_label": month_label(month),
                         "months": [{"value": m.strftime("%Y-%m"), "label": month_label(m)} for m in months_back()],
                         "can_enter": bool(writable & {a.pk for a in red + pou}), "show_evaluations": show_eval,
                         "classification": {"rows": cls_rows}, "aps": {"rows": aps_rows}}, headers=NO_STORE)


# ---------------- writing ----------------
def _count(v, label):
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= COUNT_MAX:
        return None, _refuse("bad_number", f"{label}: a whole number from 0 to {COUNT_MAX:,}.".replace(",", " "))
    return v, None


def _common(request, permission_species, keys):
    """The checks every return shares: shape, abattoir, scope, species, month, the replace chain. Returns (ctx, refusal)."""
    person = _person(request)
    d = request.data
    if not isinstance(d, dict) or set(d) - keys:
        return None, _refuse("malformed", "the request does not have the agreed shape")
    ab = Abattoir.objects.filter(code=str(d.get("abattoir_code") or ""), active=True).first()
    if ab is None:
        raise Http404
    if not in_scope(person, "classification.write", ab.pk):
        raise PermissionDenied("this abattoir is not in your scope")
    k = kinds_of([ab])[ab.pk]
    if not k["client"] or k["species"] != permission_species:
        words = {"R": "Classification is entered for red meat FSA clients.", "P": "APS is entered for poultry FSA clients."}
        return None, _refuse("wrong_species", words[permission_species])
    month = month_of(d.get("month"))
    if month is None or month > this_month() or month < EARLIEST:
        return None, _refuse("bad_month", "Choose a month (YYYY-MM) from 2015 up to this month.")
    reason = d.get("reason") or ""
    if not isinstance(reason, str) or len(reason) > REASON_MAX:
        return None, _refuse("malformed", f"The reason may have at most {REASON_MAX} characters.")
    return {"person": person, "d": d, "ab": ab, "month": month, "reason": reason.strip(), "replaces": d.get("replaces") or None}, None


def _chain_check(model, ctx, **filters):
    """Inside the transaction: the current return of the month must be the one the caller saw (replaces), with a reason."""
    cur = model.objects.filter(abattoir=ctx["ab"], month=ctx["month"], replaced_by__isnull=True, **filters).first()
    if cur is None:
        if ctx["replaces"]:
            return None, _refuse("changed_meanwhile", "This month's return changed meanwhile: reload the page.", 409)
        if ctx["reason"]:
            return None, _refuse("malformed", "A reason is given only when a return is changed.")
        return None, None
    if str(cur.return_id) != str(ctx["replaces"] or ""):
        return None, _refuse("changed_meanwhile" if ctx["replaces"] else "already_entered",
                             "This month's return changed meanwhile: reload the page." if ctx["replaces"]
                             else "A return for this month is already on file: change that one.", 409)
    if not ctx["reason"]:
        return None, _refuse("reason_required", "Write why this month's return is changed.")
    return cur, None


class ClassificationNewView(APIView):
    """POST office/classification/returns/new: a month's cattle classification of a red meat FSA client, or a change of it.
    Body: {"abattoir_code", "month" (YYYY-MM), "slaughtered", "a", "ab", "b", "c", "classifier" ("" = the abattoir's own, not FSA),
           "evaluation_due" (YYYY-MM or "", FSA internal), and for a change "replaces": the current return_id, "reason"}.
    The design's check: A + AB + B + C = cattle slaughtered."""
    http_method_names = ["post", "options"]
    required_permission = "classification.write"
    KEYS = {"abattoir_code", "month", "slaughtered", "a", "ab", "b", "c", "classifier", "evaluation_due", "replaces", "reason"}

    def post(self, request):
        ctx, bad = _common(request, "R", self.KEYS)
        if bad:
            return bad
        d = ctx["d"]
        vals = {}
        for key, label in (("slaughtered", "Cattle slaughtered"), ("a", "A"), ("ab", "AB"), ("b", "B"), ("c", "C")):
            vals[key], bad = _count(d.get(key), label)
            if bad:
                return bad
        total = vals["a"] + vals["ab"] + vals["b"] + vals["c"]
        if total != vals["slaughtered"]:
            return _refuse("classes_do_not_add_up", f"A + AB + B + C = {total}, but the cattle slaughtered are {vals['slaughtered']}: "
                                                    "they must be equal.")
        classifier = d.get("classifier") or ""
        if not isinstance(classifier, str) or len(classifier.strip()) > CLASSIFIER_MAX:
            return _refuse("malformed", f"The classifier's name may have at most {CLASSIFIER_MAX} characters.")
        due = None
        if d.get("evaluation_due"):
            if "classification.evaluations.read" not in permissions_of(ctx["person"]):
                return _refuse("malformed", "the request does not have the agreed shape")
            due = month_of(d.get("evaluation_due"))
            if due is None:
                return _refuse("bad_month", "The classifier's next evaluation: a month (YYYY-MM).")
            if not classifier.strip():
                return _refuse("malformed", "An evaluation is kept for an FSA classifier only (the abattoir's own is not FSA's).")
        with transaction.atomic():
            Abattoir.objects.select_for_update().filter(pk=ctx["ab"].pk).first()
            old, bad = _chain_check(ClassificationReturn, ctx, species="cattle")
            if bad:
                return bad
            r = ClassificationReturn.objects.create(
                abattoir=ctx["ab"], month=ctx["month"], species="cattle", slaughtered=vals["slaughtered"], class_a=vals["a"],
                class_ab=vals["ab"], class_b=vals["b"], class_c=vals["c"], classifier=classifier.strip(), evaluation_due=due,
                entered_by=ctx["person"], replaces=old, change_reason=ctx["reason"] if old else "")
        r = ClassificationReturn.objects.select_related("entered_by").get(pk=r.pk)
        return Response({"return": cls_json(r, "classification.evaluations.read" in permissions_of(ctx["person"]))}, status=201)


class ApsNewView(APIView):
    """POST office/classification/aps/new: a month's APS deviations of a poultry FSA client, or a change of it.
    Body: {"abattoir_code", "month" (YYYY-MM), "quality", "brine", "labelling", "check_sheet_signed" (true/false),
           and for a change "replaces": the current return_id, "reason"}."""
    http_method_names = ["post", "options"]
    required_permission = "classification.write"
    KEYS = {"abattoir_code", "month", "quality", "brine", "labelling", "check_sheet_signed", "replaces", "reason"}

    def post(self, request):
        ctx, bad = _common(request, "P", self.KEYS)
        if bad:
            return bad
        d = ctx["d"]
        vals = {}
        for key, label in (("quality", "Quality deviations"), ("brine", "Brine injection deviations"), ("labelling", "Labelling deviations")):
            vals[key], bad = _count(d.get(key), label)
            if bad:
                return bad
        if not isinstance(d.get("check_sheet_signed"), bool):
            return _refuse("malformed", "Say whether the check sheet is signed (yes or no).")
        with transaction.atomic():
            Abattoir.objects.select_for_update().filter(pk=ctx["ab"].pk).first()
            old, bad = _chain_check(ApsReturn, ctx)
            if bad:
                return bad
            r = ApsReturn.objects.create(abattoir=ctx["ab"], month=ctx["month"], quality_deviations=vals["quality"],
                                         brine_deviations=vals["brine"], labelling_deviations=vals["labelling"],
                                         check_sheet_signed=d["check_sheet_signed"], entered_by=ctx["person"], replaces=old,
                                         change_reason=ctx["reason"] if old else "")
        r = ApsReturn.objects.select_related("entered_by").get(pk=r.pk)
        return Response({"return": aps_json(r)}, status=201)

