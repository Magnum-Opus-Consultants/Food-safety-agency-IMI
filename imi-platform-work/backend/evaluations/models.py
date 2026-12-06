"""Evaluations of inspection personnel (Louis's office design, 'Evaluations': renderEvals, renderEvalsMain, renderForms).

The quarterly competence evaluation of each meat inspector and examiner (the supervisor's checklist), on McAuley's forms. FSA-internal:
PEO, NEO and industry never see it (no evaluation permission; every route refuses them).

- EvalForm / EvalFormVersion: the evaluation forms as versioned data (the design's FORMS and FORM_REGISTER). A version is loaded once
  by a migration and never changed (a changed form is a new version); an evaluation keeps the version it was filled in on.
- Evaluee: which grade a person is evaluated as (MI, ME, PME) and the role name the list shows under the name. The person and the
  abattoir come from people.Person and people.Assignment (an 'inspector' assignment at an abattoir).
- Evaluation: one evaluation of one person (abattoir, form version, answers, marks, band, reason, the two signatures with their times
  or the recorded refusal, status). The quarter comes from the date of the evaluation, never from a typed "Round" (design).
- EvaluationEvent: the history of each evaluation (who did what, when), written by the server, never changed or deleted (0002).
"""
import uuid

from django.db import models
from django.db.models import Q
from django.utils import timezone

GRADES = [("MI", "Meat inspector"), ("ME", "Meat examiner"), ("PME", "Poultry meat examiner")]
STATUSES = [("draft", "Being filled in"), ("complete", "Complete")]
ENTRIES = [("screen", "Filled in on the platform"), ("paper", "Recorded from the paper form")]


class EvalForm(models.Model):
    """One evaluation form (the design's FORMS key, or a received form that is not built yet)."""
    form_code = models.CharField(max_length=16, primary_key=True)        # croc, poul, ost, rm, pmi
    label = models.CharField(max_length=200)                             # as the design's "Questions failed most often" list
    species = models.CharField(max_length=1)                             # R red meat, P poultry, O ostrich, C crocodile, G game
    grades = models.CharField(max_length=32)                             # who is evaluated on it, e.g. "MI" or "MI,ME"
    order_no = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order_no"]
        constraints = [models.CheckConstraint(condition=Q(species__in=["R", "P", "O", "C", "G"]), name="evalform_species")]


class EvalFormVersion(models.Model):
    version_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    form = models.ForeignKey(EvalForm, on_delete=models.PROTECT, related_name="versions", db_column="form_code")
    version_no = models.PositiveIntegerField()
    doc_no = models.CharField(max_length=200)                            # as printed: "SOP-MSA-CM-C004"
    revision = models.CharField(max_length=16)                           # as printed: "V5"
    issued = models.CharField(max_length=40, blank=True, default="")     # as printed: "1 December 2024"
    effective = models.CharField(max_length=40, blank=True, default="")
    form_no = models.CharField(max_length=200)                           # what the list shows: "SOP-MSA-RM-B004 V5"
    built = models.BooleanField(default=False)                           # True: sections and items are here; it is filled in on screen
    total = models.PositiveIntegerField(null=True, blank=True)           # the form's total marks
    content = models.JSONField(default=dict)                             # title, header, sections (items with codes), example, notes
    content_hash = models.CharField(max_length=64)
    source = models.TextField(default="")
    loaded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["form", "version_no"], name="evalformversion_unique_no")]

    def __str__(self):
        return self.form_no


class Evaluee(models.Model):
    """The grade a person is evaluated as, and the role name shown under the name (the design's p.roleName)."""
    person = models.OneToOneField("people.Person", on_delete=models.PROTECT, primary_key=True, related_name="evaluee")
    grade = models.CharField(max_length=8, choices=GRADES)
    role_name = models.CharField(max_length=100)
    set_by = models.CharField(max_length=200)
    set_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(grade__in=["MI", "ME", "PME"]), name="evaluee_grade")]


class Evaluation(models.Model):
    evaluation_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    person = models.ForeignKey("people.Person", on_delete=models.PROTECT, related_name="evaluations_received")
    abattoir = models.ForeignKey("people.Abattoir", on_delete=models.PROTECT, related_name="evaluations")
    form_version = models.ForeignKey(EvalFormVersion, on_delete=models.PROTECT, related_name="evaluations")
    grade = models.CharField(max_length=8)                               # the designation evaluated (MI, ME, PME) at the time
    entry = models.CharField(max_length=8, default="screen")
    status = models.CharField(max_length=10, default="draft")
    reason = models.CharField(max_length=64, blank=True, default="")
    answers = models.JSONField(default=dict)                             # item code -> "y" | "n" | "na"
    marks = models.PositiveIntegerField(null=True, blank=True)           # Yes answers (complete only)
    na_count = models.PositiveIntegerField(default=0)
    denominator = models.PositiveIntegerField(null=True, blank=True)     # total - N/A (complete only)
    band = models.CharField(max_length=32, blank=True, default="")       # from the ONE band table, on the unrounded percentage
    evaluated_on = models.DateField(null=True, blank=True)               # the date of the evaluation (complete only)
    year = models.PositiveSmallIntegerField(null=True, blank=True)       # the calendar quarter of evaluated_on
    quarter = models.PositiveSmallIntegerField(null=True, blank=True)
    evaluator = models.ForeignKey("people.Person", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    evaluator_label = models.CharField(max_length=200, blank=True, default="")   # made-up history: "Regional manager or the Department"
    evaluator_signed_at = models.DateTimeField(null=True, blank=True)
    evaluated_signed_at = models.DateTimeField(null=True, blank=True)   # the person evaluated signs on the same device (design)
    refused = models.BooleanField(default=False)
    refused_reason = models.TextField(blank=True, default="")
    refused_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey("people.Person", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)
    updated_by = models.ForeignKey("people.Person", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(status__in=["draft", "complete"]), name="evaluation_status"),
            models.CheckConstraint(condition=Q(entry__in=["screen", "paper"]), name="evaluation_entry"),
            models.CheckConstraint(condition=Q(grade__in=["MI", "ME", "PME"]), name="evaluation_grade"),
            models.CheckConstraint(condition=Q(quarter__isnull=True) | Q(quarter__gte=1, quarter__lte=4), name="evaluation_quarter_1_4"),
            models.CheckConstraint(condition=Q(status="draft") | (Q(marks__isnull=False) & Q(denominator__gt=0) & Q(evaluated_on__isnull=False)
                                                                  & Q(year__isnull=False) & Q(quarter__isnull=False) & ~Q(band="")),
                                   name="evaluation_complete_has_result"),
            models.CheckConstraint(condition=~(Q(refused=True) & Q(evaluated_signed_at__isnull=False)), name="evaluation_signed_or_refused"),
            models.UniqueConstraint(fields=["person", "form_version"], condition=Q(status="draft"), name="evaluation_one_draft_per_form"),
        ]
        indexes = [models.Index(fields=["person", "status"]), models.Index(fields=["year", "quarter"])]


class EvaluationEvent(models.Model):
    """One history line: [when, who, what] (the design's histAdd('eval', ...)). Never changed or deleted (database rule, 0002)."""
    evaluation = models.ForeignKey(Evaluation, on_delete=models.PROTECT, related_name="events")
    at = models.DateTimeField(default=timezone.now)
    actor = models.ForeignKey("people.Person", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    actor_name = models.CharField(max_length=200)
    what = models.TextField()

    class Meta:
        ordering = ["at", "id"]
