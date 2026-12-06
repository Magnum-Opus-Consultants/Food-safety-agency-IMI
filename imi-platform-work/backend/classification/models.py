"""Classification and APS (product standards) (Louis's office design, More > Classification and APS).

The design shows, per month: for each red meat FSA client the cattle classified by age class (A, AB, B, C) with the classifier and, for FSA
staff, the classifier's evaluation (twice a year); and for each poultry FSA client the APS deviations (quality, brine injection,
labelling) and whether the check sheet is signed. Each month of an abattoir is one RETURN. A return is never overwritten or deleted (the
database refuses it: classification/0002): a change is a NEW return that names the one it replaces, with a reason. Every row keeps who
entered it and when, so the history of a month is the chain of its returns.
"""
import uuid

from django.db import models
from django.db.models import F, Q

from people.models import Abattoir, Person


class ClassificationReturn(models.Model):
    return_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    abattoir = models.ForeignKey(Abattoir, on_delete=models.PROTECT, related_name="classification_returns")
    month = models.DateField()                                         # the first day of the month
    species = models.CharField(max_length=16, default="cattle")        # cattle now; sheep and goats, and pigs, would follow (the design)
    slaughtered = models.PositiveIntegerField()                        # cattle slaughtered in the month (from the daily records)
    class_a = models.PositiveIntegerField()                            # age classes by permanent incisors: A none, AB 1 to 2,
    class_ab = models.PositiveIntegerField()                           # B 3 to 6, C more than 6
    class_b = models.PositiveIntegerField()
    class_c = models.PositiveIntegerField()
    classifier = models.CharField(max_length=200, blank=True, default="")   # the FSA classifier; empty = the abattoir's own (not FSA)
    evaluation_due = models.DateField(null=True, blank=True)           # FSA internal: the classifier's next evaluation (twice a year)
    entered_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    entered_note = models.CharField(max_length=200, blank=True, default="")   # a server command (the seed) names itself here
    entered_at = models.DateTimeField(auto_now_add=True)
    replaces = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT, related_name="replaced_by")
    change_reason = models.TextField(blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(species__in=["cattle"]), name="cls_species"),
            models.CheckConstraint(condition=Q(month__day=1), name="cls_month_first_day"),
            models.CheckConstraint(condition=Q(slaughtered=F("class_a") + F("class_ab") + F("class_b") + F("class_c")),
                                   name="cls_classes_add_up"),
            models.CheckConstraint(condition=Q(entered_by__isnull=False) | ~Q(entered_note=""), name="cls_who_entered"),
            models.CheckConstraint(condition=Q(replaces__isnull=True) | ~Q(change_reason=""), name="cls_change_reason"),
            # one first return per abattoir, month and species; every later one replaces the one before it (a chain)
            models.UniqueConstraint(fields=["abattoir", "month", "species"], condition=Q(replaces__isnull=True), name="cls_one_first_return"),
        ]


class ApsReturn(models.Model):
    return_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    abattoir = models.ForeignKey(Abattoir, on_delete=models.PROTECT, related_name="aps_returns")
    month = models.DateField()
    quality_deviations = models.PositiveIntegerField()
    brine_deviations = models.PositiveIntegerField()                   # brine injection deviations
    labelling_deviations = models.PositiveIntegerField()
    check_sheet_signed = models.BooleanField()
    entered_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    entered_note = models.CharField(max_length=200, blank=True, default="")
    entered_at = models.DateTimeField(auto_now_add=True)
    replaces = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT, related_name="replaced_by")
    change_reason = models.TextField(blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(month__day=1), name="aps_month_first_day"),
            models.CheckConstraint(condition=Q(entered_by__isnull=False) | ~Q(entered_note=""), name="aps_who_entered"),
            models.CheckConstraint(condition=Q(replaces__isnull=True) | ~Q(change_reason=""), name="aps_change_reason"),
            models.UniqueConstraint(fields=["abattoir", "month"], condition=Q(replaces__isnull=True), name="aps_one_first_return"),
        ]
