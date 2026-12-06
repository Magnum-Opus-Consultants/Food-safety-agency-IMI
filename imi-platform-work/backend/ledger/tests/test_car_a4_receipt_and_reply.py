"""Batch A part 1, item A4 (design addendum 11 v2.5, 2.3 steps 3, 4, 2.3.1, 2.4, 2.7; brief 12): receipt and the recipient's reply.

D1 as generalised by Louis's Q4: the inspector types the recipient's reply, marked "entered by the inspector for the recipient (type)";
"signed on the paper CAR: No" shows "NOT signed by the recipient". A reply that arrives before the issue is attached when the issue
arrives (R-N4). A reply typed by the FSA-staff recipient himself does not count (R5-D1). Invented dates only."""
import datetime

from django.db import DatabaseError

from ledger.models import NcReply
from people.models import Assignment, Person

from .helpers import now_sa, raw_sql
from .test_car_a1_raise_details import chain_problems
from .test_car_a3_issue_and_prints import A3Case

LABEL = {"abattoir": "abattoir", "supplier": "supplier", "service_provider": "service provider", "fsa_staff": "FSA staff"}


class A4Case(A3Case):
    def reply(self, number, who=None, dev=None, **extra):
        c = self.car(number)
        p = {"nc_id": c["nc_id"], "root_cause": "Invented root cause (test)", "corrective_action": "Invented fix (test)",
             "corrected_on": now_sa().date().isoformat(), "corrected_by": "line supervisor", "signed_on_paper": True}
        p.update(extra)
        p = {k: v for k, v in p.items() if v is not None}
        return self.send("nc.reply", p, who=who, dev=dev)[0]

    def raised_and_issued(self, rtype="abattoir", name=None, person=None):
        extra = {"recipient_type": rtype}
        if person is not None:
            extra["recipient_person_id"] = str(person.pk)
        n = self.raise_nc(due_on=self.due, **extra)["car_number"]
        r = self.issue(n, recipient_type=rtype, recipient=name or ("" if rtype == "abattoir" else "Invented recipient (test)"),
                       recipient_person_id=str(person.pk) if person else None)
        self.assertEqual(r["outcome"], "accepted", r)
        return n


class A4ReplyTests(A4Case):
    def test_a_reply_before_the_issue_is_stored_and_attached_when_the_issue_arrives(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        r = self.reply(n)
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertIn("arrived_before_issue", r["flags"])
        self.assertEqual(self.car(n)["status"], "raised")                  # no round yet: it waits with the CAR (N4)
        self.issue(n)
        c = self.car(n)
        self.assertEqual(c["status"], "awaiting_check")        # A5: a Major with a reply waits for the check on site
        self.assertTrue(c["replies"][0]["counts"])
        v = {x["no"]: x["value"] for x in self.print_of(n, self.rm).json()["lines"]}
        self.assertEqual(v["CA10"], "Invented root cause (test)")

    def test_not_signed_on_the_paper_car_shows_on_the_phone_the_print_and_the_register(self):
        n = self.raised_and_issued()
        self.assertEqual(self.reply(n, signed_on_paper=False)["outcome"], "accepted")
        self.assertEqual(self.car(n)["replies"][0]["not_signed"], "NOT signed by the recipient")
        p = self.print_of(n, self.rm).json()
        self.assertIn("NOT signed by the recipient", p["marks"])
        self.assertIn("NOT signed by the recipient", {x["no"]: x["value"] for x in p["lines"]}["CA13"])
        self.assertIn("NOT signed by the recipient", " ".join(self.register(self.rm).json()["rows"][0]["N7"]))

    def test_the_mark_names_the_recipient_type_for_each_of_the_four_types(self):
        for rtype in ("abattoir", "supplier", "service_provider", "fsa_staff"):
            with self.subTest(rtype=rtype):
                n = self.raised_and_issued(rtype, person=self.insp2 if rtype == "fsa_staff" else None)
                self.assertEqual(self.reply(n)["outcome"], "accepted")
                mark = f"entered by the inspector for the recipient ({LABEL[rtype]})"
                self.assertEqual(self.car(n)["replies"][0]["mark"], mark)                    # the phone's view model
                self.assertIn(mark, self.print_of(n, self.rm).json()["marks"])               # the CAR print
                row = next(r for r in self.register(self.rm).json()["rows"] if r["N2"] == n)
                self.assertIn(mark, " ".join(row["N7"]))                                     # register column N7

    def test_the_35_days_late_example(self):
        """Note 11 2.4 (invented dates): due 10 June, corrected 15 July = 20 + 15 = 35 days late."""
        due = datetime.date(2027, 6, 10)
        from ledger.car import days_late
        self.assertEqual(days_late(datetime.date(2027, 7, 15), due), 35)
        self.assertEqual(days_late(datetime.date(2027, 6, 10), due), 0)
        n = self.raise_nc(due_on=due.isoformat(), observed_on="2027-06-03")["car_number"]
        self.issue(n)
        self.reply(n, corrected_on="2027-07-15")
        self.assertIn("corrected 35 days late", self.print_of(n, self.rm).json()["marks"])

    def test_a_reply_typed_by_the_fsa_staff_recipient_himself_is_stored_flagged_and_does_not_count(self):
        n = self.raised_and_issued("fsa_staff", person=self.insp2)
        r = self.reply(n, who=self.insp2, dev=self.dev2)
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertFalse(r["counts"])
        self.assertIn("typed_by_recipient", r["flags"])
        self.assertEqual(self.car(n)["status"], "issued")
        r2 = self.reply(n)                                                      # another inspector types it: counts
        self.assertTrue(r2["counts"])
        self.assertEqual(self.car(n)["status"], "awaiting_check")

    def test_a_reply_date_is_never_refused_only_flagged(self):
        n = self.raised_and_issued()
        r = self.reply(n, corrected_on=(now_sa().date() + datetime.timedelta(days=3)).isoformat())
        self.assertEqual(r["outcome"], "accepted")
        self.assertIn("corrected_in_future", r["flags"])
        r = self.reply(n, corrected_on="2020-01-01")
        self.assertIn("corrected_before_observed", r["flags"])

    def test_root_cause_corrective_action_and_signed_on_paper_are_needed(self):
        n = self.raised_and_issued()
        self.assertEqual(self.reply(n, root_cause="  ")["reason_code"], "reasons_required")
        self.assertEqual(self.reply(n, signed_on_paper="yes")["reason_code"], "malformed")
        self.assertEqual(self.reply(n, round_no=0)["reason_code"], "malformed")

    def test_a_receipt_is_stored(self):
        n = self.raised_and_issued()
        c = self.car(n)
        r = self.send("nc.receipt", {"nc_id": c["nc_id"], "received_by": "abattoir manager", "received_on": now_sa().date().isoformat(),
                                     "signed_on_paper": True})[0]
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(self.car(n)["receipts"][0]["received_by"], "abattoir manager")

    def test_replies_flow_in_after_the_close(self):
        n = self.raised_and_issued()
        self.decide("may")
        from .test_car_a3_issue_and_prints import SIG
        self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})
        self.assertEqual(self.reply(n)["outcome"], "accepted")


class A4DatabaseTests(A4Case):
    def _raw_reply(self, nc_id, by, mode="entered_by_inspector_for_recipient"):
        raw_sql("INSERT INTO ledger_ncreply (reply_id, nc_id, record_id, message_id, entered_by_id, mode, root_cause, corrective_action,"
                " corrected_by, signed_on_paper, round_no, counts, flags, recorded_at) VALUES (gen_random_uuid(), %s, %s, %s, %s, %s,"
                " 'r', 'c', '', true, 1, true, '[]', now())", (nc_id, self.rid, self.receipt().pk, by.pk, mode))

    def test_the_database_holds_the_reply_rules(self):
        n = self.raised_and_issued()
        nc_id = self.car(n)["nc_id"]
        nologin = Person.create_with_user("nologin-r", "nologin (invented)", password=None, has_login=False)
        Assignment.objects.create(person=nologin, role_id="inspector", scope_type="abattoir", scope_value="INV-A")
        for who, mode in ((nologin, "entered_by_inspector_for_recipient"), (self.insp3, "entered_by_inspector_for_recipient"),
                          (self.rm, "entered_by_inspector_for_recipient"), (self.insp1, "recipient_own")):
            with self.subTest(who=who.login_name, mode=mode), self.assertRaises(DatabaseError):
                self._raw_reply(nc_id, who, mode)
        self._raw_reply(nc_id, self.insp2)
        self.send("nc.receipt", {"nc_id": nc_id, "signed_on_paper": False})
        for sql in ("UPDATE ledger_ncreply SET counts = false", "DELETE FROM ledger_ncreply",
                    "UPDATE ledger_ncreceipt SET counts = false", "DELETE FROM ledger_ncreceipt"):
            with self.subTest(sql=sql), self.assertRaises(DatabaseError):
                raw_sql(sql)
        self.assertEqual(NcReply.objects.count(), 1)
        self.assertEqual(chain_problems(self.rid), [])
