"""Large reports, made in the background by `manage.py report_worker` (a separate, low-priority process), never inside a web request.

A job keeps the person who asked and the query as text; when it runs, the query is read again WITH THAT PERSON'S CURRENT SCOPE (a person
who lost a province meanwhile does not get it). Only the person who asked may see the job or fetch its file. Jobs are kept 2 days.
"""
import datetime
import logging

from django.db import transaction
from django.utils import timezone

from .engine import ReportError, parse_query, run_report
from .exports import make
from .models import ReportJob
from .refresh import freshness

KEEP = datetime.timedelta(days=2)
STALE = datetime.timedelta(minutes=20)
log = logging.getLogger("imi.reports")


def create(person, q, fmt):
    return ReportJob.objects.create(person=person, params=q.params(), fmt=fmt)


def run_job(job):
    try:
        q = parse_query(job.params, job.person)
        rep = run_report(q, freshness())
        if job.fmt == "json":
            job.result = rep
        else:
            job.content, job.filename, _ = make(rep, job.fmt)
            job.content = bytes(job.content)
        job.status = "done"
    except ReportError as e:
        job.status, job.error = "failed", e.text
    except Exception as e:                                 # a failed job must never stop the worker; the reason is kept and logged
        log.exception("report job %s failed", job.pk)
        job.status, job.error = "failed", f"the report could not be made ({type(e).__name__})"
    job.finished_at = timezone.now()
    job.save(update_fields=["status", "error", "result", "content", "filename", "finished_at"])
    return job


def take_one():
    with transaction.atomic():
        job = (ReportJob.objects.select_for_update(skip_locked=True).select_related("person")
               .filter(status="queued").order_by("created_at").first())
        if job is None:
            return None
        job.status, job.started_at = "running", timezone.now()
        job.save(update_fields=["status", "started_at"])
    return job


def process(max_jobs=5):
    """Run up to `max_jobs` queued jobs; put back jobs left 'running' by a stopped worker; drop jobs older than 2 days."""
    now = timezone.now()
    ReportJob.objects.filter(status="running", started_at__lt=now - STALE).update(status="queued", started_at=None)
    ReportJob.objects.filter(created_at__lt=now - KEEP).delete()
    done = 0
    while done < max_jobs:
        job = take_one()
        if job is None:
            break
        run_job(job)
        done += 1
    return done


def view(job):
    out = {"job_id": str(job.job_id), "status": job.status, "format": job.fmt, "created_at": timezone.localtime(job.created_at).isoformat(timespec="seconds"),
           "error": job.error or None, "filename": job.filename or None}
    if job.status == "queued":
        ahead = ReportJob.objects.filter(status__in=["queued", "running"], created_at__lt=job.created_at).count()
        out["waiting_for"] = ahead
    if job.status == "done" and job.fmt == "json":
        out["result"] = job.result
    return out
