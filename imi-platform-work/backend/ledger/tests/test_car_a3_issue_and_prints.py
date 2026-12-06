"""Batch A part 1, item A3 (design addendum 11 v2.5, 2.3 step 2, 2.3.1, 2.7; brief 12): issue the CAR, the CAR print, the register print.

Louis, 16 Nov 2026 (second sheet, answer 4): the NAME of an FSA staff member on a CAR against him is seen only by the regional manager in
scope and the IMI manager (no VPH role exists in the code: ASSUMPTION); every print meant for outside FSA shows "FSA staff".
Invented data only."""
import base64
import datetime
import uuid

from django.core import mail
from django.db import DatabaseError, IntegrityError

from alerts.models import AlertDelivery
from ledger.models import NcIssue, Notification
from people.models import Assignment, Person

from .helpers import now_sa, raw_sql
from .test_car_a1_raise_details import A1Case, chain_problems

SIG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 200).decode()


class A3Case(A1Case):
    def setUp(self):
        super().setUp()
        self.ho = Person.create_with_user("ho1", "ho1 (invented)", password=None)
        Assignment.objects.create(person=self.ho, role_id="ho", scope_type="national", scope_value="")
        self.due = (now_sa().date() + datetime.timedelta(days=7)).isoformat()

    def car(self, number):
        return next(c for c in self.state()["cars"] if c["car_number"] == number)

    def issue(self, number, who=None, **extra):
        c = self.car(number)
        p = {"nc_id": c["nc_id"], "recipient_type": "abattoir", "signature_png": SIG, "car_hash": c["car_hash"]}
        p.update(extra)
        p = {k: v for k, v in p.items() if v is not None}
        return self.send("nc.issue", p, who=who)[0]

    def print_of(self, number, who, external=False):
        c = self.car(number)                                  # (reads the state as the inspector) before signing in as the viewer
        self.client.force_login(who.user)
        return self.client.get(f"/api/v1/records/{self.rid}/cars/{c['nc_id']}/print" + ("?for=external" if external else ""))

    def register(self, who, q=""):
        self.client.force_login(who.user)
        return self.client.get("/api/v1/cars/register" + q)


class A3IssueTests(A3Case):
    def test_issue_with_recipient_signature_and_shown_fingerprint(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        r = self.issue(n, paper_car_no="P-12 (invented)")
        self.assertEqual(r["outcome"], "accepted", r)
        i = NcIssue.objects.get()
        self.assertEqual((i.recipient_type, i.recipient, i.due_on.isoformat(), i.due_added_at_issue, i.paper_car_no),
                         ("abattoir", self.ab_a.name, self.due, False, "P-12 (invented)"))
        self.assertEqual(self.car(n)["status"], "issued")
        self.assertEqual(chain_problems(self.rid), [])

    def test_issue_with_a_fingerprint_that_does_not_match_is_refused(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        r = self.issue(n, car_hash="0" * 64)
        self.assertEqual(r["reason_code"], "car_out_of_date")
        self.assertEqual(r["car_hash"], self.car(n)["car_hash"])            # the phone is given what the server holds, to show again
        self.assertEqual(NcIssue.objects.count(), 0)

    def test_issue_without_any_due_date_is_refused_a_missing_one_may_be_added(self):
        n = self.raise_nc()["car_number"]                                    # the raise itself is accepted without a due date
        self.assertEqual(self.issue(n)["reason_code"], "due_date_required")
        r = self.issue(n, due_on=self.due)
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertTrue(NcIssue.objects.get().due_added_at_issue)

    def test_a_due_date_set_at_raise_is_never_changed_at_issue(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        other = (now_sa().date() + datetime.timedelta(days=30)).isoformat()
        self.assertEqual(self.issue(n, due_on=other)["reason_code"], "due_date_fixed")
        self.assertEqual(self.issue(n, due_on=self.due)["outcome"], "accepted")

    def test_issue_without_a_recipient_type_or_name_is_refused(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.assertEqual(self.issue(n, recipient_type=None)["reason_code"], "recipient_required")
        self.assertEqual(self.issue(n, recipient_type="supplier")["reason_code"], "recipient_required")
        self.assertEqual(self.issue(n, recipient_type="supplier", recipient="Invented Feed Co")["outcome"], "accepted")
        self.assertEqual(self.issue(n)["reason_code"], "already_issued")

    def test_issue_flows_in_under_may_not_commence_and_after_the_close_without_touching_the_morning(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.decide("may")
        st = self.state()
        self.assertEqual(self.send("morning.close", {"signature_png": SIG, "facts_hash": st["facts_hash"]})[0]["outcome"], "accepted")
        before = self.state()
        self.assertEqual(self.issue(n)["outcome"], "accepted")
        after = self.state()
        self.assertEqual((after["facts_hash"], after["morning_state"], after["out_of_date"]),
                         (before["facts_hash"], before["morning_state"], False))

    def test_issue_under_a_stop(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.decide("not", "Invented (test)")
        self.assertEqual(self.issue(n)["outcome"], "accepted")

    def test_an_inspector_of_another_abattoir_cannot_issue(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        c = self.car(n)
        r = self.send("nc.issue", {"nc_id": c["nc_id"], "recipient_type": "abattoir", "signature_png": SIG, "car_hash": c["car_hash"]},
                      who=self.insp3, dev=self.dev3)[0]
        self.assertEqual(r["reason_code"], "wrong_abattoir")


class A3FsaStaffTests(A3Case):
    def staff_car(self):
        n = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk), recipient="inspector")["car_number"]
        r = self.issue(n, recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk), recipient="inspector")
        self.assertEqual(r["outcome"], "accepted", r)
        return n

    def test_an_fsa_staff_car_prints_internal_and_is_not_handed_to_the_abattoir(self):
        n = self.staff_car()
        p = self.print_of(n, self.rm).json()
        self.assertTrue(p["internal"])
        self.assertEqual(p["internal_text"], "Internal: directed at FSA staff")
        self.assertFalse(p["handover_to_abattoir"])
        a = self.print_of(self.raise_nc(due_on=self.due)["car_number"], self.rm).json()
        self.assertTrue(a["handover_to_abattoir"])
        self.assertIsNone(a["internal_text"])

    def test_the_fsa_staff_user_gets_an_in_app_line_and_no_mail(self):
        deliveries = AlertDelivery.objects.count()
        n = self.staff_car()
        lines = list(Notification.objects.filter(person=self.insp2).values_list("text", flat=True))
        self.assertEqual(len(lines), 1)
        self.assertIn(n, lines[0])
        self.assertEqual(AlertDelivery.objects.count(), deliveries)
        self.assertEqual(len(mail.outbox), 0)

    def test_the_staff_name_is_seen_only_by_the_regional_manager_in_scope_and_the_imi_manager(self):
        n = self.staff_car()
        seen = {who: self.print_of(n, p).json()["lines"][2]["value"] for who, p in
                (("rm", self.rm), ("imi", self.imi), ("arm", self.arm), ("ho", self.ho), ("insp", self.insp1))}
        self.assertIn("insp2 (invented)", seen["rm"])
        self.assertIn("insp2 (invented)", seen["imi"])
        for who in ("arm", "ho", "insp"):
            self.assertEqual(seen[who], "FSA staff: FSA staff", who)
        self.assertEqual(self.print_of(n, self.rm, external=True).json()["lines"][2]["value"], "FSA staff: FSA staff")
        rows = self.register(self.rm, "?for=external").json()["rows"]
        self.assertEqual([r["recipient"] for r in rows], ["FSA staff"])
        self.assertIn("insp2", self.register(self.rm).json()["rows"][0]["recipient"])
        self.assertEqual(self.register(self.ho).json()["rows"][0]["recipient"], "FSA staff")
        self.assertNotIn("insp2", str(self.state()["cars"]))               # the phone's picture shows the type only


class A3PrintTests(A3Case):
    def test_the_car_print_has_16_lines_with_current_wording(self):
        n = self.raise_nc(due_on=self.due, clause="Reg 75 (invented)")["car_number"]
        self.issue(n, recipient_type="supplier", recipient="Invented Feed Co, sales manager")
        p = self.print_of(n, self.rm)
        self.assertEqual(p.status_code, 200)
        p = p.json()
        self.assertEqual([x["no"] for x in p["lines"]], [f"CA{i}" for i in range(1, 17)])
        v = {x["no"]: x["value"] for x in p["lines"]}
        self.assertEqual((v["CA2"], v["CA3"], v["CA6"], v["CA7"]), (n, "supplier: Invented Feed Co, sales manager", self.due, "Major"))
        self.assertEqual(p["regulation_quoted"], "Reg 75 (invented)")

    def test_the_print_never_contains_a_superseded_wording(self):
        """C2, made real by A9 (part 2): after the regional manager's 24-hour wording correction the CAR print and the register print show
        the NEW wording and never the old one (the old wording is history on the managers' ledger view only)."""
        old, new = "Invented finding (test)", "Corrected wording of the finding (A9 test)"
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.issue(n)
        c = self.car(n)
        self.client.force_login(self.rm.user)
        r = self.client.post(f"/api/v1/records/{self.rid}/cars/{c['nc_id']}/correct", {"description": new, "reason": "Typing slip (test)"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        for who in (self.rm, self.ho, self.insp1):
            for external in (False, True):
                with self.subTest(who=who.login_name, external=external):
                    p = self.print_of(n, who, external)
                    self.assertEqual(p.status_code, 200)
                    self.assertEqual({x["no"]: x["value"] for x in p.json()["lines"]}["CA8"], new)
                    self.assertNotIn(old, str(p.json()))
        for who in (self.rm, self.ho):
            reg = self.register(who).json()["rows"]
            self.assertIn(new, str(reg))
            self.assertNotIn(old, str(reg))

    def test_register_n6_is_no_until_closed_and_shows_the_recipient_type(self):
        n = self.raise_nc(due_on=self.due, recipient_type="service_provider", recipient="Invented Pest Control")["car_number"]
        self.issue(n, recipient_type="service_provider", recipient="Invented Pest Control")
        r = self.register(self.rm)
        self.assertEqual(r.status_code, 200)
        row = r.json()["rows"][0]
        self.assertEqual((row["N2"], row["N6"], row["recipient_type"], row["N5"]), (n, "No", "service provider", "Major"))
        self.assertEqual(self.register(self.rm_s).json()["rows"], [])          # another province's RM sees nothing of INV-A

    def test_an_old_non_conformance_without_details_still_prints(self):
        rc = self.receipt()
        raw_sql("INSERT INTO ledger_nonconformance (nc_id, message_id, record_id, car_number, area, category, level, description,"
                " immediate_action, raised_by_id, raised_at) VALUES (gen_random_uuid(), %s, %s, 'OLD-LA-001', 'Lairage', 'c', 'Minor',"
                " 'old (test)', NULL, %s, now())", (rc.pk, self.rid, self.insp1.pk))
        p = self.print_of("OLD-LA-001", self.rm).json()
        self.assertEqual({x["no"]: x["value"] for x in p["lines"]}["CA6"], "due date not set")
        self.assertEqual(self.register(self.rm).json()["rows"][0]["N2"], "OLD-LA-001")


class A3DatabaseTests(A3Case):
    def _raw_issue(self, nc_id, by, due):
        raw_sql("INSERT INTO ledger_ncissue (issue_id, nc_id, record_id, message_id, issued_by_id, recipient_type, recipient, due_on,"
                " due_added_at_issue, paper_car_no, signature_png, shown_hash, content_hash, issued_at)"
                " VALUES (gen_random_uuid(), %s, %s, %s, %s, 'abattoir', 'x', %s, false, '', '\\x00', 'h', 'h', now())",
                (nc_id, self.rid, self.receipt().pk, by.pk, due))

    def test_the_database_holds_the_issue_rules_on_its_own(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        nc_id = self.car(n)["nc_id"]
        nologin = Person.create_with_user("nologin-i", "nologin (invented)", password=None, has_login=False)
        Assignment.objects.create(person=nologin, role_id="inspector", scope_type="abattoir", scope_value="INV-A")
        for who, due in ((nologin, self.due), (self.insp3, self.due), (self.rm, self.due), (self.insp1, "2030-01-01")):
            with self.subTest(who=who.login_name, due=due), self.assertRaises(DatabaseError):
                self._raw_issue(nc_id, who, due)
        self._raw_issue(nc_id, self.insp2, self.due)
        with self.assertRaises(IntegrityError):
            self._raw_issue(nc_id, self.insp2, self.due)                    # one issue per CAR
        for sql in ("UPDATE ledger_ncissue SET recipient = 'y'", "DELETE FROM ledger_ncissue"):
            with self.subTest(sql=sql), self.assertRaises(DatabaseError):
                raw_sql(sql)
        self.assertEqual(chain_problems(self.rid), [])
