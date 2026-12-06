"""The report routes (office website; web session only: they sit under /api/v1/manager/, which a phone pass never reaches).

Every route needs 'report.read' (regional and assistant regional managers, the IMI manager, head office, the CEO and vets), and every
report is limited to the person's own abattoirs for that permission.

  GET manager/reports/options                 what can be chosen (findings, species, provinces, abattoirs in scope, periods)
  GET manager/reports/run?...                 the report as data (202 + a job for a large one, made in the background)
  GET manager/reports/export?fmt=pdf|xlsx|docx&...   the same report as a file, A4 (202 + a job for a large one)
  GET manager/reports/jobs/<job_id>           a background job's state (and, for an on-screen report, its result)
  GET manager/reports/jobs/<job_id>/file      a background job's file
"""
import uuid

from django.http import Http404, HttpResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from ledger.views import person_of
from people.scope import abattoirs_in_scope

from . import jobs
from .engine import AREAS, BREAKDOWNS, DETAILS, PERIODS, PERMISSION, SYNC_LIMIT, ReportError, parse_query, run_report, today_sa
from .exports import CONTENT_TYPES, make
from .findings import MEASURES, SPECIES, registry, topics
from .models import DayFact, ReportJob
from .refresh import INLINE_LIMIT, freshness, refresh

NO_STORE = {"Cache-Control": "no-store"}


def _iso(t):
    from django.utils import timezone
    return timezone.localtime(t).isoformat(timespec="seconds") if t else None


def _catch_up():
    """Bring the totals up to date for a few changed days before a report is read (never a long backlog: that is the worker's)."""
    try:
        refresh(limit=INLINE_LIMIT)
    except Exception:                                      # the report is still shown from the totals as they are
        import logging
        logging.getLogger("imi.reports").exception("catch-up refresh before a report failed")
    return freshness()


def _err(e):
    return Response({"detail": e.text}, status=e.status, headers=NO_STORE)


class ReportOptionsView(APIView):
    http_method_names = ["get", "options"]
    required_permission = PERMISSION

    def get(self, request):
        person = person_of(request)
        abs_ = abattoirs_in_scope(person, PERMISSION).filter(active=True).order_by("province", "code")
        reg = registry()
        fr = freshness()
        groups = topics(reg)
        # diseases typed on the Morning that match no entry, and old form names whose type was not recorded ('Swine Fever'): they are
        # never guessed, so they are offered here, each on its own line, when the person's abattoirs have them
        seen_rows = set(DayFact.objects.filter(abattoir__in=abattoirs_in_scope(person, PERMISSION), finding__regex=r"^(UNLISTED|UNDECIDED):")
                        .values_list("finding", "measure"))
        seen = sorted({c for c, _ in seen_rows})
        if seen:
            # Production (spec 29 Nov 2026): a condition seen only as a condemnation is offered as condemnations, not as a disease noted
            def measure_of(c):
                ms = {m for x, m in seen_rows if x == c}
                return "notified" if ms - {"condemned", "offal_condemned"} or not ms else ("condemned" if "condemned" in ms else "offal_condemned")
            groups.append({"label": "Seen in the data: not on the list, or the type not recorded", "items": [
                {"id": f"{c}|{measure_of(c)}", "finding": c, "measure": measure_of(c), "label": reg.resolve(c).name, "has_data": True,
                 "note": reg.resolve(c).note} for c in seen]})
        return Response({
            "topics": groups, "finding_list": reg.source,
            "species": [{"code": "", "label": "All species"}] + [{"code": s["code"], "label": s["label"]} for s in SPECIES],
            "provinces": sorted({a.province for a in abs_}),
            "abattoirs": [{"code": a.code, "name": a.name, "province": a.province} for a in abs_],
            "areas": AREAS, "periods": PERIODS, "breakdowns": BREAKDOWNS, "details": DETAILS,
            "measures": {k: v["label"] for k, v in MEASURES.items()},
            "today": today_sa().isoformat(), "background_above_abattoir_days": SYNC_LIMIT,
            "data_updated_at": _iso(fr["last_updated"]), "pending_days": fr["pending_days"],
        }, headers=NO_STORE)


class ReportRunView(APIView):
    http_method_names = ["get", "options"]
    required_permission = PERMISSION

    def get(self, request):
        person = person_of(request)
        try:
            q = parse_query(request.query_params, person)
        except ReportError as e:
            return _err(e)
        if q.big:
            job = jobs.create(person, q, "json")
            return Response({**jobs.view(job), "background": True,
                             "detail": "A large report: it is made in the background. This page checks every few seconds."}, status=202, headers=NO_STORE)
        return Response(run_report(q, _catch_up()), headers=NO_STORE)


class ReportExportView(APIView):
    http_method_names = ["get", "options"]
    required_permission = PERMISSION

    def get(self, request):
        person = person_of(request)
        fmt = str(request.query_params.get("fmt") or "").lower()
        if fmt not in CONTENT_TYPES:
            return Response({"detail": "fmt must be pdf, xlsx or docx"}, status=400, headers=NO_STORE)
        try:
            q = parse_query(request.query_params, person)
        except ReportError as e:
            return _err(e)
        if q.big:
            job = jobs.create(person, q, fmt)
            return Response({**jobs.view(job), "background": True,
                             "detail": "A large report: the file is made in the background. This page checks every few seconds."}, status=202, headers=NO_STORE)
        body, name, ctype = make(run_report(q, _catch_up()), fmt)
        return _file(body, name, ctype)


def _file(body, name, ctype):
    r = HttpResponse(bytes(body), content_type=ctype)
    r["Content-Disposition"] = f'attachment; filename="{name}"'
    r["Cache-Control"] = "no-store"
    r["X-Content-Type-Options"] = "nosniff"
    return r


def _own_job(request, job_id):
    person = person_of(request)
    try:
        return ReportJob.objects.get(pk=uuid.UUID(str(job_id)), person=person)
    except (ReportJob.DoesNotExist, ValueError):
        raise Http404                                       # another person's job is "not found", never "forbidden"


class ReportJobView(APIView):
    http_method_names = ["get", "options"]
    required_permission = PERMISSION

    def get(self, request, job_id):
        return Response(jobs.view(_own_job(request, job_id)), headers=NO_STORE)


class ReportJobFileView(APIView):
    http_method_names = ["get", "options"]
    required_permission = PERMISSION

    def get(self, request, job_id):
        job = _own_job(request, job_id)
        if job.fmt == "json":
            return Response({"detail": "this job is an on-screen report: it has no file"}, status=400, headers=NO_STORE)
        if job.status != "done" or job.content is None:
            return Response({"detail": f"the file is not ready ({job.status})", "status": job.status}, status=409, headers=NO_STORE)
        return _file(job.content, job.filename, CONTENT_TYPES[job.fmt])
