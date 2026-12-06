"""The abattoir register as Louis's office design shows it (Abattoirs, Schedule 8 and 9): registration details, throughput, staffing guideline.

`people.Abattoir` and `people.SlaughterLine` stay as they are (never edited here). What the design's register adds to an abattoir lives in
ONE profile row per abattoir (`AbattoirProfile`, a OneToOne on people.Abattoir). The design's made-up ABATTOIRS array (IMI website mock-up -
DEMO COPY for Department, 6 Nov 2026, lines 176-282) names the fields: registration, species (R red meat, P poultry, G game, O ostrich),
FSA client or not, REGISTERED capacity and actual average a day, the legal grade on the certificate (rural / low / high throughput), the
lines, the slaughter days, the FSA people placed there, a Department-required extra and, for game, the PEO's determination.

`IndustryReply` (the design: "Industry ... Can answer its own corrective actions"): the abattoir's own answer to a CAR directed at it, typed
on the office website by a person with role 'industry' for that abattoir. The ledger's own reply (`ledger.NcReply`) can only be typed by a
signed-in inspector of the abattoir (database guard IMI31, mode 'entered_by_inspector_for_recipient', Louis D1 / Q4), so the abattoir's
answer is NOT a ledger reply and does not count for the CAR's status; it is stored the ledger's way (a manager-style message receipt,
append-only, server time, one ledger line in the CAR's own day chain, the same round and late-arrival rules) and the inspector who
issued or raised the CAR is told in the app, so he records it as the recipient's reply. Rules held by the database: register/0002.
"""
import uuid

from django.db import models
from django.db.models import Q

from ledger.models import DailyRecord, MessageReceipt, NonConformance
from people.models import Abattoir, Person

KINDS = [("R", "Red meat"), ("P", "Poultry"), ("G", "Game"), ("O", "Ostrich")]
LEGAL_GRADES = [("rural", "Rural"), ("low", "Low throughput"), ("high", "High throughput")]
STAFF_ROLES = [("MI", "Meat inspector"), ("ME", "Meat examiner"), ("PME", "Poultry meat examiner II")]


class AbattoirProfile(models.Model):
    """The register details of one abattoir (the design's ABATTOIRS fields). Who changed it last and when is kept on the row."""
    abattoir = models.OneToOneField(Abattoir, primary_key=True, on_delete=models.PROTECT, related_name="register_profile")
    registration_no = models.CharField(max_length=40, blank=True, default="")
    kind = models.CharField(max_length=1, choices=KINDS, default="R")               # the design's `sp`
    fsa_client = models.BooleanField(default=True)                                   # False: another assignee inspects (register only)
    registered_capacity = models.PositiveIntegerField(null=True, blank=True)         # a day, on the certificate: units, birds or head
    average_throughput = models.PositiveIntegerField(null=True, blank=True)          # actual average kill a day (same unit)
    legal_grade = models.CharField(max_length=8, choices=LEGAL_GRADES, blank=True, default="")
    legal_note = models.TextField(blank=True, default="")
    operating_days = models.JSONField(default=list)                                  # 0 Sunday .. 6 Saturday
    # the FSA people placed there as the design's made-up ABATTOIRS list them (`staff`): kept as the register's record of that list only.
    # They are NEVER used for the staffing status: staffing has ONE place, designations.staffing (office/designations/staffing), which
    # counts the people designated and placed on site.
    staff_mi = models.PositiveSmallIntegerField(default=0)
    staff_me = models.PositiveSmallIntegerField(default=0)
    staff_pme = models.PositiveSmallIntegerField(default=0)
    staff_cl = models.PositiveSmallIntegerField(default=0)
    # a Department-required addition (the design's `extra`): it adds to the guideline, it never replaces it
    extra_role = models.CharField(max_length=4, choices=STAFF_ROLES, blank=True, default="")
    extra_n = models.PositiveSmallIntegerField(default=0)
    extra_ref = models.CharField(max_length=200, blank=True, default="")
    extra_date = models.CharField(max_length=40, blank=True, default="")
    extra_by = models.CharField(max_length=200, blank=True, default="")
    extra_reason = models.TextField(blank=True, default="")
    extra_review = models.CharField(max_length=40, blank=True, default="")
    # game: the PEO's written determination (no legal unit for game, so the guideline table is not applied)
    peo_mi = models.PositiveSmallIntegerField(null=True, blank=True)
    peo_me = models.PositiveSmallIntegerField(null=True, blank=True)
    peo_ref = models.CharField(max_length=200, blank=True, default="")
    updated_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    updated_note = models.CharField(max_length=200, blank=True, default="")          # e.g. "seed_register (made-up data)"
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(kind__in=["R", "P", "G", "O"]), name="register_profile_kind"),
            models.CheckConstraint(condition=Q(legal_grade__in=["", "rural", "low", "high"]), name="register_profile_legal_grade"),
            models.CheckConstraint(condition=Q(extra_role__in=["", "MI", "ME", "PME"]), name="register_profile_extra_role"),
        ]

    def __str__(self):
        return f"register {self.abattoir_id}"


class IndustryReply(models.Model):
    """The abattoir's own answer to a CAR directed at it (root cause, corrective and preventive action, responsible person, completion
    date), typed on the office website. Append-only, server time, chained into the CAR's day ledger (register/0002). It does not count as
    the recipient's reply (the ledger's NcReply, typed by the inspector): the inspector is told and records it."""
    reply_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    nc = models.ForeignKey(NonConformance, on_delete=models.PROTECT, related_name="industry_replies")
    record = models.ForeignKey(DailyRecord, on_delete=models.PROTECT, related_name="+")     # the CAR's own day (its chain)
    message = models.OneToOneField(MessageReceipt, on_delete=models.PROTECT, related_name="+")
    entered_by = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    root_cause = models.TextField()
    corrective_action = models.TextField()
    responsible = models.CharField(max_length=200, blank=True, default="")
    completion_on = models.DateField(null=True, blank=True)
    round_no = models.IntegerField(default=1)
    flags = models.JSONField(default=list)
    recorded_at = models.DateTimeField(auto_now_add=True)                               # set again by the database (server time)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(round_no__gte=1), name="register_industry_reply_round")]
