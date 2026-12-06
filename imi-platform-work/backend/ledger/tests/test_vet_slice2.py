"""Vet slice 2 (design addendum 08 sections 4.3 to 4.6; R28, R29, R30; Louis 14 Nov 2026 "1-agree" and Q5 "agree").

R28  The inspector's marked entry: mode always 'inspector_for_vet', the vet picked from the abattoir's list, paper signature yes/no;
     an inspector can never write the vet's own decision (program AND database).
R29  The vet's own decision and the vet's confirmation: only a signed-in vet of that abattoir, never the person who made the marked
     entry; the vet's own decision counts, the marked line stays in the history, the inspector is notified, the regional manager is
     alerted when the carcass was already released or disposed of.
R30  Vet lines are never refused by the Production lock, a closed Morning or a closed day.
All people and carcasses are INVENTED."""
import base64
import uuid

from django.db import DatabaseError, transaction

from alerts.models import Alert
from ledger.models import Entry, Notification, VetConfirmation, VetDecision
from people.models import Assignment, Person

from .helpers import person, raw_sql, results, sync
from .test_decisions import MorningCase

SIG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 200).decode()


class VetCase(MorningCase):
    def setUp(self):
        super().setUp()
        self.vet_a = person("vet-a", [("veterinarian", "abattoir", "INV-A")])
        self.vet_a2 = person("vet-a2", [("veterinarian", "abattoir", "INV-A")])
        self.vet_c = person("vet-c", [("veterinarian", "abattoir", "INV-C")])
        self.vet_nl = Person.create_with_user("vet-nl", "Dr No Login (invented)", password=None, has_login=False)
        Assignment.objects.create(person=self.vet_nl, role_id="veterinarian", scope_type="abattoir", scope_value="INV-A")
        self.det = self.detain("Carcass 101 (invented)")

    def detain(self, carcass, slot=1):
        # the Production payload since the Production build (spec 29 Nov 2026); the carcass number stays the detention's carcass for vet.py
        r = self.send("entry.set", {"item_key": "prod.detained", "slot": slot,
                                    "data": {"carcass_no": carcass, "species": "Cattle", "reason": "Lesions, for the vet (test)"}})[0]
        assert r["outcome"] == "accepted", r
        return r["entry_id"]

    def marked(self, vet=None, outcome="passed", paper=True, det=None, who=None, **extra):
        p = {"detention_entry_id": det or self.det, "vet_id": str((vet or self.vet_a).pk), "outcome": outcome, **extra}
        if paper is not None:
            p["paper_signed"] = paper
        return self.send("vet.marked", p, who=who)[0]

    def post(self, who, path, body):
        self.client.logout()
        self.client.force_login(who.user)
        return self.client.post(f"/api/v1/vet/records/{self.rid}/{path}", body, content_type="application/json")

    def decide_own(self, who, outcome="condemned", replaces=None, why="Generalised lesions on re-examination (test)", det=None, sig=SIG, **extra):
        return self.post(who, "decide", {"detention_entry_id": det or self.det, "replaces_decision_id": replaces, "outcome": outcome,
                                         "why": why, "signature_png": sig, "reason": "Tuberculosis suspected (test)", **extra})

    def confirm(self, who, decision_id, sig=SIG):
        return self.post(who, "confirm", {"decision_id": decision_id, "signature_png": sig})

    def vet_view(self):
        self.client.force_login(self.insp1.user)
        st = self.client.get(f"/api/v1/records/{self.rid}/state").json()
        return next(d for d in st["vet_detentions"] if d["entry_id"] == self.det), st


class R28MarkedEntryTests(VetCase):
    def test_the_inspector_enters_the_vets_decision_marked_for_a_vet_who_is_a_user(self):
        r = self.marked()
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(r["mark"], "entered by the inspector for vet-a (invented)")
        self.assertTrue(r["awaiting_vet_confirmation"])
        d, st = self.vet_view()
        self.assertEqual((d["current"]["mode"], d["current"]["mark"], d["current"]["paper_signed"]),
                         ("inspector_for_vet", "entered by the inspector for vet-a (invented)", True))
        self.assertTrue(d["awaiting_vet_confirmation"])
        self.assertEqual(st["vet_awaiting_confirmation"], 1)

    def test_for_a_vet_who_is_not_a_user_the_marked_entry_stands_and_nothing_waits(self):
        r = self.marked(vet=self.vet_nl, paper=False)
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertFalse(r["awaiting_vet_confirmation"])
        d, st = self.vet_view()
        self.assertEqual((d["current"]["vet_is_user"], d["awaiting_vet_confirmation"], st["vet_awaiting_confirmation"]), (False, False, 0))

    def test_an_inspector_can_never_write_the_vets_own_decision(self):
        self.assertEqual(self.marked(mode="vet_own")["reason_code"], "not_a_vet")
        self.assertEqual(VetDecision.objects.count(), 0)

    def test_the_vet_is_picked_from_the_abattoirs_list(self):
        for who in (self.vet_c, self.insp2):                 # a vet of another abattoir; an inspector
            with self.subTest(vet=who.login_name):
                self.assertEqual(self.marked(vet=who)["reason_code"], "not_a_vet")
        p = {"detention_entry_id": self.det, "vet_id": "not-a-uuid", "outcome": "passed", "paper_signed": True}
        self.assertEqual(self.send("vet.marked", p)[0]["reason_code"], "not_a_vet")

    def test_paper_signature_answer_outcome_and_portion_are_required(self):
        self.assertEqual(self.marked(paper=None)["reason_code"], "paper_signed_required")
        self.assertEqual(self.marked(outcome="released")["reason_code"], "bad_answer")
        self.assertEqual(self.marked(outcome="partially_condemned")["reason_code"], "portion_required")
        self.assertEqual(self.marked(outcome="partially_condemned", portion="Left forequarter (test)")["outcome"], "accepted")

    def test_only_a_detained_carcass_of_this_day(self):
        morning = Entry.objects.filter(record_id=self.rid, part="morning").first()
        self.assertEqual(self.marked(det=str(morning.entry_id))["reason_code"], "not_a_detention")
        self.assertEqual(self.marked(det=str(uuid.uuid4()))["reason_code"], "not_a_detention")

    def test_a_vet_cannot_use_the_inspectors_phone_route(self):
        self.client.force_login(self.vet_a.user)
        self.assertEqual(self.client.post("/api/v1/sync", {}, content_type="application/json").status_code, 403)

    def test_the_database_refuses_the_same_on_its_own(self):
        det = Entry.objects.get(pk=self.det)
        rcpt = self.send("ping", {})[1]                       # any receipt number will do: the guards fire first
        from ledger.models import MessageReceipt
        mr = MessageReceipt.objects.get(pk=rcpt["message_id"])
        base = dict(message=mr, record_id=self.rid, detention=det, outcome="passed")
        cases = [
            ("an inspector writes vet_own", dict(mode="vet_own", vet=self.insp1, recorded_by=self.insp1, signature_png=b"x"), "IMI23"),
            ("an inspector writes vet_own for a vet", dict(mode="vet_own", vet=self.vet_a, recorded_by=self.insp1, signature_png=b"x"), "IMI23"),
            ("a vet writes the inspector's mark", dict(mode="inspector_for_vet", vet=self.vet_a, recorded_by=self.vet_a, paper_signed=True), "IMI17"),
            ("a vet not on the list", dict(mode="inspector_for_vet", vet=self.vet_c, recorded_by=self.insp1, paper_signed=True), "IMI23"),
            ("a no-login vet writes vet_own", dict(mode="vet_own", vet=self.vet_nl, recorded_by=self.vet_nl, signature_png=b"x"), "IMI23"),
        ]
        for label, kw, code in cases:
            with self.subTest(label), self.assertRaises(DatabaseError) as cm, transaction.atomic():
                VetDecision.objects.create(**base, **kw)
            self.assertEqual(getattr(cm.exception.__cause__, "sqlstate", None), code, label)


class R29VetTests(VetCase):
    def test_the_named_vet_confirms_the_marked_entry_once(self):
        did = self.marked()["decision_id"]
        r = self.confirm(self.vet_a, did)
        self.assertEqual(r.status_code, 200, r.content)
        d, st = self.vet_view()
        self.assertEqual((d["current"]["confirmed"]["by"], d["awaiting_vet_confirmation"], st["vet_awaiting_confirmation"]),
                         ("vet-a (invented)", False, 0))
        again = self.confirm(self.vet_a, did)
        self.assertEqual((again.status_code, again.json()["reason_code"]), (409, "already_confirmed"))

    def test_only_the_named_vet_confirms(self):
        did = self.marked()["decision_id"]
        r = self.confirm(self.vet_a2, did)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (422, "not_a_vet"))
        self.assertEqual(self.confirm(self.vet_c, did).status_code, 403)          # out of scope: 403, learns nothing
        self.assertEqual(self.confirm(self.insp1, did).status_code, 403)          # an inspector has no vet.confirm

    def test_a_signature_is_required(self):
        did = self.marked()["decision_id"]
        self.assertEqual(self.confirm(self.vet_a, did, sig="data:image/png;base64,AAAA").json()["reason_code"], "signature_required")
        self.assertEqual(self.decide_own(self.vet_a, replaces=did, sig=None).json()["reason_code"], "signature_required")

    def test_the_vets_own_decision_counts_the_marked_line_stays_the_inspector_is_told_and_the_rm_is_alerted(self):
        did = self.marked(outcome="passed")["decision_id"]
        r = self.decide_own(self.vet_a, outcome="condemned", replaces=did)
        self.assertEqual(r.status_code, 200, r.content)
        d, _ = self.vet_view()
        self.assertEqual((d["current"]["mode"], d["current"]["outcome"], d["current"]["replaces"]), ("vet_own", "condemned", did))
        self.assertEqual([h["mode"] for h in d["history"]], ["inspector_for_vet", "vet_own"])          # nothing overwritten
        self.assertEqual(d["history"][0]["outcome"], "passed")
        n = Notification.objects.filter(person=self.insp1).last()
        self.assertIn("vet's own decision", n.text)
        self.assertIn("Condemned", n.text)
        a = Alert.objects.filter(alert_type="vet_overrules_released").get()
        self.assertIn("already released or disposed of", a.summary)
        self.client.force_login(self.rm.user)
        self.assertIn(str(a.alert_id), [x["alert_id"] for x in self.client.get("/api/v1/manager/alerts").json()["alerts"]])

    def test_no_alert_when_the_carcass_was_not_released_or_the_outcome_is_the_same(self):
        did = self.marked(outcome="condemned")["decision_id"]
        self.assertEqual(self.decide_own(self.vet_a, outcome="passed", replaces=did).status_code, 200)       # held back, not disposed
        det2 = self.detain("Carcass 102 (invented)", slot=2)
        did2 = self.marked(outcome="passed", det=det2)["decision_id"]
        self.assertEqual(self.decide_own(self.vet_a, outcome="passed", replaces=did2, det=det2, why="").status_code, 200)
        self.assertEqual(Alert.objects.filter(alert_type="vet_overrules_released").count(), 0)

    def test_a_disposal_already_written_counts_as_disposed_of(self):
        did = self.marked(outcome="condemned", disposal="Rendered (test)")["decision_id"]
        self.assertEqual(self.decide_own(self.vet_a, outcome="partially_condemned", replaces=did, portion="Head (test)").status_code, 200)
        self.assertEqual(Alert.objects.filter(alert_type="vet_overrules_released").count(), 1)

    def test_a_changed_outcome_needs_the_why(self):
        did = self.marked(outcome="passed")["decision_id"]
        self.assertEqual(self.decide_own(self.vet_a, replaces=did, why=" ").json()["reason_code"], "why_required")

    def test_the_vet_must_have_seen_the_decision_that_counts_now(self):
        did = self.marked(outcome="passed")["decision_id"]
        r = self.decide_own(self.vet_a, replaces=None)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "vet_decision_changed"))
        self.assertEqual(self.decide_own(self.vet_a, replaces=did).status_code, 200)
        r2 = self.decide_own(self.vet_a2, replaces=did, outcome="passed")             # a second vet on the old picture
        self.assertEqual((r2.status_code, r2.json()["reason_code"]), (409, "vet_decision_changed"))

    def test_a_vets_own_decision_without_any_marked_entry(self):
        r = self.decide_own(self.vet_a, outcome="condemned", replaces=None, why="")
        self.assertEqual(r.status_code, 200, r.content)
        d, _ = self.vet_view()
        self.assertEqual((d["current"]["mode"], d["awaiting_vet_confirmation"]), ("vet_own", False))

    def test_no_confirmation_once_the_vets_own_decision_counts(self):
        did = self.marked(outcome="passed")["decision_id"]
        self.assertEqual(self.decide_own(self.vet_a2, replaces=did).status_code, 200)
        r = self.confirm(self.vet_a, did)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "vet_decision_changed"))

    def test_never_the_person_who_made_the_marked_entry(self):
        # one person holding both an inspector and a vet assignment at the same abattoir (addendum 4.6)
        both = person("insp-vet", [("inspector", "abattoir", "INV-A"), ("veterinarian", "abattoir", "INV-A")])
        from people.models import Device
        dev = Device.objects.create(person=both, label="phone both", token_hash=uuid.uuid4().hex + uuid.uuid4().hex[:32])
        did = self.send("vet.marked", {"detention_entry_id": self.det, "vet_id": str(both.pk), "outcome": "passed", "paper_signed": True},
                        who=both, dev=dev)[0]["decision_id"]
        r = self.confirm(both, did)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "own_entry"))
        r = self.decide_own(both, replaces=did)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "own_entry"))
        # and the database on its own
        d = VetDecision.objects.get(pk=did)
        from ledger.models import MessageReceipt
        mr = MessageReceipt.objects.get(pk=self.send("ping", {})[1]["message_id"])
        with self.assertRaises(DatabaseError) as cm, transaction.atomic():
            VetConfirmation.objects.create(decision=d, record_id=self.rid, message=mr, confirmed_by=both, signature_png=b"x", content_hash="x")
        self.assertEqual(cm.exception.__cause__.sqlstate, "IMI25")
        with self.assertRaises(DatabaseError) as cm, transaction.atomic():
            VetDecision.objects.create(message=mr, record_id=self.rid, detention_id=self.det, mode="vet_own", vet=both, recorded_by=both,
                                       outcome="condemned", replaces=d, signature_png=b"x")
        self.assertEqual(cm.exception.__cause__.sqlstate, "IMI25")

    def test_a_vet_of_another_abattoir_or_an_inspector_is_refused(self):
        did = self.marked()["decision_id"]
        self.assertEqual(self.decide_own(self.vet_c, replaces=did).status_code, 403)
        self.assertEqual(self.decide_own(self.insp1, replaces=did).status_code, 403)
        self.assertEqual(self.decide_own(self.rm, replaces=did).status_code, 403)

    def test_the_vets_work_list_shows_own_abattoirs_only(self):
        self.marked()
        self.client.force_login(self.vet_a.user)
        mine = self.client.get("/api/v1/vet/detentions").json()["detentions"]
        self.assertEqual([(x["entry_id"], x["waits_for_me"]) for x in mine], [(self.det, True)])
        self.client.force_login(self.vet_a2.user)
        self.assertEqual([x["waits_for_me"] for x in self.client.get("/api/v1/vet/detentions").json()["detentions"]], [False])
        self.client.force_login(self.vet_c.user)
        self.assertEqual(self.client.get("/api/v1/vet/detentions").json()["detentions"], [])
        self.client.force_login(self.insp1.user)
        self.assertEqual(self.client.get("/api/v1/vet/detentions").status_code, 403)

    def test_vet_lines_are_append_only_and_chained(self):
        did = self.marked()["decision_id"]
        self.confirm(self.vet_a, did)
        for sql in ("UPDATE ledger_vetdecision SET outcome = 'condemned'", "DELETE FROM ledger_vetconfirmation"):
            with self.subTest(sql=sql), self.assertRaises(DatabaseError), transaction.atomic():
                raw_sql(sql)
        types = [t for (t,) in raw_sql("SELECT event_type FROM ledger_ledgerevent WHERE record_id = %s ORDER BY chain_seq", (self.rid,))]
        self.assertEqual(types[-2:], ["vet_decision", "vet_confirmation"])
        self.assertEqual(raw_sql("SELECT * FROM imi_verify_chain(%s)", (self.rid,)), [])


class R30AlwaysFlowsInTests(VetCase):
    def test_vet_lines_under_may_not_commence(self):
        self.assertEqual(self.decide("not", "No water (test)")["outcome"], "accepted")
        r = self.send("entry.set", {"item_key": "prod.detained", "slot": 2,
                                    "data": {"carcass_no": "Carcass 103 (invented)", "species": "Cattle", "reason": "Lesions (test)"}})[0]
        self.assertEqual(r["reason_code"], "instruction_active")              # the detention itself is Production capture (R13)
        did = self.marked(outcome="passed")
        self.assertEqual(did["outcome"], "accepted", did)                      # R30: the vet line on an earlier detention flows in
        self.assertEqual(self.decide_own(self.vet_a, replaces=did["decision_id"]).status_code, 200)

    def test_vet_lines_after_the_morning_is_closed(self):
        self.assertEqual(self.decide("may", "")["outcome"], "accepted")
        st = self.state()
        self.assertEqual(self.send("morning.close", {"signature_png": SIG, "facts_hash": st["facts_hash"]})[0]["outcome"], "accepted")
        did = self.marked(outcome="passed")
        self.assertEqual(did["outcome"], "accepted", did)
        self.assertEqual(self.confirm(self.vet_a, did["decision_id"]).status_code, 200)



class VetRouteErrorTests(VetCase):
    def test_only_a_duplicate_is_called_already_confirmed(self):
        """A database refusal other than a duplicate (here a CHECK, 23514) must not be reported as 'already_confirmed'."""
        from unittest import mock

        from django.db import IntegrityError

        class Cause(Exception):
            sqlstate = "23514"
        err = IntegrityError("check violation (test)")
        err.__cause__ = Cause()
        did = self.marked()["decision_id"]
        with mock.patch.object(VetConfirmation.objects, "create", side_effect=err):
            r = self.confirm(self.vet_a, did)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "refused_by_database"))

    def test_the_managers_ledger_shows_the_mark_and_the_vets_own_line(self):
        did = self.marked(outcome="passed")["decision_id"]
        self.decide_own(self.vet_a2, outcome="condemned", replaces=did)
        self.client.force_login(self.rm.user)
        what = [e["what"] for e in self.client.get(f"/api/v1/records/{self.rid}/ledger").json()["events"]]
        self.assertIn("vet decision on detained carcass Carcass 101 (invented): Passed, entered by the inspector for vet-a (invented); "
                      "vet signed the paper certificate: yes", what)
        self.assertIn("vet decision on detained carcass Carcass 101 (invented): Condemned, the vet's own decision (vet-a2 (invented)), "
                      "signed; replaces an earlier line (why: Generalised lesions on re-examination (test))", what)


class C4PartiallyCondemnedTests(VetCase):
    """Louis, 16 Nov 2026 (C4, "All agree"): alert the regional manager when a vet changes 'partially condemned' to 'condemned' after
    the rest of the carcass had already been released. Once, to the regional manager of that abattoir's province only."""

    def rm_alert_ids(self, who):
        self.client.logout()
        self.client.force_login(who.user)
        return [x["alert_id"] for x in self.client.get("/api/v1/manager/alerts").json()["alerts"]]

    def test_partially_condemned_to_condemned_alerts_the_right_regional_manager_once(self):
        did = self.marked(outcome="partially_condemned", portion="Left forequarter (test)")["decision_id"]
        r = self.decide_own(self.vet_a, outcome="condemned", replaces=did)
        self.assertEqual(r.status_code, 200, r.content)
        alerts = list(Alert.objects.filter(alert_type="vet_overrules_released"))
        self.assertEqual(len(alerts), 1)
        a = alerts[0]
        self.assertEqual(a.abattoir_id, self.ab_a.pk)
        self.assertIn(str(a.alert_id), self.rm_alert_ids(self.rm))           # province PN: INV-A's regional manager
        self.assertNotIn(str(a.alert_id), self.rm_alert_ids(self.rm_s))      # province PS: not his abattoir
        self.assertEqual(Alert.objects.filter(alert_type="vet_overrules_released").count(), 1)

    def test_a_vet_decision_with_the_same_outcome_gives_no_alert(self):
        did = self.marked(outcome="partially_condemned", portion="Left forequarter (test)")["decision_id"]
        r = self.decide_own(self.vet_a, outcome="partially_condemned", replaces=did, portion="Left forequarter (test)", why="")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(Alert.objects.filter(alert_type="vet_overrules_released").count(), 0)
