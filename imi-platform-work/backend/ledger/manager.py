"""Item 10: the manager page's read-only data, filtered by scope. Every route declares its permission."""
import datetime
import uuid

from django.db import IntegrityError, connection, transaction
from django.http import Http404
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from alerts.models import Alert, AlertAck
from people.scope import abattoirs_in_scope, in_scope

from .decisions import morning_extra
from .models import DailyRecord, Decision, DecisionResolution, Entry, LedgerEvent, LineRelease, NonConformance
from .state import record_state
from .sync import SA
from .views import person_of, record_in_scope


def _iso(t):
    return t.astimezone(SA).isoformat(timespec="seconds") if t else None


class ManagerTodayView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "record.read"

    def get(self, request):
        from .production import manager_line
        person = person_of(request)
        raw = request.query_params.get("date")
        try:
            day = datetime.date.fromisoformat(raw) if raw else datetime.datetime.now(SA).date()
        except ValueError:
            return Response({"detail": "date must be YYYY-MM-DD"}, status=400)
        abs_ = abattoirs_in_scope(person, "record.read")
        rows = []
        for rec in DailyRecord.objects.select_related("abattoir", "form_version").filter(record_date=day, abattoir__in=abs_).order_by("abattoir__code", "shift"):
            st = record_state(rec, for_list=True)
            rows.append({"record_id": st["record_id"], "abattoir_code": st["abattoir_code"], "abattoir_name": rec.abattoir.name,
                         "shift": st["shift"], "record_date": st["record_date"], "morning_state": st["morning_state"],
                         "decision": st["decision"], "out_of_date": st["out_of_date"], "instruction_active": st["instruction_active"],
                         "needs_resolution": st["needs_resolution"], "open_holds": len(st["open_holds"]), "closed": st.get("closed", False),
                         "missing_count": len(st["missing"]) + len(st["am_missing"]), "fails_count": len(st["fails"]),
                         "redecision_allowed": st.get("redecision_allowed", False), "redecision_used": st.get("redecision_used", False),
                         "resign_due": st.get("resign_due", False), "signed_again": st.get("resigned_at") is not None,
                         "late_count": st.get("late_count", 0), "late_max_hours": st.get("late_max_hours", 0), "findings_count": len(st["findings"]), "findings": [f["text"] for f in st["findings"]],
                         "hints": st["hints"], "form_version_no": st["form_version_no"],
                         "state_vet_pending": st.get("disease_steps", {}).get("state_vet_pending", False),
                         "disease_raised": st.get("disease_steps", {}).get("raised", False),     # A3b: the C015 print is offered
                         "ca_open": st.get("ca_open", 0),
                         "deviations": [d["text"] for d in st.get("deviations", [])],      # Louis, 14 Nov 2026: fewer readings than the site's number
                         "stop_after_close_open": st.get("stop_after_close_open", False),
                         "stops_after_close": st.get("stops_after_close", []),
                         "stop_after_close_flags": sorted({f for s in st.get("stops_after_close", []) for f in s["flags"]}),
                         "placeholder_form": rec.form_version.placeholder,
                         # batch A, A13 (B2): the Morning report e-mail's state for this record
                         "report_mail": report_mail_line(rec, st.get("closed", False)),
                         # Louis, 16 Nov 2026 (sheet 2, answer 6): an older site number kept for this day is shown, never changed
                         "older_number_flags": older_number_flags(rec),
                         # Production (spec 29 Nov 2026): the day's Production state (not started / in progress / done / locked), totals,
                         # flags, detained carcasses open or decided, the notifiable question and the open issues
                         "production": manager_line(st.get("production"))})
        return Response({"date": day.isoformat(), "records": rows}, headers={"Cache-Control": "no-store"})


def _disease_status(a):
    """suspected or confirmed, read from the answer that made the alert (None for other alert types)."""
    if a.alert_type != "notifiable_disease" or a.cause_table != "ledger_entry":
        return None
    e = Entry.objects.filter(pk=a.cause_id).first()
    vj = (e.value_json or {}) if e else {}
    return vj.get("status") or vj.get("notifiable")      # Production: a condemnation on the notifiable_trigger list counts as suspected


def _alert_view(a, me):
    acks = list(a.acks.select_related("person").order_by("acked_at"))
    return {"alert_id": str(a.alert_id), "alert_type": a.alert_type, "summary": a.summary, "record_id": str(a.record_id),
            "abattoir_code": a.abattoir.code, "disease": a.disease, "disease_status": _disease_status(a), "created_at": _iso(a.created_at),
            "updates": a.joined.count(), "latest_update": _iso(a.joined.order_by("-created_at").first().created_at) if a.joined.exists() else None,
            "seen_by": [{"by": k.person.display_name, "at": _iso(k.acked_at)} for k in acks],
            "seen_by_me": any(k.person_id == me.person_id for k in acks)}


class ManagerAlertsView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "alert.read"

    def get(self, request):
        person = person_of(request)
        since = datetime.datetime.now(SA) - datetime.timedelta(days=7)
        abs_ = abattoirs_in_scope(person, "alert.read")
        qs = Alert.objects.select_related("abattoir").filter(joined_to__isnull=True, abattoir__in=abs_, created_at__gte=since).order_by("-created_at")
        from people.scope import permissions_of
        return Response({"alerts": [_alert_view(a, person) for a in qs[:200]], "can_ack": "alert.ack" in permissions_of(person)},
                        headers={"Cache-Control": "no-store"})


class AlertAckView(APIView):
    http_method_names = ["post", "options"]
    required_permission = "alert.ack"

    def post(self, request, alert_id):
        person = person_of(request)
        try:
            a = Alert.objects.get(pk=uuid.UUID(str(alert_id)), joined_to__isnull=True)
        except (Alert.DoesNotExist, ValueError):
            raise Http404
        if not in_scope(person, "alert.ack", a.abattoir_id):
            raise PermissionDenied("this alert is not in your scope")
        try:
            with transaction.atomic():
                AlertAck.objects.create(alert=a, person=person)
        except IntegrityError:
            pass                                            # already seen by this person: nothing changes
        return Response(_alert_view(a, person))


def _what(e, viewer=None, abattoir=None):
    """One ledger line in words. `viewer`/`abattoir` (Fable part 2 P1-1): an FSA staff member's name beside a 'typed by the recipient'
    flag, and the raise flag 'the raiser named himself as the recipient', are shown only to those who may see the staff name."""
    t, ref = e.event_type, e.ref_id
    if t == "entry":
        x = Entry.objects.filter(pk=ref).first()
        if x is None:
            return "entry (row missing)"
        val = x.answer or x.value_text or (x.value_json or {})
        return f"{x.part} {x.item_key} #{x.slot}: {val}" + (" [held]" if x.status == "held" else "") + (" [by correction]" if x.via_correction_id else "")
    if t == "decision":
        d = Decision.objects.filter(pk=ref).first()
        return f"decision {d.decision_seq}: {'MAY commence' if d.verdict == 'may' else 'may NOT commence'}" + (f" ({d.reasons})" if d.reasons else "") if d else "decision (row missing)"
    if t == "resolution":
        r = DecisionResolution.objects.filter(pk=ref).first()
        if r is None:
            return "resolution (row missing)"
        from .decisions import is_post_close_stop
        if is_post_close_stop(r.record, r.decision):
            return f"stop after the close resolved by {r.resolved_by.display_name}, action taken: {r.resolution_text}"
        return f"resolution: {r.resolution_text}"
    if t == "non_conformance":
        n = NonConformance.objects.filter(pk=ref).first()
        return f"non-conformance {n.car_number} {n.level}: {n.description}" if n else "non-conformance (row missing)"
    if t == "nc_detail":                        # batch A, A1 (addendum 11): the raise details of a non-conformance
        from .car import detail_view
        from .models import NcDetail
        d = NcDetail.objects.filter(pk=ref).first()
        if d is None:
            return "CAR details (row missing)"
        v = detail_view(d, viewer, abattoir)
        return (f"CAR {d.car_ref} details: to the {v['recipient_type_label']}, due {v['due_on'] or 'not set'}"
                + (f", replaces {d.replaces_car_ref}" if d.replaces_car_ref else "") + (f" [{'; '.join(v['flag_texts'])}]" if v["flags"] else ""))
    if t == "morning_close":
        return "Morning closed (signed with a finger signature)"
    if t == "reading_deviation":
        from .deviation import item_text
        from .models import ReadingDeviation
        x = ReadingDeviation.objects.filter(pk=ref).first()
        return ("DEVIATION (regional manager alerted): " + "; ".join(item_text(i) for i in x.items)) if x else "reading deviation (row missing)"
    if t == "morning_resign":
        return "Morning signed again after the decision was recorded again (finger signature)"
    if t == "disease_notification":
        from .models import DiseaseNotification
        n = DiseaseNotification.objects.filter(pk=ref).first()
        if n is None:
            return "disease notification (row missing)"
        who = "regional manager phoned" if n.step == "rm_phoned" else ("State vet notified" if n.notified else "State vet NOT yet notified")
        return f"notifiable disease: {who}" + (f" at {_iso(n.notified_at)}" if n.notified_at else "") + (f" ({n.how})" if n.how else "")
    if t == "corrective_action":
        from .models import CorrectiveAction
        c = CorrectiveAction.objects.filter(pk=ref).first()
        return f"corrective action {c.item_key} #{c.slot}: {c.action} (responsible: {c.person_responsible})" if c else "corrective action (row missing)"
    if t == "ca_signoff":
        from .models import CaSignoff
        s = CaSignoff.objects.filter(pk=ref).select_related("ca").first()
        if s is None:
            return "corrective action sign-off (row missing)"
        return f"corrective action completed, signed: {s.ca.item_key} #{s.ca.slot}" + (f"; re-check {s.recheck_value} ({s.recheck_result})" if s.recheck_value is not None else "")
    if t == "disease_report":
        from .models import DiseaseReport
        r = DiseaseReport.objects.filter(pk=ref).first()
        return f"notifiable disease case numbers: batch {r.batch_size}, cases {r.cases}" if r else "disease case numbers (row missing)"
    if t == "vet_decision":                     # vet slice 2 (addendum 08 4.4): the mark is shown wherever the line is shown
        from .models import VetDecision
        from .vet import OUTCOME_LABELS, mark_text
        d = VetDecision.objects.filter(pk=ref).select_related("vet", "detention").first()
        if d is None:
            return "vet decision (row missing)"
        s = f"vet decision on detained carcass {d.detention.value_text or d.detention.slot}: {OUTCOME_LABELS.get(d.outcome, d.outcome)}, {mark_text(d)}"
        if d.mode == "inspector_for_vet":
            return s + f"; vet signed the paper certificate: {'yes' if d.paper_signed else 'no'}"
        return s + ", signed" + ("; replaces an earlier line" if d.replaces_id else "") + (f" (why: {d.why})" if d.why else "")
    if t == "vet_confirmation":
        from .models import VetConfirmation
        c = VetConfirmation.objects.filter(pk=ref).select_related("confirmed_by").first()
        return f"vet confirmed the inspector's entry (signed): {c.confirmed_by.display_name}" if c else "vet confirmation (row missing)"
    if t in ("nc_wording_correction", "nc_critical_state", "nc_critical_end"):    # batch A part 2, A9: the hidden wording history, for managers only
        from .carcorrect import ledger_line
        return ledger_line(t, ref)
    if t == "nc_vet_check":                     # A14: the vet's check on site, with the mark
        from .models import NcVetCheck
        c = NcVetCheck.objects.filter(pk=ref).select_related("vet", "nc").first()
        from .car import typed_line_by
        who = typed_line_by(c.vet.display_name, c.flags, viewer, abattoir) if c else ""
        return (f"CAR {c.nc.car_number}: check on site by the vet ({who}), round {c.round_no}, effective: {'Yes' if c.effective else 'No'}"
                + ("" if c.counts else " (does not count)")) if c else "vet check (row missing)"
    if t == "line_release":
        r = LineRelease.objects.filter(pk=ref).first()
        return f"line released: {r.reason}" if r else "line release (row missing)"
    return t


class RecordLedgerView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "ledger.read"

    def get(self, request, record_id):
        viewer, rec = record_in_scope(request, record_id, ("ledger.read",))
        with connection.cursor() as cur:
            cur.execute("SELECT bad_seq, problem FROM imi_verify_chain(%s)", [str(rec.pk)])
            bad = cur.fetchone()
        # "what": the line as before (an answer named by its item key and slot); "text": an answer's line in the inspector's words, which
        # the office website shows (Louis, document section 2A: an entry is shown in the same format wherever it is seen; ledger/words.py).
        # "text" is null for the other lines: their "what" is already in words (the website shows text, else what).
        from .words import LedgerWords
        lw = LedgerWords(rec)
        events = [{"chain_seq": e.chain_seq, "event_type": e.event_type, "recorded_at": _iso(e.recorded_at), "what": _what(e, viewer, rec.abattoir),
                   "text": lw.line(e)}
                  for e in LedgerEvent.objects.filter(record_id=rec.pk).order_by("chain_seq")]
        out = {"record_id": str(rec.pk), "abattoir_code": rec.abattoir.code, "record_date": rec.record_date.isoformat(), "shift": rec.shift,
               "events": events, "chain_check": {"ok": bad is None, "first_bad_line": bad[0] if bad else None, "problem": bad[1] if bad else None}}
        for fn in LEDGER_VIEW_HOOKS:
            fn(rec, out)
        return Response(out, headers={"Cache-Control": "no-store"})


LEDGER_VIEW_HOOKS = []


def report_mail_line(rec, closed):
    """A13: what happened to the Morning report e-mail of this record (shown on the manager page)."""
    if not closed:
        return "report not sent: Morning not closed"
    from alerts.models import MorningReportMail
    ms = list(MorningReportMail.objects.filter(record=rec).order_by("mail_id"))
    if not ms:
        return "report not sent: no report recipient listed"
    last = ms[-1]
    words = {"queued": "queued", "withheld": "withheld: the report is out of date", "sent": "sent", "failed": "not sent yet (retrying)",
             "blocked_by_dev_guard": "blocked (development: only test addresses)", "gave_up": "NOT sent (gave up)"}
    return f"report {'(updated) ' if last.kind == 'updated' else ''}{words[last.state]}"


def older_number_flags(rec):
    """Louis, 16 Nov 2026 (second sheet, answer 6; Fable QA R5-Q6): a day opened on a phone whose time was earlier than a new site number
    set the same day KEEPS the older number (ledger/sync.py day.open, unchanged); this only SHOWS it to the regional manager."""
    if not rec.settings_snapshot:
        return []
    from people.site_settings import numbers_for
    at_arrival = numbers_for(rec.abattoir, rec.form_version, on=rec.record_date, set_before=rec.opened_at) or {}
    return [f"{k}: this day keeps {v} (the phone opened it before the number {at_arrival[k]} was set); the regional manager decides"
            for k, v in sorted(rec.settings_snapshot.items()) if k in at_arrival and at_arrival[k] != v]
