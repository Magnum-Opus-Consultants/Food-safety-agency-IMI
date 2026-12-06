"""Batch A part 2, item A3b (design addendum 11 v2.6, section 3.1; addendum 10 3.2): the C015 print. Stated test: "Print shows V-002 and
blank contact lines". Also: filled from what the record holds, the inspector and the managers in scope may print it, an outsider may
not, and a day without a suspected or confirmed notifiable disease has no C015. Invented data only."""
from .helpers import now_sa
from .test_disease_steps import DiseaseCase


class C015PrintTests(DiseaseCase):
    def c015(self, who=None):
        self.client.force_login((who or self.insp1).user)
        return self.client.get(f"/api/v1/records/{self.rid}/c015")

    def test_print_shows_v_002_and_blank_contact_lines(self):
        self.raise_disease("suspected")
        r = self.c015()
        self.assertEqual(r.status_code, 200, r.content)
        p = r.json()
        self.assertEqual((p["document_no"], p["revision_no"]), ("OPS-MSA-RM-C015", "V-002"))
        self.assertEqual(p["layout"], "OPS-MSA-RM-C015 V-002")
        self.assertEqual([x["label"] for x in p["reporter"]["lines"]], ["Name and Surname", "Contact Number", "Province", "Fax Number"])
        self.assertEqual([x["label"] for x in p["owner"]["lines"]], ["Abattoir owner", "Contact Number", "Address", "Fax Number",
                                                                     "Farm of origin/owner", "Contact Number", "Address", "Fax Number"])
        for line in p["reporter"]["lines"] + p["owner"]["lines"]:
            with self.subTest(line=line["label"]):
                self.assertEqual((line["value"], line["blank"]), ("", True))
        top = {x["label"]: x for x in p["top"]}
        self.assertEqual(top["Notification Date"]["value"], "")                 # not settled by the design: handwritten
        self.assertEqual(p["signature"]["value"], "")
        self.client.force_login(self.rm.user)
        row = next(x for x in self.client.get("/api/v1/manager/today").json()["records"] if x["record_id"] == self.rid)
        self.assertTrue(row["disease_raised"])                                   # the manager page offers the C015 print
        txt = r.content.decode()
        for private in (self.insp1.display_name, self.rm.display_name):
            self.assertNotIn(private, txt)                                         # no person's name or number is printed

    def test_the_print_is_filled_from_the_record(self):
        self.raise_disease("confirmed")
        t = now_sa().replace(second=0, microsecond=0)
        self.assertEqual(self.notify(step="rm_phoned", notified_at=t.isoformat())["outcome"], "accepted")
        self.assertEqual(self.notify(step="state_vet", notified=True, notified_at=t.isoformat(), how="email")["outcome"], "accepted")
        self.assertEqual(self.report_cases(species="Cattle", lot="Lot 7 (invented)", batch_size=20, cases=3, deaths=1, destroyed=0, slaughtered=2,
                                           clinical_signs="Nodules on the skin (invented)", action_taken="Lot detained (invented)")["outcome"], "accepted")
        p = self.c015().json()
        top = {x["label"]: x["value"] for x in p["top"]}
        self.assertEqual(top["Abattoir"], self.ab_a.name)
        self.assertEqual(top["Disease"], "Lumpy Skin Disease (confirmed)")
        self.assertEqual(top["Specie"], "Cattle")
        self.assertEqual(p["outbreak"]["columns"], ["Specie", "Batch No", "Batch Size", "Cases", "Deaths", "Destroyed", "Slaughtered"])
        self.assertEqual(p["outbreak"]["rows"], [["Cattle", "Lot 7 (invented)", "20", "3", "1", "0", "2"]])
        self.assertEqual(p["clinical"]["value"], "Nodules on the skin (invented)")
        self.assertEqual(p["action"]["value"], "Lot detained (invented)")
        hm = f"{t.date().isoformat()} {t.strftime('%H:%M')}"
        self.assertEqual([(n["label"], n["value"], n["time"]) for n in p["notified"]],
                         [("AFS regional manager notified", "Yes", hm), ("State veterinarian/office notified", "Yes (email)", hm)])

    def test_no_c015_without_a_suspected_or_confirmed_disease(self):
        r = self.c015()
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "no_disease_reported"))

    def test_who_may_print_it(self):
        self.raise_disease("suspected")
        for who, ok in ((self.insp1, True), (self.rm, True), (self.imi, True), (self.insp3, False), (self.rm_s, False)):
            with self.subTest(who=who.login_name):
                code = self.c015(who).status_code
                self.assertEqual(code == 200, ok, code)
                if not ok:
                    self.assertIn(code, (403, 404))
        self.client.logout()
        self.assertIn(self.client.get(f"/api/v1/records/{self.rid}/c015").status_code, (401, 403))
