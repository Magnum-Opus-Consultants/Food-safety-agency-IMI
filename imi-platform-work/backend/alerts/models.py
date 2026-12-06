"""Alerts (design 03, section 3 part D). An alert row is written by a database trigger IN THE SAME TRANSACTION as its
cause, with one queued delivery row per recipient. Alerts are append-only; a delivery row may change only its delivery
columns (the mail helper's job); every send attempt is written down."""
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower, Trim

from ledger.models import DailyRecord, NonConformance
from people.models import Abattoir, Person

ALERT_TYPES = ["may_not_commence", "critical_nc", "notifiable_disease", "stop_resolved",   # stop_resolved: Louis, 14 Nov 2026
               "reading_deviation",                                                       # Louis, 14 Nov 2026: fewer readings than the site's number
               "vet_overrules_released",                                                  # vet slice 2, addendum 08 question 5 (Louis, 14 Nov 2026)
               "car_overdue_day3", "car_not_issued_day3"]                                 # batch A part 2, A12 (addendum 11, 2.4; D6, N4)


class Alert(models.Model):
    alert_id = models.UUIDField(primary_key=True)
    alert_type = models.CharField(max_length=24)
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    abattoir = models.ForeignKey(Abattoir, on_delete=models.PROTECT)
    cause_table = models.CharField(max_length=40)
    cause_id = models.UUIDField()
    joined_to = models.ForeignKey("self", null=True, on_delete=models.PROTECT, related_name="joined")
    disease = models.CharField(max_length=100, null=True)
    summary = models.TextField()
    created_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["cause_table", "cause_id"], name="alert_one_per_cause"),
            models.CheckConstraint(condition=Q(alert_type__in=ALERT_TYPES), name="alert_type"),
        ]


class RecipientRule(models.Model):
    """Who gets an alert. In development: ONE row, the reserved test address alerts@imi-dev.invalid.
    A11 (addendum 11, 2.6; P2-6; Louis's B5): `province` names the province whose abattoirs' alerts this rule receives (the regional
    manager of that province); EMPTY = all provinces, as every rule was before. Matched by the database (alerts/0020), ignoring capitals
    and spaces at either end. The Morning report mail never reads these rules (it has its own list, `ReportRecipient`)."""
    alert_type = models.CharField(max_length=24)          # an alert type, or "*" for all
    role_code = models.CharField(max_length=32, null=True, blank=True)
    person = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT)
    label = models.CharField(max_length=100)
    address = models.CharField(max_length=254)
    province = models.CharField(max_length=100, blank=True, default="")


class AlertDelivery(models.Model):
    delivery_id = models.BigAutoField(primary_key=True)
    alert = models.ForeignKey(Alert, on_delete=models.PROTECT, related_name="deliveries")
    recipient_label = models.CharField(max_length=100)
    recipient_address = models.CharField(max_length=254)
    state = models.CharField(max_length=24, default="queued")
    attempts = models.IntegerField(default=0)
    next_attempt_at = models.DateTimeField()
    last_error = models.TextField(null=True)
    sent_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(state__in=["queued", "sent", "failed", "blocked_by_dev_guard", "gave_up"]),
                                              name="delivery_state")]


class AlertDeliveryAttempt(models.Model):
    delivery = models.ForeignKey(AlertDelivery, on_delete=models.PROTECT, related_name="tries")
    attempt_no = models.IntegerField()
    at = models.DateTimeField(auto_now_add=True)
    outcome = models.CharField(max_length=24)
    error = models.TextField(null=True)


class AlertAck(models.Model):
    """'I have seen this' (item 10): who and when."""
    alert = models.ForeignKey(Alert, on_delete=models.PROTECT, related_name="acks")
    person = models.ForeignKey(Person, on_delete=models.PROTECT)
    acked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["alert", "person"], name="ack_once_per_person")]


class MailerHeartbeat(models.Model):
    id = models.SmallIntegerField(primary_key=True, default=1)
    beat_at = models.DateTimeField()


# ---------------- Batch A part 1, A13 (design addendum 11 v2.5, 4.1 A13; B2; Louis, 12 Nov 2026): the Morning report e-mail ----------------
class ReportRecipient(models.Model):
    """The Morning report's OWN recipient list, never the alert rules (`RecipientRule`, including its "*" to-everyone rule). In the pilot:
    Louis (CEO), Petrus (IMI manager) and McAuley (operational manager), set on the live server with Louis's word. In development: ONLY
    the reserved test address (a name that cannot exist on the internet); the mail helper blocks anything else outside production."""
    label = models.CharField(max_length=100)
    address = models.CharField(max_length=254)
    active = models.BooleanField(default=True)

    class Meta:
        # Fable review 17 Nov 2026, P2-3 (alerts/0060): an address is ACTIVE on the list only once (case and spaces ignored), so a slip
        # in the list can never make two mails for one cause, which used to refuse the Morning close itself.
        constraints = [models.UniqueConstraint(Lower(Trim("address")), condition=Q(active=True), name="report_recipient_address_once")]


class MorningReportMail(models.Model):
    """One queued Morning report mail per recipient: 'closed' when the Morning is closed, 'updated' after a second signature
    (morning.resign) or an approved correction, in no other case (made by database triggers in the same transaction as the cause,
    alerts/0010). Withheld while the report is out of date, as the page is. The mail shows recipient TYPES only, never a name."""
    mail_id = models.BigAutoField(primary_key=True)
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    kind = models.CharField(max_length=10)                   # closed | updated
    cause_table = models.CharField(max_length=40)
    cause_id = models.UUIDField()
    recipient_label = models.CharField(max_length=100)
    recipient_address = models.CharField(max_length=254)
    state = models.CharField(max_length=24, default="queued")
    attempts = models.IntegerField(default=0)
    next_attempt_at = models.DateTimeField()
    last_error = models.TextField(null=True)
    sent_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(kind__in=["closed", "updated"]), name="report_mail_kind"),
            models.CheckConstraint(condition=Q(state__in=["queued", "withheld", "sent", "failed", "blocked_by_dev_guard", "gave_up"]),
                                   name="report_mail_state"),
            models.UniqueConstraint(fields=["cause_table", "cause_id", "recipient_address"], name="report_mail_one_per_cause_and_address"),
        ]


# ---------------- Batch A part 2, A12 (design addendum 11 v2.6, 2.3, 2.4, 2.6; D6, N4, P2-5): the day-3 alerts ----------------
DAY3 = 3      # ASSUMPTION, TO CONFIRM (2.4, N4): CALENDAR days, not working days; the database CHECKs below hold the same number


class NcOverdueAlert(models.Model):
    """One day-3 OVERDUE alert for one round of one CAR (2.4, D6, P2-5): written by the timed job (`alerts/day3.py`) on or after the 3rd
    overdue South African calendar day of the CURRENT round, if this round has none yet. The database (alerts/0022) makes the alert and
    its deliveries (by province, A11) in the same transaction, refuses a second row for the same round (unique), and refuses a row for a
    CAR that is not issued, withdrawn, closed, or not in that round. Chained to the CAR's day (never part of the Morning's fingerprint),
    append-only."""
    row_id = models.UUIDField(primary_key=True)
    nc = models.ForeignKey(NonConformance, on_delete=models.PROTECT, related_name="+")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT, related_name="+")
    round_no = models.IntegerField()
    due_on = models.DateField()
    days_overdue = models.IntegerField()
    alerted_on = models.DateField()                       # the South African date of the job's run
    recorded_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["nc", "round_no"], name="nc_overdue_alert_once_per_round"),
            models.CheckConstraint(condition=Q(days_overdue__gte=DAY3), name="nc_overdue_alert_day3"),
            models.CheckConstraint(condition=Q(round_no__gte=1), name="nc_overdue_alert_round"),
        ]


class NcNotIssuedAlert(models.Model):
    """The ONE day-3 NOT-ISSUED alert of a CAR (N4): raised, still not issued on or after the 3rd calendar day after the raise. Once per
    CAR (unique). Refused by the database for an issued, withdrawn or closed CAR. Chained to the CAR's day, append-only."""
    row_id = models.UUIDField(primary_key=True)
    nc = models.ForeignKey(NonConformance, on_delete=models.PROTECT, related_name="+")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT, related_name="+")
    days_not_issued = models.IntegerField()
    alerted_on = models.DateField()
    recorded_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["nc"], name="nc_not_issued_alert_once_per_car"),
            models.CheckConstraint(condition=Q(days_not_issued__gte=DAY3), name="nc_not_issued_alert_day3"),
        ]
