"""python manage.py seed_designations: load the office design's MADE-UP people and designations (Louis's own demo data, every name
"(demo)"), the vets' weekly hours and the made-up province contacts (example.invalid addresses). The Department extras and the PEO
determination for game are the register's (python manage.py seed_register). Safe to run twice: nothing that exists is changed. Refuses a database not marked 'invented'.

It works with whatever abattoirs exist: the design's demo abattoirs (added by the register app's seed) are found by name or code; for
any other abattoir (the practice ones) the people already assigned there as inspector or vet get a designation record.
No ID numbers, pay or home details. The private personnel register files are never read."""
import datetime

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from people.dbkind import current_kind
from people.models import Abattoir, Assignment, Person
from designations import demo
from designations.models import Designation, DesignationDocument, DesignationEvent, ProvinceContact, VetHours
from designations.staffing import GUIDELINE, ROLE_NAME
from designations.views import DOCS, demo_name

SA = datetime.timezone(datetime.timedelta(hours=2))
HO = "FSA head office (demo)"


def at(d, hour=9):
    return datetime.datetime.combine(d, datetime.time(hour, 0), tzinfo=SA)


def find_abattoir(ab_id, name):
    return (Abattoir.objects.filter(name__iexact=name).first()
            or Abattoir.objects.filter(Q(code__iexact=ab_id) | Q(code__iendswith="-" + ab_id)).first())


def ensure_person(login, display, role=None, code=None):
    p = Person.objects.filter(login_name__iexact=login).first()
    made = p is None
    if made:
        p = Person.create_with_user(login, display, password=None, is_invented=True, has_login=False)
    if role and code:
        Assignment.objects.get_or_create(person=p, role_id=role, scope_type="abattoir", scope_value=code)
    return p, made


def contact_name(prov):
    return f"Designations officer, {prov} (demo)"


def contact_email(prov):
    return f"designations.{demo.SLUG.get(prov, 'office')}@example.invalid"


def vet_required(kind, reg, days):
    if kind == "G":
        return 0
    band = next(b for b in GUIDELINE["poultry" if kind == "P" else "redmeat"] if reg <= b["max"])
    return -band["vh"] * len(days) if band["vh"] < 0 else band["vh"]


class Command(BaseCommand):
    help = "Load the office design's made-up people and designations (safe to run twice; invented databases only)."

    def handle(self, *args, **opts):
        if current_kind() != "invented":
            raise CommandError("refusing: this database is not marked 'invented'. Made-up data goes only into an invented database.")
        with transaction.atomic():
            n = self.load()
        self.stdout.write(self.style.SUCCESS(
            f"designations: {n['people']} new people, {n['designations']} new designation records, {n['hours']} vet hour lines, "
            f"{n['abattoirs']} design abattoirs found, {n['practice']} other abattoirs linked."))

    def designation(self, n, person, ab, role, **kw):
        d = Designation.objects.filter(person=person, abattoir=ab, role=role).first()
        if d is not None:
            return d, False
        d = Designation.objects.create(person=person, abattoir=ab, role=role, **kw)
        n["designations"] += 1
        return d, True

    def designated(self, d, ref, date, prov, kind, pid=None):
        """Fill a designated record as the design's made-up register has it: everything on file, both history lines."""
        sub = demo.submitted_before(pid, date) if pid else date - datetime.timedelta(days=21)
        docs = DOCS["VET" if kind == "VET" else "INS"]
        for item, _sure in docs:
            DesignationDocument.objects.get_or_create(designation=d, item=item, defaults={"file_name": demo_name(item), "added_at": at(sub, 8)})
        to = f"{contact_name(prov)} <{contact_email(prov)}>"
        subject = f"Designation application: {d.person.display_name} ({'Senior meat inspector' if d.senior else ROLE_NAME[d.role]}), {d.abattoir.name}, {prov}"
        d.status, d.reference, d.letter_date = "designated", ref, date
        d.designated_by, d.certificate = f"PEO {prov} (demo)", f"Designation certificate {ref}.pdf (demo)"
        d.submitted_on, d.submitted_to = sub, contact_name(prov)
        d.mail = {"on": f"{sub.day} {sub.strftime('%b %Y')}", "to": to, "subject": subject, "files": [demo_name(i) for i, _ in docs]}
        d.save()
        DesignationEvent.objects.create(designation=d, at=at(sub), who_name=HO, what=f"Application submitted and mailed to {to}")
        DesignationEvent.objects.create(designation=d, at=at(date, 10), who_name=f"PEO {prov}",
                                        what=f"Designation received, reference {ref}; certificate filed")

    def load(self):
        n = {"people": 0, "designations": 0, "hours": 0, "abattoirs": 0, "practice": 0}
        found = {}
        for ab_id, name, prov, kind, reg, client, staff, days in demo.ABATTOIRS:
            a = find_abattoir(ab_id, name)
            if a is not None:
                found[ab_id] = (a, prov, kind, reg, client, days or [1, 2, 3, 4, 5])
        n["abattoirs"] = len(found)

        # the design's people (buildPeople), in the design's order; the first two awaiting become the design's two examples
        awaiting_seen = 0
        for p in demo.people():
            if p["ab"] not in found:
                continue
            a, prov, kind, reg, _client, _days = found[p["ab"]]
            login = f"demo-{p['id'].lower()}"
            person, made = ensure_person(login, p["name"], None if p["role"] == "CL" else "inspector", a.code)
            n["people"] += made
            contract, competency = demo.register_extras(p["id"], p["ab"], False)
            if p["role"] == "CL":
                self.designation(n, person, a, "CL", status="not_applicable")
                continue
            d, new = self.designation(n, person, a, p["role"], senior=p["senior"], competency_checked=competency)
            if not new:
                if not p["designated"]:
                    awaiting_seen += 1
                continue
            if p["designated"]:
                self.designated(d, p["ref"], p["date"], prov, p["role"], pid=p["id"])
                continue
            awaiting_seen += 1
            if awaiting_seen == 1:          # one pack half done
                for item, _s in DOCS["INS"][:3]:
                    DesignationDocument.objects.create(designation=d, item=item, file_name=demo_name(item))
                d.status = "pack_incomplete"
                d.save(update_fields=["status"])
                DesignationEvent.objects.create(designation=d, who_name=HO, what="Documents attached (3 of 6)")
            elif awaiting_seen == 2:        # one already sent, on 28 Oct 2026
                sent = datetime.date(2026, 10, 28)
                for item, _s in DOCS["INS"]:
                    DesignationDocument.objects.create(designation=d, item=item, file_name=demo_name(item), added_at=at(sent, 8))
                to = f"{contact_name(prov)} <{contact_email(prov)}>"
                d.status, d.submitted_on, d.submitted_to = "submitted", sent, contact_name(prov)
                d.mail = {"on": "28 Oct 2026", "to": to, "files": [demo_name(i) for i, _ in DOCS["INS"]],
                          "subject": f"Designation application: {p['name']} ({ROLE_NAME[p['role']]}), {a.name}, {prov}"}
                d.save()
                DesignationEvent.objects.create(designation=d, at=at(sent), who_name=HO, what=f"Application submitted and mailed to {to}")

        # the vets (contracted; one vet covers several abattoirs), their weekly hours, and the two vets awaiting designation
        monday = timezone.localdate() - datetime.timedelta(days=timezone.localdate().weekday())
        weeks = [monday - datetime.timedelta(days=7 * k) for k in range(1, 5)]
        for vi, (vname, abs_) in enumerate(demo.VET_MAP):
            for ab_id in abs_:
                if ab_id not in found:
                    continue
                a, prov, kind, reg, _client, days = found[ab_id]
                person, made = ensure_person(f"demo-vet{vi + 1:02d}", vname, "veterinarian", a.code)
                n["people"] += made
                contract, competency = demo.register_extras(f"VET{vi + 1:02d}{ab_id}", ab_id, True)
                d, new = self.designation(n, person, a, "VET", vet_contract_version=contract, competency_checked=competency)
                if new:
                    self.designated(d, f"DEMO-VET-{vi + 1:02d}", datetime.date(2026, 2, 3), prov, "VET", pid=f"VET{vi + 1:02d}{ab_id}")
                req = vet_required(kind, reg, days)
                R = demo.rng("v" + ab_id)
                delivered = max(0, demo.js_round(req * (0.6 + R() * 0.55) * 2) / 2) if req else 0
                for w in weeks:
                    _h, made_h = VetHours.objects.get_or_create(person=person, abattoir=a, week_of=w, defaults={"hours": delivered})
                    n["hours"] += made_h
        for i, (ab_id, vname) in enumerate(demo.NEW_VETS):
            if ab_id in found:
                a = found[ab_id][0]
                person, made = ensure_person(f"demo-vet{8 + i:02d}", vname, "veterinarian", a.code)
                n["people"] += made
                self.designation(n, person, a, "VET")

        # the made-up province contacts (the Department extras and the PEO determination are the register's: seed_register)
        for prov in demo.SLUG:
            ProvinceContact.objects.get_or_create(province=prov, defaults={"name": contact_name(prov), "email": contact_email(prov)})

        # every other abattoir (the practice ones): the people assigned there now get a designation record
        others = Abattoir.objects.exclude(pk__in=[v[0].pk for v in found.values()]).order_by("code")
        today = timezone.localdate()
        k = 0
        for a in others:
            linked = False
            asgs = (Assignment.objects.filter(scope_type="abattoir", scope_value=a.code, role_id__in=["inspector", "veterinarian"],
                                              person__active=True).exclude(valid_to__lt=today).select_related("person")
                    .order_by("role_id", "person__display_name"))
            first_inspector = True
            managers = set(Assignment.objects.filter(role_id__in=["ho", "imi_manager", "ceo", "rm", "arm"]).values_list("person_id", flat=True))
            for asg in asgs:
                if asg.person_id in managers or Designation.objects.filter(person=asg.person, abattoir=a).exists():
                    continue            # a manager who also holds a test inspector role is not a placed inspector
                k += 1
                linked = True
                if asg.role_id == "veterinarian":
                    d, _ = self.designation(n, asg.person, a, "VET", vet_contract_version="V-004", competency_checked="Yes, 2026 (demo)")
                    self.designated(d, f"DEMO-VET-P{k:02d}", datetime.date(2026, 3, 2), a.province, "VET")
                elif first_inspector:
                    first_inspector = False
                    d, _ = self.designation(n, asg.person, a, "MI", competency_checked="Yes, 2026 (demo)")
                    self.designated(d, f"DEMO-DES-P{k:02d}MI", datetime.date(2026, 3, 2), a.province, "MI")
                else:
                    self.designation(n, asg.person, a, "PME" if a.species_group == "poultry" else "ME", competency_checked="Due")
            n["practice"] += linked
        return n
