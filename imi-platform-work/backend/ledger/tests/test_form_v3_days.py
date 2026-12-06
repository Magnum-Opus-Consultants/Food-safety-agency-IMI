"""Form v3 on the server: a day opened on v3 takes a disease picked from the OFFICIAL menu; the alert, the record state and the C015 print
carry the official name. A day pinned to v2 stays under v2 after v3 is published. Invented data only."""
import copy
import json
from pathlib import Path

from django.conf import settings
from django.test import TestCase

from alerts.models import Alert
from formdefs.loader import load_form_file, publish

from .helpers import entry_msg, make_world, now_sa, open_msg, record_id_for, results, sync

DATA = Path(settings.BASE_DIR) / "formdefs" / "data"
V2_BASE = json.loads((Path(settings.BASE_DIR).parent / "shared" / "rules-vectors.json").read_text(encoding="utf-8"))["v2"]["base_day"]["values"]
EXOTIC = "Any animal disease or infectious agent not known to occur in South Africa"


class FormV3DayCase(TestCase):
    def setUp(self):
        make_world(self)
        self.v2 = publish(load_form_file(DATA / "RM-MORNING-v2.json"))
        self.v2_rid = record_id_for(self.ab_a, now_sa().date(), "Shift v2")
        r = results(sync(self, self.insp1, self.dev1, [open_msg(self, shift="Shift v2", form_version=self.v2.pk)]))[0]
        assert r["outcome"] == "accepted", r                                         # opened on v2 BEFORE v3 is published
        self.v3 = publish(load_form_file(DATA / "RM-MORNING-v3.json"))
        self.rid = record_id_for(self.ab_a, now_sa().date(), "Shift v3")
        r = results(sync(self, self.insp1, self.dev1, [open_msg(self, shift="Shift v3", form_version=self.v3.pk)]))[0]
        assert r["outcome"] == "accepted", r

    def put(self, key, slot, value, rid=None, fv=None):
        return results(sync(self, self.insp1, self.dev1, [entry_msg(self, rid or self.rid, key, slot, value, form_version=fv or self.v3.pk)]))[0]

    def fill(self, overrides=None):
        vals = copy.deepcopy(V2_BASE)                     # v3's items are v2's: the v2 base day fills a v3 day
        vals.update(overrides or {})
        msgs = []
        for k, v in vals.items():
            item, _, slot = k.rpartition("#")
            msgs.append(entry_msg(self, self.rid, item, int(slot), v, form_version=self.v3.pk))
        for i in range(0, len(msgs), 20):
            rs = results(sync(self, self.insp1, self.dev1, msgs[i:i + 20]))
            assert all(x["outcome"] == "accepted" for x in rs), rs

    def state(self, rid=None):
        self.client.force_login(self.insp1.user)
        return self.client.get(f"/api/v1/records/{rid or self.rid}/state").json()


class FormV3DayTests(FormV3DayCase):
    def test_a_full_v3_morning_with_an_official_disease_is_complete(self):
        self.fill({"am.notifiable#1": {"status": "suspected", "disease": "Foot and mouth disease"}})
        st = self.state()
        self.assertEqual(st["form_version_no"], 3)
        self.assertTrue(st["complete"], st["missing"] + st["am_missing"])
        self.assertEqual(st["values"]["am.notifiable#1"], {"status": "suspected", "disease": "Foot and mouth disease"})

    def test_the_alert_and_the_c015_carry_the_official_name(self):
        self.assertEqual(self.put("am.notifiable", 1, {"status": "confirmed", "disease": "Lumpy skin disease"})["outcome"], "accepted")
        a = Alert.objects.get(alert_type="notifiable_disease", record_id=self.rid, joined_to__isnull=True)
        self.assertEqual(a.disease, "Lumpy skin disease")
        self.client.force_login(self.insp1.user)
        top = {x["label"]: x["value"] for x in self.client.get(f"/api/v1/records/{self.rid}/c015").json()["top"]}
        self.assertEqual(top["Disease"], "Lumpy skin disease (confirmed)")

    def test_the_longest_official_name_is_kept_whole(self):
        self.assertEqual(self.put("am.notifiable", 1, {"status": "suspected", "disease": EXOTIC})["outcome"], "accepted")
        self.assertEqual(self.state()["values"]["am.notifiable#1"]["disease"], EXOTIC)
        self.assertEqual(Alert.objects.get(alert_type="notifiable_disease", record_id=self.rid, joined_to__isnull=True).disease, EXOTIC)

    def test_the_form_sent_to_the_phone_has_the_menu_and_the_codes(self):
        self.client.force_login(self.insp1.user)
        form = self.client.get("/api/v1/forms/RM-MORNING/current").json()
        self.assertEqual(form["version_no"], 3)
        n = next(i for i in form["items"] if i["item_key"] == "am.notifiable")
        self.assertIn("Tuberculosis", n["disease_list"])
        self.assertEqual(n["disease_codes"]["Tuberculosis"], "D-TB")


class FormV2DayStaysV2Tests(FormV3DayCase):
    def test_the_v2_day_keeps_v2_and_its_placeholder_names_after_v3_is_published(self):
        self.assertEqual(self.state(self.v2_rid)["form_version_no"], 2)
        r = self.put("am.notifiable", 1, {"status": "suspected", "disease": "Brucellosis"}, rid=self.v2_rid, fv=self.v2.pk)
        self.assertEqual(r["outcome"], "accepted")
        self.assertEqual(self.put("pre.floor", 1, {"answer": "yes"}, rid=self.v2_rid, fv=self.v3.pk)["reason_code"], "form_version_not_accepted")
