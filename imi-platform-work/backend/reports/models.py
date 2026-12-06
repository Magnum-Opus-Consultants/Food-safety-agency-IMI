"""Reporting (Louis Visagie, FSA: "What is the measles incidence in South Africa, by province and by abattoir?").

INPUT AND REPORTING ARE KEPT APART. The inspector's messages write only the ledger, exactly as before: nothing here is written in the
sync path, so a report can never slow down an inspector who is entering data. These tables are DERIVED from the ledger by the refresh
job (reports.refresh: the changed abattoir-days only, found from the ledger's own gap-free numbers) and can always be thrown away and
rebuilt (`manage.py report_rebuild`). They are NOT part of the ledger: not chained, not append-only, never evidence.

- DayFact: one number per abattoir, per day, per finding (an official code, or AM / NC / MORNING), per species, per measure.
- DayReported: the abattoir sent data of that kind on that day (a row) or not (no row). "No report" is the ABSENCE of a row, never a 0.
- DayStatus: which ledger lines each abattoir-day was last built from (record id -> last chain number), so the job knows what changed.
- RefreshState: one row; how far the job has read the ledger and when it last ran ("data last updated").
- ReportJob: a large report made in the background (by `manage.py report_worker`, never inside a web request).
"""
import uuid

from django.db import models

from people.models import Abattoir, Person


class DayFact(models.Model):
    abattoir = models.ForeignKey(Abattoir, on_delete=models.CASCADE, related_name="+")
    day = models.DateField()
    finding = models.CharField(max_length=80)          # official code (or the stand-in code), or AM / NC / MORNING
    species = models.CharField(max_length=40, blank=True, default="")   # "" = not split by species
    measure = models.CharField(max_length=24)
    value = models.BigIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["abattoir", "day", "finding", "species", "measure"], name="report_fact_once")]
        indexes = [models.Index(fields=["finding", "day"], name="report_fact_finding_day")]


class DayReported(models.Model):
    abattoir = models.ForeignKey(Abattoir, on_delete=models.CASCADE, related_name="+")
    day = models.DateField()
    source = models.CharField(max_length=24)           # morning | notifiable | antemortem | (later) postmortem

    class Meta:
        constraints = [models.UniqueConstraint(fields=["abattoir", "day", "source"], name="report_reported_once")]
        indexes = [models.Index(fields=["source", "day"], name="report_reported_source_day")]


class DayStatus(models.Model):
    abattoir = models.ForeignKey(Abattoir, on_delete=models.CASCADE, related_name="+")
    day = models.DateField()
    seqs = models.JSONField(default=dict)              # record_id -> the last ledger chain number included
    refreshed_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["abattoir", "day"], name="report_status_once")]


class RefreshState(models.Model):
    id = models.SmallIntegerField(primary_key=True, default=1)
    last_event_id = models.BigIntegerField(default=0)  # the highest ledger line id read (re-read with an overlap, see refresh)
    last_run_started_at = models.DateTimeField(null=True)
    last_run_at = models.DateTimeField(null=True)      # "data last updated"
    newest_event_at = models.DateTimeField(null=True)  # the newest ledger line included
    last_rebuild_at = models.DateTimeField(null=True)
    pending_days = models.IntegerField(default=0)      # abattoir-days found changed but not yet rebuilt at the last run
    lists_hash = models.CharField(max_length=64, blank=True, default="")   # the finding list the stored codes were made with


JOB_STATUS = ["queued", "running", "done", "failed"]
JOB_FORMATS = ["json", "pdf", "xlsx", "docx"]


class ReportJob(models.Model):
    job_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="+")
    params = models.JSONField()
    fmt = models.CharField(max_length=8)
    status = models.CharField(max_length=10, default="queued")
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)
    filename = models.CharField(max_length=200, blank=True, default="")
    content = models.BinaryField(null=True)
    result = models.JSONField(null=True)
    error = models.TextField(blank=True, default="")

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(status__in=JOB_STATUS), name="report_job_status"),
                       models.CheckConstraint(condition=models.Q(fmt__in=JOB_FORMATS), name="report_job_fmt")]
        indexes = [models.Index(fields=["status", "created_at"], name="report_job_queue")]
