"""Hygiene assessment (HAS) per abattoir: category scores, weights, final score and rating (Louis's office design, More > Hygiene (HAS)).

Louis, 7 Nov 2026: the HAS division runs its audits in the electronic HAS system (foodsafetyaudits.co.za). FSA has no access to it yet, so
until the import exists (has/importer.py: the marked place) an audit is TYPED in IMI from the HAS report: the assessor's category scores,
the audit date, who audited, who verified and the HAS system's report number; the platform does the arithmetic (has/scoring.py).

Nothing is overwritten or deleted (the database refuses it: has/0002): a wrong audit is CORRECTED by a new audit that names the one it
replaces, with a reason, or WITHDRAWN with a reason. Every row keeps who entered it and when. The form code is stored with every audit
and the weight with every category score, because the weights changed between the 2018 and later forms.
"""
import uuid

from django.db import models
from django.db.models import Q

from people.models import Abattoir, Person


class HasAudit(models.Model):
    audit_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    abattoir = models.ForeignKey(Abattoir, on_delete=models.PROTECT, related_name="has_audits")
    form_code = models.CharField(max_length=32)                       # VPH-HAS01 (red meat, A to J) or POULTRY-FINAL (final score only)
    audit_date = models.DateField()
    assessor = models.CharField(max_length=200)                       # who audited, as on the HAS report
    verified_by = models.CharField(max_length=200, blank=True, default="")
    source_reference = models.CharField(max_length=100)               # the HAS system's report number (or the paper report's reference)
    origin = models.CharField(max_length=16, default="typed")         # typed in IMI from the HAS report (the import adds its own value)
    final_score = models.FloatField()                                 # the design's arithmetic (scoring.final_score); poultry: as typed
    rating = models.CharField(max_length=16)                          # gold / below / low / unrated (scoring.rating_of)
    entered_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    entered_note = models.CharField(max_length=200, blank=True, default="")   # a server command (the seed) names itself here
    entered_at = models.DateTimeField(auto_now_add=True)
    replaces = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT, related_name="replaced_by")
    change_reason = models.TextField(blank=True, default="")
    withdrawn_at = models.DateTimeField(null=True, blank=True)
    withdrawn_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    withdrawn_reason = models.TextField(blank=True, default="")

    class Meta:
        indexes = [models.Index(fields=["abattoir", "audit_date"], name="has_audit_ab_date")]
        constraints = [
            models.CheckConstraint(condition=Q(form_code__in=["VPH-HAS01", "POULTRY-FINAL"]), name="has_audit_form_code"),
            models.CheckConstraint(condition=Q(origin__in=["typed"]), name="has_audit_origin"),
            models.CheckConstraint(condition=Q(rating__in=["gold", "below", "low", "unrated"]), name="has_audit_rating"),
            models.CheckConstraint(condition=Q(final_score__gte=0, final_score__lte=100), name="has_audit_final_0_100"),
            models.CheckConstraint(condition=~Q(assessor=""), name="has_audit_assessor_given"),
            models.CheckConstraint(condition=~Q(source_reference=""), name="has_audit_source_given"),
            models.CheckConstraint(condition=Q(entered_by__isnull=False) | ~Q(entered_note=""), name="has_audit_who_entered"),
            models.CheckConstraint(condition=Q(replaces__isnull=True) | ~Q(change_reason=""), name="has_audit_correction_reason"),
            models.CheckConstraint(condition=(Q(withdrawn_at__isnull=True, withdrawn_by__isnull=True, withdrawn_reason="")
                                              | (Q(withdrawn_at__isnull=False, withdrawn_by__isnull=False) & ~Q(withdrawn_reason=""))),
                                   name="has_audit_withdrawal_complete"),
        ]

    @property
    def scores(self):
        """[score, ...] in the order A..J, or None (poultry: the final score only)."""
        if self.form_code != "VPH-HAS01":
            return None
        by = {c.category: c.score for c in self.category_scores.all()}
        from .scoring import LETTERS
        return [by[k] for k in LETTERS]


class HasCategoryScore(models.Model):
    audit = models.ForeignKey(HasAudit, on_delete=models.PROTECT, related_name="category_scores")
    category = models.CharField(max_length=2)
    score = models.DecimalField(max_digits=5, decimal_places=2)
    weight = models.DecimalField(max_digits=3, decimal_places=2)      # the form's weight when the score was entered

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["audit", "category"], name="has_score_one_per_category"),
            models.CheckConstraint(condition=Q(score__gte=0, score__lte=100), name="has_score_0_100"),
            models.CheckConstraint(condition=Q(weight__gt=0, weight__lte=1), name="has_score_weight"),
        ]
