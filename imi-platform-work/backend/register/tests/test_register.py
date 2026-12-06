"""The register app (Louis's office design: Abattoirs, Non-compliances, Reports) on the real server. Invented data only.

Written against the contract (frontend/app/office/OFFICE-BUILD-CONTRACT.md) and Louis's CAR rules (the ledger's): every route names its
permission, scope narrows every list and guards every object, read-only roles never write, industry only its own abattoir.
"""
import io
import datetime
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError, connection, transaction
from django.test import TestCase

from ledger.models import LedgerEvent, Notification
from ledger.tests.helpers import person, raw_sql
from ledger.tests.test_car_a1_raise_details import chain_problems
from ledger.tests.test_car_a8_review_and_close import A8Case
from people.models import Abattoir, Assignment, Person, SlaughterLine
from register import staffing as S
from register.models import AbattoirProfile, IndustryReply

SHARED_KEYS = {"code", "name", "province", "schedule", "species", "client", "registration", "category", "throughput", "legal_band", "lines"}


def profile(ab, **kw):
    d = dict(kind="R", fsa_client=True, registered_capacity=60, average_throughput=44, legal_grade="high", staff_mi=1, staff_me=1,
             operating_days=[1, 2, 3, 4, 5])
    d.update(kw)
    return AbattoirProfile.objects.create(abattoir=ab, **d)


class RegisterRuleTests(TestCase):
    """The design's tierOf and regText (the register's facts). Staffing is not worked out here (one place: designations.staffing)."""

    def test_tiers_follow_the_registered_capacity(self):
        self.assertEqual([S.tier_of("R", n) for n in (20, 21, 150, 151)], ["low", "medium", "medium", "high"])
        self.assertEqual([S.tier_of("P", n) for n in (2000, 2001, 100000, 100001)], ["low", "medium", "medium", "high"])
        self.assertEqual(S.tier_of("G", 40), "none")
        self.assertIsNone(S.tier_of("R", None))
        self.assertEqual(S.reg_text("O", 60), "60 units (120 ostriches)")
        self.assertEqual(S.reg_text("P", 60000), "60 000 birds")


class RegisterRouteTests(A8Case):
    def setUp(self):
        super().setUp()
        self.ind = person("ind1", [("industry", "abattoir", "INV-A")])
        self.ind_c = person("ind3", [("industry", "abattoir", "INV-C")])
        self.neo = person("neo1", [("neo", "national", "")])
        self.vet = person("vet9", [("veterinarian", "abattoir", "INV-A")])
        profile(self.ab_a, registration_no="REG-A (test)")
        profile(self.ab_c, registered_capacity=None)

    def get(self, who, url):
        self.client.force_login(who.user)
        return self.client.get(url)

    def post(self, who, url, body):
        self.client.force_login(who.user)
        return self.client.post(url, body, content_type="application/json")

    # ---- the shared summary and the list ----
    def test_the_shared_route_has_exactly_the_contracts_shape(self):
        r = self.get(self.imi, "/api/v1/office/register/abattoirs")
        self.assertEqual(r.status_code, 200)
        rows = {x["code"]: x for x in r.json()["abattoirs"]}
        self.assertEqual(set(rows), {"INV-A", "INV-C"})
        a = rows["INV-A"]
        self.assertEqual(set(a), SHARED_KEYS)
        self.assertEqual((a["schedule"], a["client"], a["registration"], a["category"], a["legal_band"]), ("8", True, "REG-A (test)", "Red meat", "high"))
        self.assertEqual(a["throughput"], {"registered": 60, "average": 44})
        self.assertEqual(a["lines"][0]["species"], ["Cattle", "Sheep"])
        self.assertEqual(a["species"], ["Cattle", "Sheep"])
        self.assertEqual(rows["INV-C"]["throughput"]["registered"], None)

    def test_scope_narrows_the_register_for_every_role(self):
        for who, want in ((self.imi, {"INV-A", "INV-C"}), (self.neo, {"INV-A", "INV-C"}), (self.rm, {"INV-A"}), (self.peo, {"INV-A"}),
                          (self.ind, {"INV-A"}), (self.ind_c, {"INV-C"}), (self.vet, {"INV-A"})):
            with self.subTest(who=who.login_name):
                r = self.get(who, "/api/v1/office/register/list")
                self.assertEqual(r.status_code, 200)
                self.assertEqual({x["code"] for x in r.json()["abattoirs"]}, want)

    def test_staffing_comes_from_one_place_the_designations_tab(self):
        """The coordinator's rule (30 Nov 2026): the Abattoirs tab shows the People and designations tab's staffing, never its own."""
        mine = {x["code"]: x["staffing"] for x in self.get(self.imi, "/api/v1/office/register/list").json()["abattoirs"]}
        theirs = {x["code"]: x for x in self.get(self.imi, "/api/v1/office/designations/staffing").json()["abattoirs"]}
        self.assertEqual(set(mine), set(theirs))
        for code, s in mine.items():
            with self.subTest(code=code):
                self.assertEqual((s["status"], s["text"], s["short"], s["designated"]),
                                 (theirs[code]["status"], theirs[code]["text"], theirs[code]["gap"], theirs[code]["designated"]))
        before = mine["INV-A"]["status"]
        AbattoirProfile.objects.filter(abattoir=self.ab_a).update(staff_mi=9, staff_me=9)    # the typed list is never the staffing
        self.assertEqual(self.get(self.imi, "/api/v1/office/register/list").json()["abattoirs"][0]["staffing"]["status"], before)
        self.assertTrue(self.get(self.imi, "/api/v1/office/register/abattoirs/INV-C").json()["staffing"]["unset"])

    def test_the_inspector_and_the_caretaker_have_no_register(self):
        care = person("care9", [("caretaker", "national", "")])
        for who in (self.insp1, care):
            self.assertEqual(self.get(who, "/api/v1/office/register/abattoirs").status_code, 403)
        self.client.logout()
        self.assertIn(self.client.get("/api/v1/office/register/abattoirs").status_code, (401, 403))

    def test_one_abattoir_in_and_out_of_scope(self):
        r = self.get(self.rm, "/api/v1/office/register/abattoirs/INV-A")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertIn(d["staffing"]["status"], ("red", "amber", "green"))
        self.assertEqual({p["name"] for p in d["people"]}, {"insp1 (invented)", "insp2 (invented)", "vet9 (invented)"})
        self.assertEqual(d["vet"], "contracted")
        self.assertEqual(len(d["trend"]["days"]), 30)
        self.assertEqual(self.get(self.rm, "/api/v1/office/register/abattoirs/INV-C").status_code, 403)
        self.assertEqual(self.get(self.ind, "/api/v1/office/register/abattoirs/INV-C").status_code, 403)
        self.assertEqual(self.get(self.rm, "/api/v1/office/register/abattoirs/NOPE").status_code, 404)
        c = self.get(self.imi, "/api/v1/office/register/abattoirs/INV-C").json()
        self.assertEqual((c["staffing"]["status"], c["staffing"]["unset"], c["tier"]), ("na", True, None))

    # ---- the abattoir's own answer to a CAR ----
    def issued_car(self, **raise_extra):
        n = self.raise_nc(due_on=self.due, **raise_extra)["car_number"]
        r = self.issue(n, **({"recipient_type": raise_extra["recipient_type"], "recipient": "Supplier X (test)"} if raise_extra.get("recipient_type") else {}))
        self.assertEqual(r["outcome"], "accepted", r)
        return n

    def answer(self, who, number, **body):
        c = self.car(number)
        b = {"root_cause": "Door left open (test)", "corrective_action": "Door alarm repaired (test)", "responsible": "Plant manager",
             "completion_on": datetime.date.today().isoformat()}
        b.update(body)
        return self.post(who, f"/api/v1/office/register/records/{c['record_id']}/cars/{c['nc_id']}/answer", b)

    def test_industry_answers_its_own_car_chained_kept_and_the_inspector_is_told(self):
        n = self.issued_car()
        r = self.answer(self.ind, n)
        self.assertEqual(r.status_code, 200, r.content)
        x = IndustryReply.objects.get()
        self.assertEqual((x.entered_by, x.round_no, x.root_cause), (self.ind, 1, "Door left open (test)"))
        self.assertTrue(LedgerEvent.objects.filter(event_type="industry_reply", ref_id=x.reply_id, record_id=self.rid).exists())
        self.assertEqual(chain_problems(self.rid), [])                       # the day's chain still checks, with the new line in it
        self.assertEqual(x.message.msg_type, "manager.industry_reply")
        self.assertTrue(Notification.objects.filter(person=self.insp1, text__contains=n).exists())
        # it does not count as the recipient's reply (Louis D1: the inspector records it), but every view shows it
        self.assertEqual(self.car(n)["status"], "issued")
        row = next(x for x in self.register(self.rm).json()["rows"] if x["N2"] == n)
        self.assertTrue(row["abattoir_answered"])
        self.assertEqual(row["abattoir_answers"][0]["corrective_action"], "Door alarm repaired (test)")
        self.assertTrue(any("Answer from the abattoir" in c for c in row["N7"]))
        led = self.get(self.rm, f"/api/v1/records/{self.rid}/ledger").json()
        self.assertTrue(any(e["event_type"] == "industry_reply" and "answer from the abattoir" in e["what"] for e in led["events"]))
        self.assertTrue(led["chain_check"]["ok"])
        # the inspector then records the reply the ledger's way; it counts
        self.reply(n)
        self.assertEqual(self.car(n)["status"], "awaiting_check")

    def test_only_industry_of_that_abattoir_may_answer(self):
        n = self.issued_car()
        self.assertEqual(self.answer(self.ind_c, n).status_code, 403)               # another abattoir's industry user
        for who in (self.rm, self.peo, self.neo, self.imi, self.vet, self.insp1):   # no permission at all
            with self.subTest(who=who.login_name):
                self.assertEqual(self.answer(who, n).status_code, 403)
        self.assertEqual(IndustryReply.objects.count(), 0)

    def test_the_answer_is_refused_when_the_car_is_not_the_abattoirs_to_answer(self):
        m = self.raise_nc(due_on=self.due)["car_number"]                              # not issued
        r = self.answer(self.ind, m)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "car_not_issued"))
        s = self.issued_car(recipient_type="supplier")                               # Louis's recipient types: a supplier's CAR
        r = self.answer(self.ind, s)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "not_to_the_abattoir"))
        w = self.issued_car()
        self.assertEqual(self.withdraw(w, self.rm).status_code, 200)
        r = self.answer(self.ind, w)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "car_withdrawn"))
        r = self.answer(self.ind, self.issued_car(), root_cause="  ")
        self.assertEqual((r.status_code, r.json()["reason_code"]), (422, "reasons_required"))
        r = self.answer(self.ind, self.issued_car(), extra="x")
        self.assertEqual(r.status_code, 422)

    def test_a_closed_car_is_not_answered(self):
        n = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.issue(n)
        self.reply(n)
        self.assertEqual(self.review(n, self.rm).status_code, 200)
        r = self.answer(self.ind, n)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "car_closed"))

    def test_the_database_holds_the_answer_rules(self):
        n = self.issued_car()
        c = self.car(n)
        sql = ("INSERT INTO register_industryreply (reply_id, nc_id, record_id, message_id, entered_by_id, root_cause, corrective_action,"
               " responsible, round_no, flags, recorded_at) VALUES (gen_random_uuid(), %s, %s, %s, %s, 'r', 'c', '', 1, '[]', now())")
        with self.assertRaises(DatabaseError):                                     # the regional manager has no nc.industry_reply (IMI31)
            raw_sql(sql, (c["nc_id"], self.rid, self.receipt().pk, self.rm.pk))
        self.assertEqual(self.answer(self.ind, n).status_code, 200)
        with self.assertRaises(DatabaseError), transaction.atomic():               # append-only
            with connection.cursor() as cur:
                cur.execute("UPDATE register_industryreply SET root_cause = 'changed'")
        with self.assertRaises(DatabaseError), transaction.atomic():
            with connection.cursor() as cur:
                cur.execute("DELETE FROM register_industryreply")

    # ---- one CAR for the detail page: what each role may do ----
    def test_car_detail_says_what_each_role_may_do_and_shows_the_history(self):
        n = self.issued_car()
        nc_id = self.car(n)["nc_id"]
        url = f"/api/v1/office/register/cars/{nc_id}"
        rm = self.get(self.rm, url).json()
        self.assertTrue(rm["can"]["review"] and rm["can"]["withdraw"] and rm["can"]["due_change"])
        self.assertFalse(rm["can"]["answer"])
        ind = self.get(self.ind, url).json()
        self.assertTrue(ind["can"]["answer"])
        self.assertFalse(ind["can"]["review"] or ind["can"]["withdraw"] or ind["can"]["due_change"] or ind["can"]["correct"])
        for who in (self.peo, self.neo):
            d = self.get(who, url).json()
            self.assertFalse(any(v for k, v in d["can"].items() if k not in ("print", "outcomes")), who.login_name)
        self.assertEqual(self.get(self.ind_c, url).status_code, 403)
        self.assertEqual(self.get(self.rm_s, url).status_code, 403)
        self.assertEqual(self.get(self.rm, "/api/v1/office/register/cars/not-a-uuid").status_code, 404)
        self.answer(self.ind, n)
        h = self.get(self.rm, url).json()["history"]
        whats = " ".join(x["what"] for x in h)
        self.assertIn("Raised on the phone", whats)
        self.assertIn("Issued to the abattoir", whats)
        self.assertIn("Answer from the abattoir on the website", whats)
        self.assertTrue(all(x["at"] and x["who"] for x in h))

    def test_a_car_to_fsa_staff_is_never_shown_to_industry(self):
        n = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk))["car_number"]
        self.issue(n, recipient_type="fsa_staff", recipient="inspector", recipient_person_id=str(self.insp2.pk))
        url = f"/api/v1/office/register/cars/{self.car(n)['nc_id']}"
        self.assertEqual(self.get(self.ind, url).status_code, 404)
        self.assertEqual(self.get(self.rm, url).status_code, 200)
        self.assertEqual(self.answer(self.ind, n).json()["reason_code"], "not_to_the_abattoir")
        # security review 30 Nov 2026 (M1): the ledger's own register and print hide it from industry too
        nc_id = self.car(n)["nc_id"]
        listed = lambda who: [r for r in self.get(who, "/api/v1/cars/register?older=1").json()["rows"] if str(r.get("nc_id")) == str(nc_id)]
        self.assertEqual(listed(self.ind), [])
        self.assertEqual(len(listed(self.rm)), 1)
        self.assertEqual(self.get(self.ind, f"/api/v1/records/{self.rid}/cars/{nc_id}/print").status_code, 404)
        self.assertEqual(self.get(self.rm, f"/api/v1/records/{self.rid}/cars/{nc_id}/print").status_code, 200)

    # ---- reports ----
    def test_morning_card_and_the_report_files(self):
        self.issued_car()
        m = self.get(self.rm, "/api/v1/office/register/reports/morning?date=" + self.today().isoformat()).json()
        self.assertEqual((m["reported"], m["expected"] >= 0, m["new"]["total"]), (1, True, 1))
        self.assertEqual(self.get(self.rm, "/api/v1/office/register/reports/morning?date=bad").status_code, 400)
        types = {"pdf": "application/pdf", "xlsx": "spreadsheetml", "docx": "wordprocessingml"}
        for rep in ("staff", "nc", "morning"):
            for fmt, ct in types.items():
                with self.subTest(rep=rep, fmt=fmt):
                    r = self.get(self.rm, f"/api/v1/office/register/reports/export?report={rep}&fmt={fmt}")
                    self.assertEqual(r.status_code, 200)
                    self.assertIn(ct, r["Content-Type"])
                    self.assertGreater(len(r.content), 500)
        self.assertEqual(self.get(self.rm, "/api/v1/office/register/reports/export?report=x&fmt=pdf").status_code, 400)
        self.assertEqual(self.get(self.insp1, "/api/v1/office/register/reports/export?report=nc&fmt=pdf").status_code, 403)


class SeedTests(TestCase):
    def test_seed_loads_the_design_abattoirs_twice_safely_and_profiles_the_practice_ones(self):
        Abattoir.objects.create(code="PR-ALPHA", name="Abattoir Alpha (practice, invented)", species_group="red_meat", province="P N", tier="medium")
        out = io.StringIO()
        call_command("seed_register", stdout=out)
        self.assertEqual(Abattoir.objects.filter(code__regex=r"^A\d\d$").count(), 25)
        self.assertTrue(all(a.name.endswith("(demo)") for a in Abattoir.objects.filter(code__regex=r"^A\d\d$")))
        self.assertEqual(AbattoirProfile.objects.count(), 26)
        a11 = AbattoirProfile.objects.get(abattoir__code="A11")
        self.assertEqual((a11.extra_role, a11.extra_n, a11.registered_capacity), ("ME", 1, 150))
        self.assertEqual(Abattoir.objects.get(code="A03").species_group, "poultry")
        self.assertEqual(list(SlaughterLine.objects.filter(abattoir__code="A03").order_by("line_no").values_list("name", flat=True)), ["Line 1", "Line 2"])
        n_lines = SlaughterLine.objects.count()
        call_command("seed_register", stdout=io.StringIO())
        self.assertEqual((Abattoir.objects.count(), AbattoirProfile.objects.count(), SlaughterLine.objects.count()), (26, 26, n_lines))

    def test_seed_refuses_a_database_not_marked_invented(self):
        with mock.patch("register.management.commands.seed_register.current_kind", return_value="real"):
            with self.assertRaises(CommandError):
                call_command("seed_register", stdout=io.StringIO())
        with mock.patch("register.management.commands.seed_register.current_kind", return_value=None):
            with self.assertRaises(CommandError):
                call_command("seed_register", stdout=io.StringIO())
        self.assertEqual(Abattoir.objects.count(), 0)


class IndustryScopeRule(TestCase):
    """Security review 30 Nov 2026 (H1): an industry (abattoir company) account is given for ONE abattoir, never national."""

    def test_industry_is_given_at_abattoir_level_only(self):
        from people.accounts import ROLE_SCOPES, Refused, check_role_and_place
        self.assertEqual(ROLE_SCOPES["industry"], {"abattoir"})
        with self.assertRaises(Refused):
            check_role_and_place(None, "industry", "national", "")
