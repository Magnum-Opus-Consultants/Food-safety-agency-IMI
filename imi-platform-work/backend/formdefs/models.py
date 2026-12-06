"""Item 3: forms as data (design 03, section 3 part B). A published version is frozen by a database trigger."""
import uuid

from django.db import models
from django.db.models import Q

KINDS = ["yes_no", "reading", "choice", "count", "text", "lot", "notifiable"]
STATUSES = ["CONFIRMED", "FROM_REGULATION", "FROM_CALL", "TO_BE_CONFIRMED", "FROM_McAULEY"]   # FROM_McAULEY: form v2 (addendum 08)


class FormDefinition(models.Model):
    form_code = models.CharField(max_length=32, primary_key=True)
    title = models.CharField(max_length=200)
    species_group = models.CharField(max_length=16)
    part = models.CharField(max_length=16)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(part__in=["morning", "production", "end_of_day"]), name="formdef_part")]


class FormVersion(models.Model):
    form_version_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    form = models.ForeignKey(FormDefinition, on_delete=models.PROTECT, related_name="versions", db_column="form_code")
    version_no = models.PositiveIntegerField()
    state = models.CharField(max_length=16, default="draft")
    placeholder = models.BooleanField(default=False)      # True = demo content, not the signed form
    source_document = models.TextField()
    content_hash = models.CharField(max_length=64)        # SHA-256 of the loaded file content: same number + other content is refused
    signed_off_by = models.CharField(max_length=200, null=True, blank=True)
    signed_off_on = models.DateField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["form", "version_no"], name="formversion_unique_no"),
            models.CheckConstraint(condition=Q(state__in=["draft", "published", "retired"]), name="formversion_state"),
        ]


class FormItem(models.Model):
    form_item_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    form_version = models.ForeignKey(FormVersion, on_delete=models.PROTECT, related_name="items")
    item_key = models.CharField(max_length=64)
    order_no = models.PositiveIntegerField()
    section = models.CharField(max_length=100)
    label = models.TextField()
    kind = models.CharField(max_length=16)
    group_key = models.CharField(max_length=32, blank=True, default="")   # "per_chiller": one slot per chiller of the abattoir
    repeat_min = models.PositiveIntegerField(default=1)
    repeat_max = models.PositiveIntegerField(default=1)
    required = models.BooleanField(default=True)
    number_required = models.BooleanField(default=False)                  # a reading that needs its equipment number (sterilizer 3)
    direction = models.CharField(max_length=4, default="none")
    limit_num = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    limit_variants = models.JSONField(null=True, blank=True)
    unit = models.CharField(max_length=16, blank=True, default="")
    options = models.JSONField(null=True, blank=True)
    fail_value = models.CharField(max_length=16, blank=True, default="")    # yes/no answer that makes a FAILED item
    problem_value = models.CharField(max_length=16, blank=True, default="") # ante-mortem answer that is a problem (shown, not a failed item)
    area = models.CharField(max_length=64, blank=True, default="")
    critical = models.BooleanField(default=False)
    photo_if_no = models.BooleanField(default=False)
    status = models.CharField(max_length=16)
    source_ref = models.TextField()
    open_question = models.TextField(null=True, blank=True)
    details = models.JSONField(default=dict, blank=True)                  # fail_label, disease_list, ...

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["form_version", "item_key"], name="formitem_unique_key"),
            models.CheckConstraint(condition=Q(kind__in=KINDS), name="formitem_kind"),
            models.CheckConstraint(condition=Q(status__in=STATUSES), name="formitem_status"),
            models.CheckConstraint(condition=Q(direction__in=["max", "min", "none"]), name="formitem_direction"),
            models.CheckConstraint(condition=Q(kind="reading") | Q(direction="none"), name="formitem_direction_only_readings"),
            models.CheckConstraint(condition=Q(direction="none") | (Q(limit_num__isnull=True) & Q(limit_variants__isnull=False))
                                   | (Q(limit_num__isnull=False) & Q(limit_variants__isnull=True)), name="formitem_one_limit"),
            models.CheckConstraint(condition=Q(repeat_min__lte=models.F("repeat_max")), name="formitem_repeat_range"),
        ]
        ordering = ["order_no"]
