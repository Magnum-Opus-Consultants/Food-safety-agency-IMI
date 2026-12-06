"""The day and the ledger (design 03, section 3 part C). APPEND-ONLY: database triggers refuse UPDATE, DELETE and TRUNCATE.

Every table here is written only by INSERT. The current value of an item is the latest applied line for it.
"""
import uuid
from decimal import Decimal

from django.db import models
from django.db.models import Q

from formdefs.models import FormItem, FormVersion
from people.models import Abattoir, Device, Person


class PlainNumericField(models.Field):
    """PostgreSQL `numeric` with NO precision or scale: nothing is ever rounded (numeric(8,4) would turn 7.00004 into 7.0000)."""
    description = "Exact decimal with no fixed scale"

    def db_type(self, connection):
        return "numeric"

    def from_db_value(self, value, expression, connection):
        return value

    def to_python(self, value):
        if value is None or isinstance(value, Decimal):
            return value
        return Decimal(str(value))

    def get_prep_value(self, value):
        return None if value is None else self.to_python(value)


class DailyRecord(models.Model):
    record_id = models.UUIDField(primary_key=True)            # UUIDv5(abattoir, date, shift): every phone makes the same number
    abattoir = models.ForeignKey(Abattoir, on_delete=models.PROTECT)
    record_date = models.DateField()                          # the South African date of opening
    shift = models.CharField(max_length=32, default="Shift 1")
    form_version = models.ForeignKey(FormVersion, on_delete=models.PROTECT)   # pinned at opening
    # Form v2 (addendum 08 3.2, R19): the site's reading numbers COPIED when the day is opened; the day is judged by them all day.
    # NULL for a v1 day (the v1 form's own minimum). Set only at INSERT (the table is append-only).
    settings_snapshot = models.JSONField(null=True)
    settings_hash = models.CharField(max_length=64, null=True)
    opened_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    opened_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["abattoir", "record_date", "shift"], name="record_one_per_day_shift")]


class MessageReceipt(models.Model):
    """The phone's own number for every message: makes a double send harmless. Rejected messages are kept too."""
    message_id = models.UUIDField(primary_key=True)
    device = models.ForeignKey(Device, null=True, on_delete=models.PROTECT)   # NULL only for manager actions (msg_type 'manager.*')
    person = models.ForeignKey(Person, on_delete=models.PROTECT)
    msg_type = models.CharField(max_length=40)
    record = models.ForeignKey(DailyRecord, null=True, on_delete=models.PROTECT)
    content_hash = models.CharField(max_length=64)            # same number + different content = refused
    entered_at_device = models.DateTimeField(null=True)
    received_at = models.DateTimeField(auto_now_add=True)
    clock_skew_ms = models.BigIntegerField(null=True)
    clock_flag = models.CharField(max_length=16, null=True)
    outcome = models.CharField(max_length=10)
    reason_code = models.CharField(max_length=40, null=True)
    result = models.JSONField()                               # the answer that was sent; repeated unchanged on a double send

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(outcome__in=["accepted", "held", "rejected"]), name="receipt_outcome"),
            # Vet slice 2 (addendum 08 4.3, 4.4): a vet signs on a laptop or phone through a signed-in page, not a registered phone, so
            # a 'vet.*' action, like a 'manager.*' action, has no device. The old constraint is replaced by ledger/0026, never edited.
            models.CheckConstraint(condition=Q(device__isnull=False) | Q(msg_type__startswith="manager.") | Q(msg_type__startswith="vet."),
                                   name="receipt_device_unless_manager_or_vet"),
        ]


class LedgerEvent(models.Model):
    """ONE ordered, chained list per record: the spine. Written only by the chain trigger."""
    id = models.BigAutoField(primary_key=True)
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT, db_column="record_id")
    chain_seq = models.IntegerField()
    event_type = models.CharField(max_length=32)
    ref_id = models.UUIDField()
    content_hash = models.BinaryField()
    prev_hash = models.BinaryField()
    row_hash = models.BinaryField()
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["record", "chain_seq"], name="ledger_gap_free_seq")]


class Entry(models.Model):
    entry_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)   # one message makes at most one entry
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    part = models.CharField(max_length=16)
    item_key = models.CharField(max_length=64)
    slot = models.IntegerField(default=1)
    answer = models.TextField(null=True)
    value_text = models.TextField(null=True)
    value_num = PlainNumericField(null=True)
    value_json = models.JSONField(null=True)
    author = models.ForeignKey(Person, on_delete=models.PROTECT)
    entered_at = models.DateTimeField()                        # trusted entry time (device time checked against the server)
    base_chain_seq = models.IntegerField(null=True)            # what the phone had seen: the "first change wins" test (item 13)
    status = models.CharField(max_length=8, default="applied")
    via_correction_id = models.UUIDField(null=True)            # set only by an approved correction (item 14)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(part__in=["morning", "production", "end_of_day"]), name="entry_part"),
            models.CheckConstraint(condition=Q(status__in=["applied", "held"]), name="entry_status"),
        ]


class Reading(models.Model):
    """An entry that is a measured number, judged by the SERVER. The CHECK (migration 0002) ties result to the raw number (R1)."""
    entry = models.OneToOneField(Entry, primary_key=True, on_delete=models.PROTECT)
    form_item = models.ForeignKey(FormItem, on_delete=models.PROTECT)
    value_num = PlainNumericField()
    direction = models.CharField(max_length=4)
    limit_num = PlainNumericField()
    unit = models.CharField(max_length=16)
    result = models.CharField(max_length=4)
    rule_version = models.CharField(max_length=32)
    phone_result = models.CharField(max_length=8, null=True)   # what the phone said; a difference is flagged, the server's result stands


# ---------------- item 7: the decision, the resolution, non-conformances, line holds (R7 to R11, R15) ----------------
class Decision(models.Model):
    decision_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    decision_seq = models.IntegerField()                       # set by the guard trigger, gap-free per record
    verdict = models.CharField(max_length=4)
    reasons = models.TextField(blank=True, default="")
    facts_hash = models.CharField(max_length=64)               # R12: the fingerprint of what the decision covered
    fails_count = models.IntegerField()
    missing_count = models.IntegerField()
    decided_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    decided_at = models.DateTimeField()                        # trusted entry time
    received_at = models.DateTimeField(auto_now_add=True)      # server time

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["record", "decision_seq"], name="decision_seq_per_record"),
            models.CheckConstraint(condition=Q(verdict__in=["may", "not"]), name="decision_verdict"),
            # R7 for MAY only (Codex r2 D, ledger/0016): a stop may be recorded with answers still missing.
            models.CheckConstraint(condition=Q(missing_count=0) | Q(verdict="not"), name="decision_r7_may_nothing_missing"),
        ]


class DecisionResolution(models.Model):
    """R11: one per 'may NOT commence', with written text and a server time."""
    decision = models.OneToOneField(Decision, primary_key=True, on_delete=models.PROTECT, related_name="resolution")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    resolution_text = models.TextField()
    resolved_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    resolved_at_device = models.DateTimeField()
    resolved_at = models.DateTimeField(auto_now_add=True)


class NonConformance(models.Model):
    nc_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    car_number = models.CharField(max_length=32)               # YYMMDD-AREA-NNN, assigned by the SERVER
    area = models.CharField(max_length=40)
    category = models.CharField(max_length=60)
    level = models.CharField(max_length=10)
    description = models.TextField()
    immediate_action = models.TextField(null=True)
    raised_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    raised_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["record", "car_number"], name="nc_car_unique_per_record"),
            models.CheckConstraint(condition=Q(level__in=["Minor", "Major", "Critical"]), name="nc_level"),
        ]


class LineHold(models.Model):
    """Made by a database trigger on a CRITICAL non-conformance only (R15). Open = no release row."""
    hold_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    nc = models.OneToOneField(NonConformance, on_delete=models.PROTECT, related_name="hold")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    opened_at = models.DateTimeField(auto_now_add=True)


class LineRelease(models.Model):
    hold = models.OneToOneField(LineHold, primary_key=True, on_delete=models.PROTECT, related_name="release")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    reason = models.TextField()
    released_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    released_at = models.DateTimeField(auto_now_add=True)


# ---------------- item 13: "first change wins", held conflicts, and the history of changes ----------------
class ConflictCase(models.Model):
    case_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    held_entry = models.OneToOneField(Entry, on_delete=models.PROTECT, related_name="conflict")
    current_entry = models.ForeignKey(Entry, on_delete=models.PROTECT, related_name="+")
    opened_at = models.DateTimeField(auto_now_add=True)


class ConflictSettlement(models.Model):
    """Only a regional manager in scope settles (the database checks it)."""
    case = models.OneToOneField(ConflictCase, primary_key=True, on_delete=models.PROTECT, related_name="settlement")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    outcome = models.CharField(max_length=16)
    settled_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    settled_at = models.DateTimeField(auto_now_add=True)
    note = models.TextField(blank=True, default="")

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(outcome__in=["apply_held", "keep_current"]), name="settlement_outcome")]


class HistoryEntry(models.Model):
    """DS12: every change made after the fact: old value, new value, who, when, why, and by which route."""
    history_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    item_key = models.CharField(max_length=64)
    slot = models.IntegerField()
    old_entry = models.ForeignKey(Entry, on_delete=models.PROTECT, related_name="+")
    new_entry = models.ForeignKey(Entry, on_delete=models.PROTECT, related_name="+")
    reason = models.TextField()
    route = models.CharField(max_length=24)
    changed_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    changed_at = models.DateTimeField(auto_now_add=True)
    inspector_notified_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(route__in=["correction_approved", "conflict_settled"]), name="history_route")]


# ---------------- item 14 (R18): the Morning close, corrections and the inspector's notification line ----------------
class MorningClose(models.Model):
    record = models.OneToOneField(DailyRecord, primary_key=True, on_delete=models.PROTECT, related_name="morning_close")
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    closed_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    signature_png = models.BinaryField()                      # the finger signature
    content_hash = models.CharField(max_length=64)            # the fingerprint of what was shown when signing
    closed_at = models.DateTimeField(auto_now_add=True)


class MorningResign(models.Model):
    """Louis, 13 Nov 2026 (answer 3): the ONE second signature on a closed Morning, after an approved correction put its decision
    out of date and the inspector recorded the decision one more time. At most one per record (the primary key)."""
    record = models.OneToOneField(DailyRecord, primary_key=True, on_delete=models.PROTECT, related_name="morning_resign")
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    decision = models.OneToOneField("Decision", on_delete=models.PROTECT, related_name="resigned")
    signed_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    signature_png = models.BinaryField()
    content_hash = models.CharField(max_length=64)            # the fingerprint of what was shown when signing again
    signed_at = models.DateTimeField(auto_now_add=True)


class CorrectionRequest(models.Model):
    request_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    item_key = models.CharField(max_length=64)
    slot = models.IntegerField(default=1)
    proposed = models.JSONField()
    reason = models.TextField()
    requested_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    requested_at = models.DateTimeField(auto_now_add=True)


class CorrectionOutcome(models.Model):
    """Approved or rejected by the assistant regional manager or the regional manager, NEVER by the requester (database)."""
    request = models.OneToOneField(CorrectionRequest, primary_key=True, on_delete=models.PROTECT, related_name="outcome")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    outcome = models.CharField(max_length=10)
    note = models.TextField(blank=True, default="")
    decided_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    decided_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(outcome__in=["approved", "rejected"]), name="correction_outcome_value")]


class Notification(models.Model):
    """A line the inspector sees on the phone (and the manager page): what happened to their record. No e-mail."""
    notification_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="notifications")
    record = models.ForeignKey(DailyRecord, null=True, on_delete=models.PROTECT)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)


# ---------------- form v2 (design addendum 08 3.5, C015 V1): notifiable disease, who was told (R25) and the case numbers (R26) ----------------
class DiseaseNotification(models.Model):
    """One 'who was told' step: the regional manager phoned (time typed by the inspector), or the State vet / office notified (Yes/No,
    time, how). Append-only and chained. Not part of the Morning's facts; allowed after the close and under 'may NOT commence'; it never
    makes an alert, and the system never mails the State vet (mail outside FSA needs Louis's word)."""
    notification_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    step = models.CharField(max_length=16)                     # rm_phoned | state_vet
    notified = models.BooleanField(default=True)
    notified_at = models.DateTimeField(null=True)              # as TYPED by the inspector (beside the server's own time below)
    how = models.CharField(max_length=16, blank=True, default="")
    before_day_opened = models.BooleanField(default=False)     # flagged for the regional manager, never refused
    recorded_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    recorded_at = models.DateTimeField(auto_now_add=True)      # server time (set again by the database)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(step__in=["rm_phoned", "state_vet"]), name="disease_notification_step"),
            models.CheckConstraint(condition=Q(how__in=["", "phone", "email", "in_person"]), name="disease_notification_how"),
            models.CheckConstraint(condition=Q(notified=False) | Q(notified_at__isnull=False), name="disease_notification_time_when_yes"),
            models.CheckConstraint(condition=Q(notified=True) | Q(step="state_vet"), name="disease_notification_rm_is_yes"),
        ]


class DiseaseReport(models.Model):
    """The case numbers of C015 (optional, can come later the same day or after the close). Whole numbers of 0 or more;
    cases never more than the batch (database CHECK); the other sums are notes."""
    report_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    species = models.CharField(max_length=40, blank=True, default="")
    lot = models.CharField(max_length=40, blank=True, default="")
    batch_size = models.PositiveIntegerField(null=True)
    cases = models.PositiveIntegerField(null=True)
    deaths = models.PositiveIntegerField(null=True)
    destroyed = models.PositiveIntegerField(null=True)
    slaughtered = models.PositiveIntegerField(null=True)
    clinical_signs = models.TextField(blank=True, default="")
    action_taken = models.TextField(blank=True, default="")
    recorded_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(cases__isnull=True) | Q(batch_size__isnull=True) | Q(cases__lte=models.F("batch_size")),
                                              name="disease_report_cases_not_over_batch")]


# ---------------- form v2 (design addendum 08 3.3, Steriliser Checklist B002 V3): corrective action and sign-off (R21, R22) ----------------
class CorrectiveAction(models.Model):
    """'Corrective action taken' and 'person responsible' on a reading the SERVER judged OUT. Several lines may exist for one reading
    (the latest is shown). Never changes the reading or the decision; not in the fingerprint; allowed after the close and under NOT."""
    ca_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    entry = models.ForeignKey(Entry, on_delete=models.PROTECT, related_name="corrective_actions")   # the OUT reading as it was found
    item_key = models.CharField(max_length=64)
    slot = models.IntegerField()
    action = models.TextField()
    person_responsible = models.CharField(max_length=120)       # a role or short name only: no ID or cell number (addendum 3.3)
    recorded_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    recorded_at = models.DateTimeField(auto_now_add=True)


class CaSignoff(models.Model):
    """'Meat inspector sign after CA is completed' (B002 V3): once per corrective action, by an inspector of that abattoir, server time.
    An optional re-check reading is judged by R1 against the ORIGINAL reading's limit and stored beside it, never replacing it."""
    ca = models.OneToOneField(CorrectiveAction, primary_key=True, on_delete=models.PROTECT, related_name="signoff")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    signed_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    signed_at = models.DateTimeField(auto_now_add=True)
    recheck_value = PlainNumericField(null=True)
    recheck_limit = PlainNumericField(null=True)
    recheck_direction = models.CharField(max_length=4, blank=True, default="")
    recheck_result = models.CharField(max_length=4, blank=True, default="")


# ---------------- Louis, 14 Nov 2026: a deviation from the facility's own internal controls (the site's reading number) ----------------
class ReadingDeviation(models.Model):
    """A Morning RECORDED (a decision) or CLOSED with fewer complete readings than the day's pinned site number (rule short_readings).
    Written by the server in the SAME transaction as its cause; the database checks it against the day's snapshot, chains it and makes
    the 'reading_deviation' alert for the regional manager from it (alerts/0007). Append-only. The app never changes the inspection
    frequency or the site's number because of it: that is FSA's decision."""
    deviation_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT, related_name="reading_deviations")
    cause_table = models.CharField(max_length=40)            # ledger_decision or ledger_morningclose
    cause_id = models.UUIDField()
    items = models.JSONField()                                # [{item_key, required, complete}], as rule short_readings gives it
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["cause_table", "cause_id"], name="deviation_one_per_cause"),
                       models.CheckConstraint(condition=Q(cause_table__in=["ledger_decision", "ledger_morningclose"]), name="deviation_cause_table")]


# ---------------- vet slice 2 (design addendum 08 sections 4.3 to 4.6; R28, R29, R30; Louis 14 Nov 2026) ----------------
VET_OUTCOMES = ["passed", "conditionally_passed_freezing", "partially_condemned", "condemned"]


class VetDecision(models.Model):
    """The vet's decision on a detained carcass (the detention is the inspector's 'prod.detained' line of the same day).

    mode 'inspector_for_vet' (R28): written by an inspector of the abattoir, names a vet from the abattoir's vet list (a user or a listed
    vet with no login), says whether the vet signed the PAPER certificate. Shown everywhere as 'entered by the inspector for Dr X'.
    mode 'vet_own' (R29): written only by a signed-in veterinarian of that abattoir, with a finger signature; never by the person who made
    the marked line it replaces. It counts over the marked line, which stays in the history. Append-only; R30: never refused by the
    Production lock, a closed Morning or a closed day."""
    decision_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    detention = models.ForeignKey(Entry, on_delete=models.PROTECT, related_name="vet_decisions")
    mode = models.CharField(max_length=20)
    vet = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="vet_decisions_named")
    recorded_by = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="vet_decisions_recorded")
    outcome = models.CharField(max_length=32)
    portion = models.CharField(max_length=200, blank=True, default="")
    reason = models.CharField(max_length=500, blank=True, default="")
    disposal = models.CharField(max_length=200, blank=True, default="")
    specimens = models.CharField(max_length=200, blank=True, default="")       # blank = none taken
    paper_signed = models.BooleanField(null=True)                               # marked line only
    replaces = models.ForeignKey("self", null=True, on_delete=models.PROTECT, related_name="replaced_by")
    why = models.CharField(max_length=1000, blank=True, default="")             # the history line: why the vet's own decision differs
    signature_png = models.BinaryField(null=True)                               # vet_own only
    content_hash = models.CharField(max_length=64, blank=True, default="")      # fingerprint of what was signed
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(mode__in=["inspector_for_vet", "vet_own"]), name="vet_decision_mode"),
            models.CheckConstraint(condition=Q(outcome__in=VET_OUTCOMES), name="vet_decision_outcome"),
            models.CheckConstraint(condition=~Q(mode="inspector_for_vet") | (Q(paper_signed__isnull=False) & Q(signature_png__isnull=True)),
                                   name="vet_decision_marked_shape"),
            models.CheckConstraint(condition=~Q(mode="vet_own") | (Q(signature_png__isnull=False) & Q(paper_signed__isnull=True)),
                                   name="vet_decision_own_shape"),
        ]


class VetConfirmation(models.Model):
    """The named vet (a user) confirms the inspector's marked line (R29): once per marked line, with a finger signature, never by the
    person who made the marked line."""
    decision = models.OneToOneField(VetDecision, primary_key=True, on_delete=models.PROTECT, related_name="confirmation")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    confirmed_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    signature_png = models.BinaryField()
    content_hash = models.CharField(max_length=64)
    confirmed_at = models.DateTimeField(auto_now_add=True)


# ---------------- Batch A part 1 (design addendum 11 v2.5): the full non-conformance record and the CAR ----------------
RECIPIENT_TYPES = ["abattoir", "supplier", "service_provider", "fsa_staff"]          # Louis, Q4 (16 Nov 2026)


class NcDetail(models.Model):
    """A1: the raise details, ONE row per non-conformance, written in the SAME transaction as the built raise row. The built
    `ledger_nonconformance` table is never altered (R-N8: a chained table never gets a new column). Old non-conformances have no row
    here and still show everywhere ("due date not set"). Append-only and chained (ledger/0029). A date is never refused: it is
    flagged in `date_flags` (R-N3); other things to check (a raiser naming himself as recipient, a bad replacement reference) go in
    `flags`, never a refusal."""
    nc = models.OneToOneField(NonConformance, primary_key=True, on_delete=models.PROTECT, related_name="detail")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    car_ref = models.CharField(max_length=32)                  # the same string as the built car_number (system-wide unique from A2)
    observed_on = models.DateField(null=True)                  # NULL = not sent (an old phone); shown as the record date
    clause = models.CharField(max_length=120, blank=True, default="")
    due_on = models.DateField(null=True)                       # NULL = "due date not set"; may be ADDED at issue (A3)
    recipient_type = models.CharField(max_length=20, default="abattoir")
    recipient = models.CharField(max_length=200, blank=True, default="")   # a role or short name (never in an alert subject)
    recipient_person = models.ForeignKey(Person, null=True, on_delete=models.PROTECT, related_name="cars_received")
    replaces_car_ref = models.CharField(max_length=32, null=True)
    date_flags = models.JSONField(default=list)
    flags = models.JSONField(default=list)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(recipient_type__in=RECIPIENT_TYPES), name="nc_detail_recipient_type"),
            models.CheckConstraint(condition=Q(recipient_person__isnull=True) | Q(recipient_type="fsa_staff"), name="nc_detail_person_is_fsa_staff"),
        ]


class CarPrefix(models.Model):
    """A2: each abattoir's CAR prefix (at most 6 characters, made by the SERVER from a sequence, unique, never changed, never re-used).
    Made at the abattoir's first raise when it has none: a raise is never refused for a missing prefix (N6b). A set-up table, not
    chained. `abattoir` carries no database foreign key (db_constraint=False) so the number function can be tested on its own."""
    abattoir = models.OneToOneField(Abattoir, primary_key=True, on_delete=models.PROTECT, db_constraint=False, related_name="car_prefix")
    prefix = models.CharField(max_length=6, unique=True)
    made_at = models.DateTimeField(auto_now_add=True)


class CarCounter(models.Model):
    """A2: the running CAR number per abattoir per RECORD date, across all shifts and areas, taken under the advisory lock on
    abattoir + date (ledger/0031 `imi_car_number`). A set-up table, not chained; only the database function writes it."""
    abattoir = models.ForeignKey(Abattoir, on_delete=models.PROTECT, db_constraint=False, related_name="+")
    record_date = models.DateField()
    last_no = models.IntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["abattoir", "record_date"], name="car_counter_one_per_abattoir_date")]



class NcIssue(models.Model):
    """A3: the CAR is issued (handed over on paper, or kept inside FSA for an FSA-staff recipient). ONE per non-conformance. Recipient
    type and name are required here; a missing due date may be ADDED here, never changed. Finger signature on exactly what was shown
    (`shown_hash` = the CAR's lines the phone showed; `content_hash` = those lines plus what was typed at issue). Chained to the day
    the non-conformance was raised; `done_on_record` = the day record on which it was done (may be empty). Needs a connection."""
    issue_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    nc = models.OneToOneField(NonConformance, on_delete=models.PROTECT, related_name="issue")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    done_on_record = models.ForeignKey(DailyRecord, null=True, on_delete=models.PROTECT, related_name="+")
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    issued_by = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="cars_issued")
    recipient_type = models.CharField(max_length=20)
    recipient = models.CharField(max_length=200)
    recipient_person = models.ForeignKey(Person, null=True, on_delete=models.PROTECT, related_name="cars_issued_to")
    due_on = models.DateField()
    due_added_at_issue = models.BooleanField(default=False)
    paper_car_no = models.CharField(max_length=40, blank=True, default="")
    signature_png = models.BinaryField()
    shown_hash = models.CharField(max_length=64)
    content_hash = models.CharField(max_length=64)
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(recipient_type__in=RECIPIENT_TYPES), name="nc_issue_recipient_type"),
            models.CheckConstraint(condition=Q(recipient_person__isnull=True) | Q(recipient_type="fsa_staff"), name="nc_issue_person_is_fsa_staff"),
        ]


REPLY_MODES = ["entered_by_inspector_for_recipient"]          # D1 generalised by Q4; the recipient's own login comes after the pilot


class NcReceipt(models.Model):
    """A4: the recipient took note of the CAR (optional): role or short name, date, signed on paper. Never refused for its date or for
    arriving before the issue (R-N4). Chained to the day the non-conformance was raised; `done_on_record` may be empty."""
    receipt_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    nc = models.ForeignKey(NonConformance, on_delete=models.PROTECT, related_name="car_receipts")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    done_on_record = models.ForeignKey(DailyRecord, null=True, on_delete=models.PROTECT, related_name="+")
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    entered_by = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    received_by = models.CharField(max_length=200, blank=True, default="")
    received_on = models.DateField(null=True)
    signed_on_paper = models.BooleanField()
    round_no = models.IntegerField(default=1)
    counts = models.BooleanField()
    flags = models.JSONField(default=list)
    recorded_at = models.DateTimeField(auto_now_add=True)


class NcReply(models.Model):
    """A4: the recipient's reply (root cause, corrective action, corrected on, corrected by, signed on the paper CAR), typed by an inspector
    of the abattoir, mode 'entered_by_inspector_for_recipient' (D1, Q4). Several replies may exist; only the current round's latest that
    `counts` is used (2.4). A reply typed by the recipient himself is stored, flagged 'typed_by_recipient' and does NOT count (R5-D1). A reply
    that arrives before the issue is stored and attached when the issue arrives (R-N4). `counts` and `flags` are fixed at arrival."""
    reply_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    nc = models.ForeignKey(NonConformance, on_delete=models.PROTECT, related_name="car_replies")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    done_on_record = models.ForeignKey(DailyRecord, null=True, on_delete=models.PROTECT, related_name="+")
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    entered_by = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    mode = models.CharField(max_length=40, default="entered_by_inspector_for_recipient")
    root_cause = models.TextField()
    corrective_action = models.TextField()
    corrected_on = models.DateField(null=True)
    corrected_by = models.CharField(max_length=200, blank=True, default="")     # text, never drawn like a signature (P2-10)
    signed_on_paper = models.BooleanField()
    round_no = models.IntegerField(default=1)
    counts = models.BooleanField()
    flags = models.JSONField(default=list)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(mode__in=REPLY_MODES), name="nc_reply_mode")]


class NcDueChange(models.Model):
    """A6: a new due date for a CAR with a reason (2.3 step 7, P1-8). The inspector only while the CAR's day record is open (Morning not
    closed) AND the CAR is not issued (`round_no` 0 = before the issue); after that the ARM or the RM in scope (`manager.nc_due_change`).
    It changes the CURRENT round's due date. Chained to the day the CAR was raised; `done_on_record` may be empty."""
    change_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    nc = models.ForeignKey(NonConformance, on_delete=models.PROTECT, related_name="car_due_changes")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    done_on_record = models.ForeignKey(DailyRecord, null=True, on_delete=models.PROTECT, related_name="+")
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    changed_by = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    by_role = models.CharField(max_length=10)                 # 'inspector' (phone) or 'manager' (website)
    round_no = models.IntegerField()                          # 0 = before the issue
    due_on = models.DateField()
    reason = models.TextField()
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(by_role__in=["inspector", "manager"]), name="nc_due_change_by_role")]


WITHDRAW_KINDS = ["raised_in_error", "to_be_replaced"]


class NcWithdrawal(models.Model):
    """A6: the CAR is withdrawn (2.3 step 10; Louis Q2, Q3 and his second sheet, answer 3) by the regional manager or the IMI manager in
    scope, never the person who raised it, never the FSA-staff recipient; at ANY status, also after close. The withdrawn CAR, its text and
    its whole history stay as evidence (nothing is deleted: a CAR can end up in a legal setting); every print and register line shows
    "WITHDRAWN" and, once raised, "replaced by CAR ...". Who, when and why are chained. One per CAR."""
    nc = models.OneToOneField(NonConformance, primary_key=True, on_delete=models.PROTECT, related_name="car_withdrawal")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    withdrawn_by = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=20)
    reason = models.TextField()
    status_at_withdrawal = models.CharField(max_length=20)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(kind__in=WITHDRAW_KINDS), name="nc_withdrawal_kind")]


class NcCheck(models.Model):
    """A7: the inspector's check of the fix on site (D3: Major and Critical), effective yes/no, a note, an optional re-check reading judged
    against its limit (stored beside it, as the corrective-action re-check). 'Not effective' MUST carry a new due date and starts a new
    round (P1-4). `round_no` as the phone showed it; `counts` fixed at arrival (only the current round; a check typed by the FSA-staff
    recipient himself is stored, flagged and does not count, R5-D1). Chained to the CAR's day; `done_on_record` may be empty."""
    check_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    nc = models.ForeignKey(NonConformance, on_delete=models.PROTECT, related_name="car_checks")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    done_on_record = models.ForeignKey(DailyRecord, null=True, on_delete=models.PROTECT, related_name="+")
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    entered_by = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    effective = models.BooleanField()
    note = models.TextField(blank=True, default="")
    new_due_on = models.DateField(null=True)
    recheck_value = PlainNumericField(null=True)
    recheck_limit = PlainNumericField(null=True)
    recheck_direction = models.CharField(max_length=4, blank=True, default="")
    recheck_result = models.CharField(max_length=4, blank=True, default="")
    round_no = models.IntegerField(default=1)
    counts = models.BooleanField()
    flags = models.JSONField(default=list)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(effective=True) | Q(new_due_on__isnull=False), name="nc_check_not_effective_has_due")]


REVIEW_OUTCOMES = ["accepted", "returned", "closed_no_reply"]


class NcReview(models.Model):
    """A8: the office review (2.3 steps 6, 11; D2 + Q1; Q4; Louis's second sheet answers 1 and 2). 'accepted' closes the CAR (the current
    round has a counting reply, and for Major and Critical an effective counting check in this round, or, for an FSA-staff recipient only,
    'accepted without on-site check' with a written reason); 'returned' needs a reason and a new due date and starts a new round;
    'closed_no_reply' needs a reason. Never by the raiser, never by the FSA-staff recipient; an FSA-staff CAR only by the regional manager in
    scope or the IMI manager. Finger signature. Chained to the CAR's day."""
    review_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    nc = models.ForeignKey(NonConformance, on_delete=models.PROTECT, related_name="car_reviews")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    reviewed_by = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    outcome = models.CharField(max_length=20)
    review_text = models.TextField(blank=True, default="")
    new_due_on = models.DateField(null=True)
    round_no = models.IntegerField()
    accepted_without_check = models.BooleanField(default=False)
    signature_png = models.BinaryField()
    content_hash = models.CharField(max_length=64)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(outcome__in=REVIEW_OUTCOMES), name="nc_review_outcome"),
            models.CheckConstraint(condition=~Q(outcome="returned") | Q(new_due_on__isnull=False), name="nc_review_returned_has_due"),
        ]


# ---------------- Batch A part 2, A9: the regional manager's 24-hour correction (addendum 11 v2.6, 2.3 step 8, 2.5, N2; D4, D5, Q2) ----------------
NC_LEVELS = ["Minor", "Major", "Critical"]


class NcWordingCorrection(models.Model):
    """A9: the regional manager in scope corrects the wording (area, category, description, immediate action, regulation quoted) AND the
    level of a non-conformance within 24 hours of the raise REACHING THE SERVER (server time; D4; Louis Q2: after the 24 hours there is no
    correction, the CAR is withdrawn and a new one raised). Each row holds the WHOLE new wording; `previous` is the wording it replaced,
    written by the database (the hidden history: never on a print or the report, shown to managers on the ledger view). The built
    non-conformance row is never changed (R-N8). `after_issue` (set by the database): the CAR was already issued, so it is re-printed
    "Revision n" (D5). Never the raiser, never the FSA-staff recipient; ARM and inspector refused (database). Chained to the CAR's day."""
    correction_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    nc = models.ForeignKey(NonConformance, on_delete=models.PROTECT, related_name="car_corrections")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    corrected_by = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    correction_no = models.IntegerField(default=0)              # 1, 2, ... per CAR (set by the database)
    area = models.CharField(max_length=40)
    category = models.CharField(max_length=60)
    level = models.CharField(max_length=10)
    description = models.TextField()
    immediate_action = models.TextField(null=True)
    clause = models.CharField(max_length=120, blank=True, default="")
    previous = models.JSONField(default=dict)                   # the wording replaced (set by the database)
    reason = models.TextField()
    after_issue = models.BooleanField(default=False)            # set by the database
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(level__in=NC_LEVELS), name="nc_correction_level"),
            models.UniqueConstraint(fields=["nc", "correction_no"], name="nc_correction_no_once"),
        ]


class NcCriticalState(models.Model):
    """A9 (N2): "Critical open" opened or closed by a level correction. The built hold and release tables are NOT altered (R-N8). The
    worked-out state of a non-conformance is the LATEST, in chain order, of: the built hold (open, at a Critical raise), the built release
    (closed, by the inspector) and these rows. Written by the database in the correction's own step; the Critical alert stays once per
    non-conformance whatever the number of rows (D4). Chained to the CAR's day."""
    state_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    nc = models.ForeignKey(NonConformance, on_delete=models.PROTECT, related_name="critical_states")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    correction = models.OneToOneField(NcWordingCorrection, on_delete=models.PROTECT, related_name="critical_state")
    state = models.CharField(max_length=6)
    reason = models.TextField()
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(state__in=["open", "closed"]), name="nc_critical_state_value")]


class NcVetCheck(models.Model):
    """A14 (addendum 11 2.3 step 5, 2.6; D3, P2-1): the VET's check of the fix on site, typed on the vet's page (`vet.nc_check`) by a
    signed-in vet of the abattoir. Effective yes/no and a note; 'not effective' MUST carry a new due date and starts a new round, exactly
    as the inspector's check does. `round_no` as the page showed it; `counts` fixed at arrival (only the current round). Louis's ruling:
    in the same round the vet's check counts over the inspector's (an inspector's check arriving after a counting vet check of that round
    is stored, flagged and does not count). Its own table (R-N8: a chained table never gets a new column). Chained to the CAR's day."""
    check_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    nc = models.ForeignKey(NonConformance, on_delete=models.PROTECT, related_name="car_vet_checks")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT)
    vet = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    effective = models.BooleanField()
    note = models.TextField(blank=True, default="")
    new_due_on = models.DateField(null=True)
    round_no = models.IntegerField()
    counts = models.BooleanField()
    flags = models.JSONField(default=list)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(effective=True) | Q(new_due_on__isnull=False), name="nc_vet_check_not_effective_has_due")]


class NcCriticalEnd(models.Model):
    """Fable part 2 P3-2 (Louis, 18 Nov 2026): a Critical made by the regional manager's level correction (N2) has no built hold, so the
    inspector cannot release it. It ENDS when the CAR is closed (accepted, or closed without reply) or withdrawn: the database writes this
    ONE row in the same step as that close or withdrawal, only while the Critical is open by a correction, at most once per
    non-conformance. Its own table (R-N8: `nc_critical_state` keeps its columns; its cause is a correction row). It gates nothing and
    makes no alert. A Critical raised at the raise and never corrected keeps part 1's built hold and release. Chained to the CAR's day."""
    end_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    nc = models.OneToOneField(NonConformance, on_delete=models.PROTECT, related_name="critical_end")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT)
    cause = models.CharField(max_length=16)
    reason = models.TextField()
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(cause__in=["accepted", "closed_no_reply", "withdrawn"]), name="nc_critical_end_cause")]
