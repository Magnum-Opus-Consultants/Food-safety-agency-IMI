"""python manage.py seed_visits: MADE-UP visits data for 'My visits' (Louis's office design): one earlier formal visit per FSA-client
abattoir (20 to 170 days ago, the design's visLast), and the attendance register of the design's demo abattoirs for their last ten
slaughter days. Run after seed_register and seed_designations. Safe to run twice: nothing that exists is changed. Refuses a database
not marked 'invented'. The practice abattoirs get no attendance lines: their on-duty card reads the real daily records."""
import datetime

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from designations import demo
from designations.models import Designation
from designations.staffing import basis_of
from people.dbkind import current_kind
from people.models import Abattoir, Assignment
from visits import logic as L
from visits.models import Attendance, Visit, VisitEvent

SA = datetime.timezone(datetime.timedelta(hours=2))


def at(d, h, m=0):
    return datetime.datetime.combine(d, datetime.time(h, m), tzinfo=SA)


class Command(BaseCommand):
    help = "Load made-up earlier visits and the demo abattoirs' attendance register (safe to run twice; invented databases only)."

    def handle(self, *args, **opts):
        if current_kind() != "invented":
            raise CommandError("refusing: this database is not marked 'invented'. Made-up data goes only into an invented database.")
        with transaction.atomic():
            v, a = self.load()
        self.stdout.write(self.style.SUCCESS(f"visits: {v} earlier visits and {a} attendance lines added."))

    def load(self):
        today = timezone.localdate()
        design = {name.lower(): ab_id for ab_id, name, *_rest in demo.ABATTOIRS}
        abs_ = list(Abattoir.objects.filter(active=True).order_by("code"))
        basis = basis_of(abs_)
        rm_of = {}
        for asg in Assignment.objects.filter(role_id="rm", scope_type="province").select_related("person"):
            rm_of.setdefault(asg.scope_value, asg.person)
        n_v = n_a = 0
        for a in abs_:
            b = basis[a.pk]
            if not b["client"] or b["kind"] == "G":
                continue
            key = design.get(a.name.lower(), a.code)
            if not Visit.objects.filter(abattoir=a, status="submitted").exists():
                R = demo.rng("lv" + key)
                done = today - datetime.timedelta(days=20 + int(R() * 150))
                rm = rm_of.get(a.province)
                by_name = f"{rm.display_name}, Regional manager" if rm else f"Regional manager, {a.province} (demo)"
                answers, notes = {}, {}
                for q in L.QIDS:
                    x = R()
                    answers[q] = "p" if x < 0.15 else "y"
                    if answers[q] == "p":
                        notes[q] = "Partly in place on the day; follow up at the next visit (made-up)."
                pts = sum(1 if v == "y" else 0.5 for v in answers.values()) + 1      # + the on-duty answer (Yes)
                v = Visit.objects.create(abattoir=a, by=rm, by_name=by_name, acting="rm", visit_type="Quarterly visit", status="submitted",
                                         planned_on=done, planned_time="07:30", why="quarterly visit (made-up earlier visit)",
                                         started_at=at(done, 7, 40), done_on=done, submitted_at=at(done, 9, 50), answers=answers,
                                         notes=notes, signed_official_at=at(done, 9, 45), signed_official_by=rm,
                                         signed_manager_at=at(done, 9, 47), score=round(pts / 9 * 100, 2), points=pts, answered=9,
                                         on_duty={"day_text": L.d_nice(done), "gap": 0, "made_up": True}, updated_at=at(done, 9, 50))
                for t, what in ((at(done, 7, 40), "Visit started (Quarterly visit) as regional manager"),
                                (at(done, 9, 45), "Signed by the FSA official"), (at(done, 9, 47), "Signed by the abattoir manager"),
                                (at(done, 9, 50), "Submitted and locked")):
                    VisitEvent.objects.create(visit=v, at=t, who=rm, who_name=by_name + ("" if rm else ""), what=what)
                n_v += 1
            if a.name.lower() not in design:
                continue                     # a practice abattoir: its on-duty card reads the real daily records
            days, d = [], today - datetime.timedelta(days=1)
            while len(days) < 10 and (today - d).days < 60:
                if L.js_dow(d) in b["days"]:
                    days.append(d)
                d -= datetime.timedelta(days=1)
            for des in Designation.objects.filter(abattoir=a, on_site=True, role__in=L.STAFF_ROLES).select_related("person"):
                for day in days:
                    if Attendance.objects.filter(person=des.person, abattoir=a, day=day).exists():
                        continue
                    R = demo.rng("sd" + des.person.login_name + day.isoformat())
                    x = R()
                    status = "leave" if x < 0.03 else "late" if x < 0.10 else "present"
                    Attendance.objects.create(person=des.person, abattoir=a, day=day, status=status,
                                              record_done=status == "leave" or R() >= 0.05)
                    n_a += 1
        return n_v, n_a
