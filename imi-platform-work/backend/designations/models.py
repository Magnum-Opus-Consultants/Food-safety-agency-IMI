"""People and designations, and the Access page (Louis's office design: renderPeople, the staffing() guideline, desigAct, renderAccess).

Louis's rules in force (IMI/CLAUDE.md): people are DESIGNATED by the Department, not registered; only head office and the regional
managers act on designations (file, mail, copies, reminders); the PEO, the NEO and industry see the received list and the certificate
only. Documents are kept as REFERENCES (a file name), never as the file itself. No ID numbers, pay or home details are kept here.
Every write keeps who and when on the row, and a line in the designation's history (DesignationEvent).
The abattoir's registered capacity, species kind, FSA-client flag, slaughter days, the Department-required extra (letter reference, date,
by, reason, review) and the PEO's determination for game are the REGISTER's (register.AbattoirProfile): read from there, never copied.
"""
from django.db import models
from django.db.models import Q
from django.utils import timezone

from people.models import Abattoir, Person

ROLES = [("MI", "Meat inspector"), ("ME", "Meat examiner"), ("PME", "Poultry meat examiner Level II"), ("CL", "Classifier"),
         ("VET", "Veterinarian (contracted)")]
STATUSES = [("not_started", "Not started"), ("pack_incomplete", "Pack incomplete"), ("submitted", "Submitted"),
            ("designated", "Designated"), ("not_applicable", "n/a (classification is not a designation under the Scheme)")]


class Designation(models.Model):
    """One record per person, per role, at one abattoir (the design's "Designation register (one record per person, per role)"):
    the person placed on site and the Department's designation of that person. A vet who covers several abattoirs has one record
    per abattoir, all with the same reference. A classifier is placed but not designated (status not_applicable)."""
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="designations")
    abattoir = models.ForeignKey(Abattoir, on_delete=models.PROTECT, related_name="designations")
    role = models.CharField(max_length=8, choices=ROLES)
    senior = models.BooleanField(default=False)                     # "Senior meat inspector"
    on_site = models.BooleanField(default=True)                     # placed at this abattoir now
    status = models.CharField(max_length=20, choices=STATUSES, default="not_started")
    reference = models.CharField(max_length=120, blank=True, default="")      # the Department's reference on the letter
    letter_date = models.DateField(null=True, blank=True)                     # the date of the designation letter
    designated_by = models.CharField(max_length=200, blank=True, default="")  # e.g. "PEO Gauteng"
    certificate = models.CharField(max_length=300, blank=True, default="")    # the letter / certificate: a file NAME (reference) only
    submitted_on = models.DateField(null=True, blank=True)                    # when FSA submitted the application to the province
    submitted_to = models.CharField(max_length=300, blank=True, default="")
    mail = models.JSONField(default=dict, blank=True)               # the submission record: {on, to, subject, files}
    reminders = models.JSONField(default=list, blank=True)          # ISO dates the province was reminded
    competency_checked = models.CharField(max_length=60, blank=True, default="")
    vet_contract_version = models.CharField(max_length=20, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(default=timezone.now)
    updated_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["person", "abattoir", "role"], name="designation_one_per_person_role_abattoir"),
            models.CheckConstraint(condition=Q(role__in=["MI", "ME", "PME", "CL", "VET"]), name="designation_role"),
            models.CheckConstraint(condition=Q(status__in=["not_started", "pack_incomplete", "submitted", "designated",
                                                           "not_applicable"]), name="designation_status"),
            models.CheckConstraint(condition=~Q(status="designated") | ~Q(reference=""), name="designation_designated_has_reference"),
        ]

    def __str__(self):
        return f"{self.person} {self.role} {self.abattoir}"


class DesignationDocument(models.Model):
    """One supporting document of the application pack (the design's DESIG_DOCS list): the file's NAME only, as a reference."""
    designation = models.ForeignKey(Designation, on_delete=models.PROTECT, related_name="documents")
    item = models.CharField(max_length=200)
    file_name = models.CharField(max_length=300)
    added_at = models.DateTimeField(default=timezone.now)
    added_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["designation", "item"], name="designation_document_one_per_item")]


class DesignationEvent(models.Model):
    """The history of one designation record: who did what, when (written by the server when the action happens; never edited)."""
    designation = models.ForeignKey(Designation, on_delete=models.PROTECT, related_name="events")
    at = models.DateTimeField(default=timezone.now)
    who = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    who_name = models.CharField(max_length=200)
    what = models.TextField()

    class Meta:
        ordering = ["at", "id"]


class ProvinceContact(models.Model):
    """Province contacts: who handles designations in each province office (entered once by FSA, can be changed)."""
    province = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=200, blank=True, default="")
    email = models.CharField(max_length=254, blank=True, default="")
    updated_at = models.DateTimeField(default=timezone.now)
    updated_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")


class VetHours(models.Model):
    """The vet's visit log, one line a week: the hours the contracted vet delivered at the abattoir (the vets table: "Delivered h/week
    (last 4 weeks)")."""
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="vet_hours")
    abattoir = models.ForeignKey(Abattoir, on_delete=models.PROTECT, related_name="vet_hours")
    week_of = models.DateField()                                     # the Monday of the week
    hours = models.DecimalField(max_digits=5, decimal_places=1)
    recorded_at = models.DateTimeField(default=timezone.now)
    recorded_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["person", "abattoir", "week_of"], name="vet_hours_one_per_week"),
            models.CheckConstraint(condition=Q(hours__gte=0, hours__lte=168), name="vet_hours_0_168"),
        ]
