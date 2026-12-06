"""The mail helper (design 03, 2.6): picks up queued deliveries, sends, writes down every attempt, retries with growing
waits. TWO locks keep development mail inside the Mac:
  1. the program refuses to run with any mail backend other than Django's in-memory or file backend (no network);
  2. in development every address that does not end in '.invalid' is refused (state blocked_by_dev_guard).
Switching to a real sender is a setting that exists only on the live server and needs a Codex GO and Louis's word.
"""
import datetime

from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction
from django.utils import timezone

from .models import AlertDelivery, AlertDeliveryAttempt, MailerHeartbeat, MorningReportMail

SAFE_BACKENDS = {"django.core.mail.backends.locmem.EmailBackend", "django.core.mail.backends.filebased.EmailBackend"}
WAITS_MIN = [1, 2, 4, 8]          # then every 8 minutes
GIVE_UP_AFTER = 20                # ASSUMPTION: the design names the state, not the number
BATCH = 50


class MailerRefused(RuntimeError):
    pass


def assert_safe_backend():
    if settings.EMAIL_BACKEND not in SAFE_BACKENDS:
        raise MailerRefused(f"refusing: mail backend {settings.EMAIL_BACKEND} could reach the network; development sends only to "
                            "the in-memory or file catcher")


def dev_guard_allows(address):
    return address.strip().lower().endswith(".invalid")


def send_one(delivery, alert):
    link = f"{getattr(settings, 'IMI_MANAGER_URL', 'http://127.0.0.1:3480/manager')}?record={alert.record_id}"
    body = (f"{alert.summary}\n\nAlert type: {alert.alert_type}\nMade at: {timezone.localtime(alert.created_at):%Y-%m-%d %H:%M} "
            f"(South African time)\nOpen the manager page: {link}\n\nDEVELOPMENT: invented data only. This message never leaves this Mac.\n")
    EmailMessage(subject=f"IMI alert: {alert.summary}", body=body, from_email=settings.DEFAULT_FROM_EMAIL,
                 to=[delivery.recipient_address]).send(fail_silently=False)


def _next_wait(attempts):
    return datetime.timedelta(minutes=WAITS_MIN[attempts - 1] if attempts <= len(WAITS_MIN) else WAITS_MIN[-1])


def heartbeat():
    MailerHeartbeat.objects.update_or_create(id=1, defaults={"beat_at": timezone.now()})


def run_once():
    """One pass: every due delivery, each in its own transaction (FOR UPDATE SKIP LOCKED: two helpers never take the same)."""
    assert_safe_backend()
    done = 0
    while True:
        with transaction.atomic():
            d = (AlertDelivery.objects.select_for_update(skip_locked=True).select_related("alert")
                 .filter(state__in=["queued", "failed"], next_attempt_at__lte=timezone.now()).order_by("delivery_id").first())
            if d is None:
                break
            n = d.attempts + 1
            if getattr(settings, "IMI_ENV", "") != "production" and not dev_guard_allows(d.recipient_address):
                d.state, d.attempts, d.last_error = "blocked_by_dev_guard", n, "development: only .invalid addresses"
                AlertDeliveryAttempt.objects.create(delivery=d, attempt_no=n, outcome="blocked_by_dev_guard")
            else:
                try:
                    send_one(d, d.alert)
                    d.state, d.attempts, d.sent_at, d.last_error = "sent", n, timezone.now(), None
                    AlertDeliveryAttempt.objects.create(delivery=d, attempt_no=n, outcome="sent")
                except Exception as e:        # write it down; never lose the alert
                    d.attempts, d.last_error = n, str(e)[:500]
                    d.state = "gave_up" if n >= GIVE_UP_AFTER else "failed"
                    d.next_attempt_at = timezone.now() + _next_wait(n)
                    AlertDeliveryAttempt.objects.create(delivery=d, attempt_no=n, outcome=d.state, error=str(e)[:500])
            d.save(update_fields=["state", "attempts", "sent_at", "last_error", "next_attempt_at"])
            done += 1
        if done >= BATCH * 10:
            break
    done += send_reports_once()
    heartbeat()
    return done


# ---------------- Batch A part 1, A13: the Morning report e-mail, through the SAME two development locks ----------------
def report_text(rec):
    """(subject, body) of the Morning report, or None while the report is out of date or has no decision (as the page). The CAR lines
    show the recipient TYPE only; no recipient and no corrected-by name ever goes into the mail (PR-2)."""
    from ledger.state import record_state
    st = record_state(rec)
    if st["decision"] is None or st["out_of_date"]:
        return None
    d = st["decision"]
    lines = [f"Morning report: {st['abattoir_code']}, {st['record_date']}, {st['shift']}",
             f"Decision: {'Slaughter MAY commence' if d['verdict'] == 'may' else 'Slaughter may NOT commence'} ({d['decided_by']}, {d['decided_at']})"]
    if d.get("reasons"):
        lines.append(f"Reasons: {d['reasons']}")
    lines.append(f"Signed again after the one more decision: {'yes' if st.get('resigned_at') else 'no'}")
    lines.append(f"Findings: {'; '.join(f['text'] for f in st['findings']) or 'none'}")
    lines.append("")
    lines.append("Non-conformances raised on this day:")
    for c in st.get("cars", []) or []:
        lines.append(f"  {c['car_number']} {c['level'].upper() if c['level'] == 'Critical' else c['level']}, {c['area']}: "
                     f"{c['description'][:120]} (to the {c['recipient_type_label']}; immediate action: {c['immediate_action'] or '-'})")
    if not st.get("cars"):
        lines.append("  none")
    lines += ["", "FOLLOW UP TODAY (not part of the signed Morning):"]
    for c in (st.get("follow_up") or {}).get("cars", []):
        lines.append(f"  {c['car_number']} ({c['record_date']}) {c['level']}, to the {c['recipient_type_label']}: {c['status_text']}"
                     + (f"; {'; '.join(c['flag_texts'])}" if c["flag_texts"] else "") + (f"; {c['mark']}" if c.get("mark") else ""))
    if not (st.get("follow_up") or {}).get("cars"):
        lines.append("  nothing to follow up")
    lines += ["", "DEVELOPMENT: invented data only. This message never leaves this Mac."]
    return f"IMI Morning report: {st['abattoir_code']} {st['record_date']} {st['shift']}", "\n".join(lines)


def send_reports_once():
    assert_safe_backend()
    done = 0
    for _ in range(BATCH):
        with transaction.atomic():
            m = (MorningReportMail.objects.select_for_update(skip_locked=True).select_related("record__abattoir")
                 .filter(state__in=["queued", "failed", "withheld"], next_attempt_at__lte=timezone.now()).order_by("mail_id").first())
            if m is None:
                break
            n = m.attempts + 1
            if getattr(settings, "IMI_ENV", "") != "production" and not dev_guard_allows(m.recipient_address):
                m.state, m.attempts, m.last_error = "blocked_by_dev_guard", n, "development: only .invalid addresses"
            else:
                txt = report_text(m.record)
                if txt is None:                       # withheld while the report is out of date, as the page is; tried again later
                    m.state, m.next_attempt_at = "withheld", timezone.now() + datetime.timedelta(minutes=5)
                    m.save(update_fields=["state", "next_attempt_at"])
                    done += 1
                    continue
                subject, body = txt
                if m.kind == "updated":
                    subject += " (updated)"
                    body = "UPDATED: this report replaces the one sent earlier for this Morning.\n\n" + body
                try:
                    EmailMessage(subject=subject, body=body, from_email=settings.DEFAULT_FROM_EMAIL, to=[m.recipient_address]).send(fail_silently=False)
                    m.state, m.attempts, m.sent_at, m.last_error = "sent", n, timezone.now(), None
                except Exception as e:                # written down; never lost
                    m.attempts, m.last_error = n, str(e)[:500]
                    m.state = "gave_up" if n >= GIVE_UP_AFTER else "failed"
                    m.next_attempt_at = timezone.now() + _next_wait(n)
            m.save(update_fields=["state", "attempts", "sent_at", "last_error", "next_attempt_at"])
            done += 1
    return done
