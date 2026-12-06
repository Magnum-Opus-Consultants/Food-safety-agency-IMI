"""Read-only summary views of Louis's office design: National morning view, Daily records, Schedule 8 and 9.

The views read the ledger (ledger.DailyRecord, its Production rows and ante-mortem lots, MorningClose, NonConformance); nothing here
copies those numbers. The one table of this app is the regional manager's action on a missed daily record (the design's "Inspection
staff: who completed the daily record", Louis 7 Nov 2026: "we must see who completed and who did not ... for the regional managers to
evaluate and take action"). Each action is a NEW row (who and when on every row); the latest row for a person and a day counts, the
older rows are its history. Rows are never changed or deleted by the program.
"""
import uuid

from django.db import models

from people.models import Abattoir, Person

STAFF_ACTIONS = ["Not yet contacted", "Called: reason accepted (leave, no signal, other)", "Called: told to complete it today",
                 "Written warning", "Escalated to head office"]


class StaffAction(models.Model):
    action_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")          # the inspector who missed the day
    abattoir = models.ForeignKey(Abattoir, on_delete=models.PROTECT, related_name="+")
    day = models.DateField()                                                               # the day of the daily record
    action = models.CharField(max_length=80)
    recorded_by = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["day", "person"], name="officeviews_staffact_day")]
        constraints = [models.CheckConstraint(condition=models.Q(action__in=STAFF_ACTIONS), name="officeviews_staffaction_known")]
