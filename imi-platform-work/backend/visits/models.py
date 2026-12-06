"""The regional manager's abattoir visits and the on-duty card (Louis's office design, 'My visits': renderVisits, visDuty, visChecklist).

Louis's rules in force (IMI/CLAUDE.md): an abattoir is visited formally at least once a quarter, or sooner when operations require it;
the on-duty number required comes from the staffing guideline and only DESIGNATED and PRESENT people count; the visit score and the
evaluation bands are two separate scores; the visit-risk cut-offs are NOT set yet (none is invented here).
Every write keeps who and when, and a line in the visit's history (VisitEvent).
"""
import uuid

from django.db import models
from django.db.models import Q
from django.utils import timezone

from people.models import Abattoir, Person

VISIT_TYPES = ["Quarterly visit", "Follow-up", "Non-conformance verification", "Staffing check", "HAS verification",
               "Investigation (complaint)"]
ACTING = [("rm", "Regional manager"), ("arm", "Assistant regional manager"), ("ho", "FSA head office")]
STATUSES = [("in_progress", "In progress"), ("submitted", "Submitted and locked"), ("discarded", "Closed without saving")]
ATTENDANCE = [("present", "Present"), ("late", "Present, arrived late"), ("leave", "On leave"), ("off", "Not slaughtering")]


class Visit(models.Model):
    """One formal visit (the Abattoir Visit Report, draft layout): who, where, planned and done dates, the answers, findings, score."""
    visit_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    abattoir = models.ForeignKey(Abattoir, on_delete=models.PROTECT, related_name="visits")
    by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="visits_done")   # who visits
    by_name = models.CharField(max_length=200)                       # his name and role as shown on the report and in the history
    acting = models.CharField(max_length=8, choices=ACTING)
    visit_type = models.CharField(max_length=60)
    status = models.CharField(max_length=16, choices=STATUSES, default="in_progress")
    planned_on = models.DateField(null=True, blank=True)
    planned_time = models.CharField(max_length=5, blank=True, default="")
    why = models.TextField(blank=True, default="")                  # why the stop was suggested
    started_at = models.DateTimeField(default=timezone.now)
    done_on = models.DateField(null=True, blank=True)               # the date the visit was submitted (the formal visit date)
    submitted_at = models.DateTimeField(null=True, blank=True)
    answers = models.JSONField(default=dict, blank=True)            # {question id: "y" | "p" | "n" | "na"}
    notes = models.JSONField(default=dict, blank=True)              # {question id: note} (required for Partial and N/A)
    findings = models.JSONField(default=dict, blank=True)           # {question id: "Critical" | "Major" | "Minor"} (each No)
    previous = models.JSONField(default=dict, blank=True)           # {CAR id: the answer on the previous finding}
    on_duty = models.JSONField(default=dict, blank=True)            # the on-duty card when submitted: day, required, counting, gap
    signed_official_at = models.DateTimeField(null=True, blank=True)
    signed_official_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    signed_manager_at = models.DateTimeField(null=True, blank=True)  # the abattoir manager signs on the visitor's screen
    score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)     # the visit score (%), never an evaluation band
    points = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    answered = models.PositiveSmallIntegerField(default=0)
    na_count = models.PositiveSmallIntegerField(default=0)
    change_requested_at = models.DateTimeField(null=True, blank=True)
    change_requested_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(default=timezone.now)
    updated_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(status__in=["in_progress", "submitted", "discarded"]), name="visit_status"),
            models.CheckConstraint(condition=Q(acting__in=["rm", "arm", "ho"]), name="visit_acting"),
            models.CheckConstraint(condition=~Q(status="submitted") | Q(done_on__isnull=False), name="visit_submitted_has_date"),
            models.UniqueConstraint(fields=["by", "abattoir"], condition=Q(status="in_progress"), name="visit_one_open_per_person_abattoir"),
        ]


class VisitEvent(models.Model):
    """The history of one visit: who did what, when (written by the server when the action happens; never edited)."""
    visit = models.ForeignKey(Visit, on_delete=models.PROTECT, related_name="events")
    at = models.DateTimeField(default=timezone.now)
    who = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    who_name = models.CharField(max_length=200)
    what = models.TextField()

    class Meta:
        ordering = ["at", "id"]


class PlanRemoval(models.Model):
    """A stop the person removed from his suggested list ("accept it or remove a stop"); "Put back" ends it (the row stays)."""
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    abattoir = models.ForeignKey(Abattoir, on_delete=models.PROTECT, related_name="+")
    removed_at = models.DateTimeField(default=timezone.now)
    restored_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["person", "abattoir"], condition=Q(restored_at__isnull=True),
                                               name="plan_removal_one_live")]


class Attendance(models.Model):
    """The attendance register (one line per person, abattoir and slaughter day): present, late, on leave or not slaughtering.
    record_done: the person completed the daily record that day. Where no line exists, the on-duty card reads the daily records."""
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    abattoir = models.ForeignKey(Abattoir, on_delete=models.PROTECT, related_name="+")
    day = models.DateField()
    status = models.CharField(max_length=8, choices=ATTENDANCE)
    record_done = models.BooleanField(default=True)
    recorded_at = models.DateTimeField(default=timezone.now)
    recorded_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["person", "abattoir", "day"], name="attendance_one_per_day"),
            models.CheckConstraint(condition=Q(status__in=["present", "late", "leave", "off"]), name="attendance_status"),
        ]


class StaffingFinding(models.Model):
    """'Raise staffing finding': fewer designated people on duty than the number required (for the regional manager the same day;
    the inspector sets the severity)."""
    abattoir = models.ForeignKey(Abattoir, on_delete=models.PROTECT, related_name="+")
    day = models.DateField()
    required = models.JSONField(default=dict)
    counting = models.JSONField(default=dict)
    gap = models.PositiveSmallIntegerField()
    raised_at = models.DateTimeField(default=timezone.now)
    raised_by = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
