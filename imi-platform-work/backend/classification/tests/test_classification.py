"""Classification and APS tab (Louis's office design, More > Classification and APS): the month's returns, the design's check
(A + AB + B + C = cattle slaughtered), who may read, see the classifier's evaluation and enter, the scope, changes with a reason, and the
database's own guard. Made-up abattoirs and people only."""
import datetime
from io import StringIO

from django.core.management import CommandError, call_command
from django.db import DatabaseError, IntegrityError, transaction
from django.test import TestCase

from classification.models import ApsReturn, ClassificationReturn
from classification.views import daily_records_cattle
from has.tests.test_has import person
from people.models import Abattoir, SlaughterLine

OCT = "2026-10"


class ClsCase(TestCase):
    def setUp(self):
        self.red = Abattoir.objects.create(code="INV-CA", name="CA (invented)", species_group="red_meat", province="PN", tier="medium")
        self.pig = Abattoir.objects.create(code="INV-CB", name="CB pigs (invented)", species_group="red_meat", province="PN", tier="medium")
        SlaughterLine.objects.create(abattoir=self.pig, name="Line 1", species=["Pigs (porkers)"])
        self.pou = Abattoir.objects.create(code="INV-CP", name="CP (invented)", species_group="poultry", province="PN", tier="high")
        self.south = Abattoir.objects.create(code="INV-CS", name="CS (invented)", species_group="red_meat", province="PS", tier="low")
        self.ho = person("ho-c", [("ho", "national", "")])
        self.imi = person("imi-c", [("imi_manager", "national", "")])
        self.ceo = person("ceo-c", [("ceo", "national", "")])
        self.rm = person("rm-c", [("rm", "province", "PN")])
        self.arm = person("arm-c", [("arm", "province", "PN")])
        self.rm_s = person("rm-cs", [("rm", "province", "PS")])
        self.peo = person("peo-c", [("peo", "province", "PN")])
        self.neo = person("neo-c", [("neo", "national", "")])
        self.ind = person("ind-c", [("industry", "abattoir", "INV-CA")])
        self.vet = person("vet-c", [("veterinarian", "abattoir", "INV-CA")])
        self.insp = person("insp-c", [("inspector", "abattoir", "INV-CA")])

    def cls(self, who, ab=None, month=OCT, n=100, a=55, ab_=15, b=15, c=15, classifier="Classifier (invented)", **extra):
        self.client.force_login(who.user)
        body = {"abattoir_code": (ab or self.red).code, "month": month, "slaughtered": n, "a": a, "ab": ab_, "b": b, "c": c,
                "classifier": classifier, **extra}
        return self.client.post("/api/v1/office/classification/returns/new", body, content_type="application/json")

    def aps(self, who, ab=None, month=OCT, q=1, br=2, lab=0, signed=True, **extra):
        self.client.force_login(who.user)
        body = {"abattoir_code": (ab or self.pou).code, "month": month, "quality": q, "brine": br, "labelling": lab,
                "check_sheet_signed": signed, **extra}
        return self.client.post("/api/v1/office/classification/aps/new", body, content_type="application/json")

    def overview(self, who, month=OCT):
        self.client.force_login(who.user)
        return self.client.get(f"/api/v1/office/classification/overview?month={month}")


class EnterTests(ClsCase):
    def test_a_return_must_add_up(self):
        r = self.cls(self.rm, n=101)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (422, "classes_do_not_add_up"))
        r = self.cls(self.rm, evaluation_due="2027-01")
        self.assertEqual(r.status_code, 201, r.content)
        ret = r.json()["return"]
        self.assertEqual((ret["slaughtered"], ret["a"], ret["ab"], ret["b"], ret["c"], ret["evaluation_due"]), (100, 55, 15, 15, 15, "2027-01"))
        with self.assertRaises(IntegrityError), transaction.atomic():      # the database holds the check too
            ClassificationReturn.objects.create(abattoir=self.south, month=datetime.date(2026, 10, 1), slaughtered=10, class_a=1, class_ab=1,
                                                class_b=1, class_c=1, entered_note="test")

    def test_who_may_enter(self):
        for i, who in enumerate([self.ho, self.imi, self.rm, self.arm]):
            self.assertEqual(self.cls(who, month=f"2026-0{i + 1}").status_code, 201, who.login_name)
            self.assertEqual(self.aps(who, month=f"2026-0{i + 1}").status_code, 201, who.login_name)
        for who in [self.ceo, self.peo, self.neo, self.ind, self.vet, self.insp]:
            self.assertEqual(self.cls(who).status_code, 403, who.login_name)
            self.assertEqual(self.aps(who).status_code, 403, who.login_name)
        self.assertEqual(self.cls(self.rm_s).status_code, 403)
        self.assertEqual(self.cls(self.rm, ab=self.south).status_code, 403)

    def test_refusals(self):
        def code(r):
            return r.status_code, r.json().get("reason_code")
        this = datetime.date.today().replace(day=1)
        nxt = (this + datetime.timedelta(days=32)).strftime("%Y-%m")
        self.assertEqual(code(self.cls(self.rm, month=nxt)), (422, "bad_month"))
        self.assertEqual(code(self.cls(self.rm, month="2014-12")), (422, "bad_month"))
        self.assertEqual(code(self.cls(self.rm, month="10-2026")), (422, "bad_month"))
        self.assertEqual(code(self.cls(self.rm, ab=self.pou)), (422, "wrong_species"))
        self.assertEqual(code(self.aps(self.rm, ab=self.red)), (422, "wrong_species"))
        self.assertEqual(code(self.cls(self.rm, a=-1, c=71)), (422, "bad_number"))
        self.assertEqual(code(self.cls(self.rm, n="100")), (422, "bad_number"))
        self.assertEqual(code(self.cls(self.rm, classifier="", evaluation_due="2027-01")), (422, "malformed"))   # no FSA classifier
        self.assertEqual(code(self.aps(self.rm, signed="yes")), (422, "malformed"))
        self.assertEqual(code(self.cls(self.rm, extra=1)), (422, "malformed"))
        self.assertEqual(self.cls(self.rm, abattoir_code="NOPE").status_code, 404)
        self.assertEqual(ClassificationReturn.objects.count() + ApsReturn.objects.count(), 0)

    def test_a_change_is_a_new_return_with_a_reason(self):
        first = self.cls(self.rm).json()["return"]
        self.assertEqual(self.cls(self.rm).json()["reason_code"], "already_entered")
        self.assertEqual(self.cls(self.rm, a=53, ab_=17, replaces=first["return_id"]).json()["reason_code"], "reason_required")
        r = self.cls(self.rm, a=53, ab_=17, replaces=first["return_id"], reason="Classifier's query (test)")
        self.assertEqual(r.status_code, 201, r.content)
        second = r.json()["return"]
        stale = self.cls(self.rm, replaces=first["return_id"], reason="stale (test)")
        self.assertEqual((stale.status_code, stale.json()["reason_code"]), (409, "changed_meanwhile"))
        row = {x["code"]: x for x in self.overview(self.peo).json()["classification"]["rows"]}["INV-CA"]
        self.assertEqual((row["current"]["return_id"], row["current"]["a"], row["current"]["change_reason"]), (second["return_id"], 53, "Classifier's query (test)"))
        self.assertEqual([h["return_id"] for h in row["history"]], [first["return_id"]])
        a1 = self.aps(self.rm).json()["return"]
        r = self.aps(self.rm, q=0, signed=False, replaces=a1["return_id"], reason="Recount (test)")
        self.assertEqual((r.status_code, r.json()["return"]["check_sheet_signed"]), (201, False))


class ReadTests(ClsCase):
    def test_scope_and_the_evaluation_column(self):
        self.cls(self.ho, evaluation_due="2027-01")
        self.cls(self.ho, ab=self.south, classifier="")
        self.aps(self.ho)
        want = {self.ho: ({"INV-CA", "INV-CB", "INV-CS"}, {"INV-CP"}, True), self.ceo: ({"INV-CA", "INV-CB", "INV-CS"}, {"INV-CP"}, True),
                self.neo: ({"INV-CA", "INV-CB", "INV-CS"}, {"INV-CP"}, False), self.rm: ({"INV-CA", "INV-CB"}, {"INV-CP"}, True),
                self.arm: ({"INV-CA", "INV-CB"}, {"INV-CP"}, True), self.peo: ({"INV-CA", "INV-CB"}, {"INV-CP"}, False),
                self.rm_s: ({"INV-CS"}, set(), True), self.ind: ({"INV-CA"}, set(), False), self.vet: ({"INV-CA"}, set(), False)}
        for who, (red, pou, ev) in want.items():
            with self.subTest(who=who.login_name):
                d = self.overview(who).json()
                self.assertEqual({x["code"] for x in d["classification"]["rows"]}, red)
                self.assertEqual({x["code"] for x in d["aps"]["rows"]}, pou)
                self.assertEqual(d["show_evaluations"], ev)
                ca = [x for x in d["classification"]["rows"] if x["code"] == "INV-CA"]
                if ca:
                    self.assertEqual("evaluation_due" in ca[0]["current"], ev)          # FSA internal: not even in the answer
        self.client.force_login(self.insp.user)
        self.assertEqual(self.client.get("/api/v1/office/classification/overview").status_code, 403)

    def test_the_month_and_the_cattle_flag(self):
        self.cls(self.rm, month="2026-09")
        d = self.overview(self.rm, month="2026-09").json()
        self.assertEqual((d["month"], d["month_label"]), ("2026-09", "September 2026"))
        rows = {x["code"]: x for x in d["classification"]["rows"]}
        self.assertEqual((rows["INV-CA"]["has_cattle"], rows["INV-CB"]["has_cattle"]), (True, False))   # a pig abattoir: no cattle return
        self.assertIsNone(rows["INV-CA"]["daily_records_cattle"])
        self.client.force_login(self.rm.user)
        self.assertEqual(self.client.get("/api/v1/office/classification/overview").json()["month"], "2026-09")   # newest month on file
        self.assertEqual(self.client.get("/api/v1/office/classification/overview?month=2030-01").status_code, 422)
        self.assertEqual((d["can_enter"], self.overview(self.peo).json()["can_enter"]), (True, False))
        self.assertIsNone(daily_records_cattle(self.red, datetime.date(2026, 9, 1)))


class GuardTests(ClsCase):
    def test_the_database_refuses_changes_and_deletions(self):
        self.cls(self.rm)
        self.aps(self.rm)
        for stmt in (lambda: ClassificationReturn.objects.update(class_a=56, class_ab=14),
                     lambda: ClassificationReturn.objects.all().delete(),
                     lambda: ApsReturn.objects.update(quality_deviations=9),
                     lambda: ApsReturn.objects.all().delete()):
            with self.subTest(stmt=stmt), self.assertRaises(DatabaseError), transaction.atomic():
                stmt()
        with self.assertRaises(IntegrityError), transaction.atomic():      # one first return per abattoir and month
            ApsReturn.objects.create(abattoir=self.pou, month=datetime.date(2026, 10, 1), quality_deviations=0, brine_deviations=0,
                                     labelling_deviations=0, check_sheet_signed=True, entered_note="test")


class SeedTests(TestCase):
    def test_seed_is_safe_twice_and_refuses_a_real_database(self):
        Abattoir.objects.create(code="A01", name="Kestrel Red Meat (demo)", species_group="red_meat", province="Gauteng", tier="high")
        Abattoir.objects.create(code="A03", name="Hadeda Poultry (demo)", species_group="poultry", province="Gauteng", tier="medium")
        call_command("seed_classification", stdout=StringIO())
        n = (ClassificationReturn.objects.count(), ApsReturn.objects.count())
        self.assertEqual(n, (3, 2))                                     # Sep and Oct, one Oct change; APS Sep and Oct
        oct_ = ClassificationReturn.objects.filter(abattoir__code="A01", month=datetime.date(2026, 10, 1), replaced_by__isnull=True).get()
        self.assertEqual(oct_.classifier[-6:], "(demo)")                # the design's A01 has an FSA classifier
        aps = ApsReturn.objects.get(abattoir__code="A03", month=datetime.date(2026, 10, 1))
        from has.demo import design_rng
        R = design_rng("apsA03")                                        # the design's own made-up APS values for A03
        self.assertEqual((aps.quality_deviations, aps.brine_deviations, aps.labelling_deviations, aps.check_sheet_signed),
                         (int(R() * 4), int(R() * 3), int(R() * 3), R() < 0.8))
        call_command("seed_classification", stdout=StringIO())
        self.assertEqual((ClassificationReturn.objects.count(), ApsReturn.objects.count()), n)
        from people.tests.kinds import mark_database
        mark_database("real")
        with self.assertRaises(CommandError):
            call_command("seed_classification", stdout=StringIO())
