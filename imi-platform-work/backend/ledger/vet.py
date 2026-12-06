"""Vet slice 2: the vet's decision on a detained carcass (design addendum 08 sections 4.3 to 4.6; R28, R29, R30).

FROM LOUIS (14 Nov 2026, "1-agree", Q5 "agree"): vets get their own logins (role veterinarian); the inspector may enter the vet's
decision, marked "entered by the inspector for the vet"; where the vet is not a user that marked entry applies; when a vet who is a
user records his or her own decision it counts over the marked entry, the marked entry stays in the history, the inspector is told,
and the regional manager is alerted if the carcass was already released or disposed of.

- R28  'vet.marked' (the inspector's phone, through /api/v1/sync, permission sync.morning): mode is ALWAYS 'inspector_for_vet'. A
       payload asking for any other mode is refused ('not_a_vet'). The vet is picked from the abattoir's vet list (users and listed
       vets with no login). "Did the vet sign the PAPER certificate" (yes/no) is required.
- R29  POST /api/v1/vet/records/<id>/decide (vet.decide) and /confirm (vet.confirm): a signed-in vet of that abattoir, with a finger
       signature, never the person who made the marked entry. The vet's own decision counts; the line it replaces stays (history
       line: 'replaces' and 'why'); the person whose line was replaced gets a notification.
- R30  Nothing here looks at the Production lock, the Morning close or the day: vet lines always flow in. (The detention itself is
       Production capture, 'prod.detained', and stays under the lock, R13.)

The database holds the same walls on its own (ledger/0027, alerts/0008). Waiting for a vet never blocks anything.
"""
import datetime
import hashlib
import json
import uuid

from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.models import OuterRef, Q, Subquery
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from people.models import Assignment, Person
from people.scope import abattoirs_in_scope, in_scope

from .corrections import _signature
from .models import VET_OUTCOMES, DailyRecord, Entry, LedgerEvent, MessageReceipt, Notification, VetConfirmation, VetDecision
from .state import STATE_HOOKS
from .sync import SA, SQLSTATE_REASONS, Reject, _record_for, handler, text

DETAINED = "prod.detained"
OUTCOME_LABELS = {"passed": "Passed", "conditionally_passed_freezing": "Conditionally passed subject to freezing",
                  "partially_condemned": "Partially condemned", "condemned": "Condemned"}
RELEASED = ("passed", "conditionally_passed_freezing")     # "released" (Q5; Louis C1, 16 Nov 2026), or a disposal written; and (C4,
# Louis 16 Nov 2026) 'partially condemned' changed to 'condemned' (the rest had been released). The alert itself is the database's
# trigger imi_alert_on_vet_decision (alerts/0008, widened in alerts/0009).
DECISION_FIELDS = ("outcome", "portion", "reason", "disposal", "specimens")

SQLSTATE_REASONS.update({"IMI22": "not_a_detention", "IMI23": "not_a_vet", "IMI25": "own_entry", "IMI26": "vet_decision_changed"})


def _iso(t):
    return t.astimezone(SA).isoformat(timespec="seconds") if t else None


# ---------------- reading ----------------
def vet_list(abattoir):
    """The abattoir's vet list (addendum 4.1): active people with a current 'veterinarian' assignment there, with or without a login."""
    today = timezone.localdate()
    ids = (Assignment.objects.filter(role_id="veterinarian", scope_type="abattoir", scope_value=abattoir.code)
           .filter(Q(valid_from__isnull=True) | Q(valid_from__lte=today)).filter(Q(valid_to__isnull=True) | Q(valid_to__gte=today))
           .values_list("person_id", flat=True))
    return Person.objects.filter(pk__in=list(ids), active=True).order_by("display_name")


def _decisions_in_order(rec):
    seq = LedgerEvent.objects.filter(record_id=rec.pk, event_type="vet_decision", ref_id=OuterRef("decision_id")).values("chain_seq")[:1]
    return (VetDecision.objects.filter(record=rec).select_related("vet", "recorded_by")
            .annotate(chain_seq=Subquery(seq)).order_by("chain_seq"))


def current_decision(detention_id, lines):
    """R29 / addendum 4.5: the latest 'vet_own' line if any, else the latest 'inspector_for_vet' line (lines in ledger order)."""
    mine = [d for d in lines if d.detention_id == detention_id]
    own = [d for d in mine if d.mode == "vet_own"]
    if own:
        return own[-1]
    marked = [d for d in mine if d.mode == "inspector_for_vet"]
    return marked[-1] if marked else None


def mark_text(d):
    if d.mode == "inspector_for_vet":
        return f"entered by the inspector for {d.vet.display_name}"
    return f"the vet's own decision ({d.vet.display_name})"


def _line(d, conf):
    return {"decision_id": str(d.decision_id), "detention_entry_id": str(d.detention_id), "mode": d.mode, "mark": mark_text(d),
            "vet": d.vet.display_name, "vet_id": str(d.vet_id), "vet_is_user": bool(d.vet.has_login),
            "recorded_by": d.recorded_by.display_name, "at": _iso(d.recorded_at),
            **{k: getattr(d, k) for k in DECISION_FIELDS}, "outcome_label": OUTCOME_LABELS.get(d.outcome, d.outcome),
            "paper_signed": d.paper_signed, "replaces": str(d.replaces_id) if d.replaces_id else None, "why": d.why,
            "confirmed": {"by": conf.confirmed_by.display_name, "at": _iso(conf.confirmed_at)} if conf else None}


def current_detentions(rec):
    """The detained carcasses that count now: Production rows, so the latest line per row (slot) wins and a removed row (data null) is
    left out (spec 29 Nov 2026). A changed row is a new detention line: the vet's decision stays with the line it was recorded on."""
    from .state import entries_in_order
    latest = {}
    for e in entries_in_order(rec, part="production").filter(item_key=DETAINED).select_related("author"):
        latest[e.slot] = e
    return [latest[s] for s in sorted(latest) if not (latest[s].value_json or {}).get("cleared")]


def vet_state(rec, out):
    """Every detained carcass of the day with its current vet decision, the mark, and the whole history (nothing hidden)."""
    lines = list(_decisions_in_order(rec))
    confs = {c.decision_id: c for c in VetConfirmation.objects.filter(record=rec).select_related("confirmed_by")}
    detentions, awaiting = [], 0
    for e in current_detentions(rec):
        cur = current_decision(e.entry_id, lines)
        wait = bool(cur and cur.mode == "inspector_for_vet" and cur.vet.has_login and cur.decision_id not in confs)
        awaiting += wait
        v = e.value_json or {}
        detentions.append({"entry_id": str(e.entry_id), "slot": e.slot, "carcass": e.value_text or "", "detained_by": e.author.display_name,
                           "detained_at": _iso(e.entered_at), "species": v.get("species", ""), "reason": v.get("reason", ""),
                           "current": _line(cur, confs.get(cur.decision_id)) if cur else None,
                           "awaiting_vet_confirmation": wait,
                           "history": [_line(d, confs.get(d.decision_id)) for d in lines if d.detention_id == e.entry_id]})
    out["vet_detentions"] = detentions
    out["vet_awaiting_confirmation"] = awaiting


STATE_HOOKS.append(vet_state)


# ---------------- shared checks ----------------
def _detention(rec, p):
    """The detained carcass named by its entry id or (an offline phone) by the message that sent it."""
    q = Entry.objects.filter(record=rec, item_key=DETAINED)
    try:
        if isinstance(p.get("detention_entry_id"), str):
            e = q.filter(pk=uuid.UUID(p["detention_entry_id"])).first()
        elif isinstance(p.get("detention_message_id"), str):
            e = q.filter(message_id=uuid.UUID(p["detention_message_id"])).first()
        else:
            e = None
    except ValueError:
        e = None
    if e is None or (e.value_json or {}).get("cleared"):
        raise Reject("not_a_detention")           # a removed detained row (data null) is not a carcass to decide on
    return e


def _fields(p):
    if p.get("outcome") not in VET_OUTCOMES:
        raise Reject("bad_answer")
    f = {"outcome": p["outcome"], "portion": (text(p.get("portion") or "", 200)).strip(), "reason": (text(p.get("reason") or "", 500)).strip(),
         "disposal": (text(p.get("disposal") or "", 200)).strip(), "specimens": (text(p.get("specimens") or "", 200)).strip()}
    if f["outcome"] == "partially_condemned" and not f["portion"]:
        raise Reject("portion_required")              # C006: which portion was condemned
    return f


def _signed_hash(detention, fields, extra=None):
    """The fingerprint of exactly what the vet signs: the carcass line and the decision (addendum 4.6)."""
    shown = {"detention_entry_id": str(detention.entry_id), "carcass": detention.value_text or "", **fields, **(extra or {})}
    return hashlib.sha256(json.dumps(shown, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


# ---------------- R28: the inspector's marked entry (phone, /api/v1/sync) ----------------
MARKED_KEYS = {"detention_entry_id", "detention_message_id", "vet_id", "mode", "paper_signed", *DECISION_FIELDS}


@handler("vet.marked")
def vet_marked(ctx, permission):
    p = ctx.m["payload"]
    if set(p) - MARKED_KEYS:
        raise Reject("malformed")
    if p.get("mode", "inspector_for_vet") != "inspector_for_vet":
        raise Reject("not_a_vet")                     # R28: an inspector can never write the vet's own decision
    rec = _record_for(ctx, permission)
    det = _detention(rec, p)
    try:
        vet = vet_list(rec.abattoir).filter(pk=uuid.UUID(str(p.get("vet_id")))).first()
    except ValueError:
        vet = None
    if vet is None:
        raise Reject("not_a_vet")                     # the vet is picked from the abattoir's list, never typed
    if not isinstance(p.get("paper_signed"), bool):
        raise Reject("paper_signed_required")
    f = _fields(p)
    d = VetDecision.objects.create(message_id=ctx.mid, record=rec, detention=det, mode="inspector_for_vet", vet=vet, recorded_by=ctx.person,
                                   paper_signed=p["paper_signed"], **f)
    return {"decision_id": str(d.decision_id), "mark": mark_text(d), "awaiting_vet_confirmation": bool(vet.has_login)}


# ---------------- R29: the vet's own decision and the vet's confirmation (signed-in page, no phone token) ----------------
def _vet_record(request, record_id, permission):
    from .views import person_of
    me = person_of(request)
    if not getattr(me, "has_login", True):
        raise PermissionDenied("not permitted")
    try:
        rec = DailyRecord.objects.select_related("abattoir").get(pk=uuid.UUID(str(record_id)))
    except (DailyRecord.DoesNotExist, ValueError):
        raise Http404
    if not in_scope(me, permission, rec.abattoir_id):
        raise PermissionDenied("vet_out_of_scope")    # scope FIRST: an outsider learns nothing more
    return me, rec


def _vet_receipt(person, rec, kind, body):
    h = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
    return MessageReceipt.objects.create(message_id=uuid.uuid4(), device=None, person=person, msg_type=f"vet.{kind}", record=rec,
                                         content_hash=h, outcome="accepted", result={"kind": kind})


def _locked(rec):
    cur = connection.cursor()
    cur.execute("SET CONSTRAINTS ALL DEFERRED")
    cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [str(rec.pk)])


def _run(fn):
    try:
        with transaction.atomic():
            return fn()
    except Reject as r:
        return Response({"reason_code": r.code, **r.extra}, status=409 if r.code in ("own_entry", "vet_decision_changed", "already_confirmed") else 422)
    except IntegrityError as e:
        # only a duplicate (two confirmations of one marked line at once) is 'already_confirmed'; a CHECK refusal is not
        state = getattr(getattr(e, "__cause__", None), "sqlstate", None)
        return Response({"reason_code": "already_confirmed" if state == "23505" else SQLSTATE_REASONS.get(state, "refused_by_database")}, status=409)
    except DatabaseError as e:
        state = getattr(getattr(e, "__cause__", None), "sqlstate", None)
        return Response({"reason_code": SQLSTATE_REASONS.get(state, "refused_by_database")}, status=409)


class VetDecideView(APIView):
    """The vet's own decision on a detained carcass, with a finger signature (addendum 4.3). The payload names the decision the vet saw
    as counting ('replaces_decision_id', null when none): if another line came in meanwhile, it is refused (vet_decision_changed)."""
    http_method_names = ["post", "options"]
    required_permission = "vet.decide"
    KEYS = {"detention_entry_id", "replaces_decision_id", "why", "signature_png", *DECISION_FIELDS}

    def post(self, request, record_id):
        me, rec = _vet_record(request, record_id, self.required_permission)
        p = request.data if isinstance(request.data, dict) else {}

        def go():
            if set(p) - self.KEYS or "replaces_decision_id" not in p:
                raise Reject("malformed")
            _locked(rec)
            det = _detention(rec, p)
            f = _fields(p)
            png = _signature(p.get("signature_png"))
            lines = list(_decisions_in_order(rec))
            cur = current_decision(det.entry_id, lines)
            if (str(cur.decision_id) if cur else None) != p.get("replaces_decision_id"):
                raise Reject("vet_decision_changed", current=_line(cur, None) if cur else None)
            if any(d.detention_id == det.entry_id and d.mode == "inspector_for_vet" and d.recorded_by_id == me.pk for d in lines):
                raise Reject("own_entry")             # R29: never the person who made the marked entry
            why = (text(p.get("why") or "", 1000)).strip()
            if cur is not None and cur.outcome != f["outcome"] and not why:
                raise Reject("why_required")          # the history line says why the decision changed
            rcpt = _vet_receipt(me, rec, "decide", {k: v for k, v in p.items() if k != "signature_png"})
            d = VetDecision.objects.create(message=rcpt, record=rec, detention=det, mode="vet_own", vet=me, recorded_by=me, replaces=cur,
                                           why=why, signature_png=png, content_hash=_signed_hash(det, f), **f)
            if cur is not None:
                when = f"{rec.record_date.isoformat()} {rec.shift}"
                if cur.outcome != d.outcome:
                    msg = (f"{me.display_name} recorded the vet's own decision on detained carcass {det.value_text or det.slot} ({when}): "
                           f"{OUTCOME_LABELS[d.outcome]}. It counts over the earlier line ({OUTCOME_LABELS[cur.outcome]}, {mark_text(cur)}), "
                           f"which stays in the history. Why: {why}")
                else:
                    msg = (f"{me.display_name} recorded the vet's own decision on detained carcass {det.value_text or det.slot} ({when}): "
                           f"{OUTCOME_LABELS[d.outcome]}, the same outcome as the earlier line ({mark_text(cur)}).")
                Notification.objects.create(person=cur.recorded_by, record=rec, text=msg)
            return Response({"decision_id": str(d.decision_id), "replaces": str(cur.decision_id) if cur else None,
                             "signed_hash": d.content_hash}, headers={"Cache-Control": "no-store"})
        return _run(go)


class VetConfirmView(APIView):
    """The named vet confirms the inspector's marked entry, with a finger signature (addendum 4.4)."""
    http_method_names = ["post", "options"]
    required_permission = "vet.confirm"

    def post(self, request, record_id):
        me, rec = _vet_record(request, record_id, self.required_permission)
        p = request.data if isinstance(request.data, dict) else {}

        def go():
            if set(p) - {"decision_id", "signature_png"} or not isinstance(p.get("decision_id"), str):
                raise Reject("malformed")
            _locked(rec)
            try:
                d = VetDecision.objects.select_related("detention").filter(record=rec, pk=uuid.UUID(p["decision_id"]), mode="inspector_for_vet").first()
            except ValueError:
                d = None
            if d is None:
                raise Reject("not_a_detention")
            if d.recorded_by_id == me.pk:
                raise Reject("own_entry")
            if d.vet_id != me.pk:
                raise Reject("not_a_vet")             # only the vet the marked entry names confirms it
            if VetConfirmation.objects.filter(decision=d).exists():
                raise Reject("already_confirmed")
            if VetDecision.objects.filter(detention_id=d.detention_id, mode="vet_own").exists():
                raise Reject("vet_decision_changed")  # the vet's own decision already counts for this carcass
            png = _signature(p.get("signature_png"))
            rcpt = _vet_receipt(me, rec, "confirm", {"decision_id": p["decision_id"]})
            fh = _signed_hash(d.detention, {k: getattr(d, k) for k in DECISION_FIELDS}, {"confirms": str(d.decision_id)})
            c = VetConfirmation.objects.create(decision=d, record=rec, message=rcpt, confirmed_by=me, signature_png=png, content_hash=fh)
            return Response({"decision_id": str(d.decision_id), "confirmed_at": _iso(c.confirmed_at) if c.confirmed_at else None,
                             "signed_hash": fh}, headers={"Cache-Control": "no-store"})
        return _run(go)


class VetDetentionsView(APIView):
    """The vet's work list: today's and yesterday's detained carcasses at the vet's own abattoirs, each with its current decision and
    whether it waits for this vet's confirmation. Deny by default: vet.decide or vet.confirm, own abattoirs only."""
    http_method_names = ["get", "options"]
    required_permission = ("vet.decide", "vet.confirm")

    def get(self, request):
        from .views import person_of
        me = person_of(request)
        abs_ = abattoirs_in_scope(me, "vet.decide") | abattoirs_in_scope(me, "vet.confirm")
        today = timezone.now().astimezone(SA).date()
        out = []
        for rec in (DailyRecord.objects.select_related("abattoir").filter(abattoir__in=abs_, record_date__gte=today - datetime.timedelta(days=1))
                    .order_by("-record_date", "abattoir__code", "shift")[:50]):
            st = {}
            vet_state(rec, st)
            for d in st["vet_detentions"]:
                cur = d["current"]
                out.append({"record_id": str(rec.pk), "abattoir_code": rec.abattoir.code, "record_date": rec.record_date.isoformat(),
                            "shift": rec.shift, **d,
                            "waits_for_me": bool(d["awaiting_vet_confirmation"] and cur and cur["vet_id"] == str(me.pk))})
        return Response({"detentions": out}, headers={"Cache-Control": "no-store"})
