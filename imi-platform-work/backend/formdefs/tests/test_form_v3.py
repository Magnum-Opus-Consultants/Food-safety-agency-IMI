"""Form version 3: version 2 with the OFFICIAL disease list as its notifiable-disease menu (shared/official-lists.json), and the v2 freeze.

Louis Visagie's requirement: one disease and condemnation list, the official list, picked from a menu, never typed; different names for one
disease lead to one entry. Version 2 is published and frozen: its file stays byte-for-byte as it was. Version 3 is a NEW data file whose
only change is the am.notifiable menu (names, plus the IMI code of each name in `disease_codes`). The name is what is stored, as before.
"""
import hashlib
import json
import re
import unicodedata
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, TestCase

from formdefs.loader import DATA_DIR, current_version, load_form_file, publish, version_as_data

V1 = DATA_DIR / "RM-MORNING-v1.json"
V2 = DATA_DIR / "RM-MORNING-v2.json"
V3 = DATA_DIR / "RM-MORNING-v3.json"
LISTS = Path(settings.BASE_DIR).parent / "shared" / "official-lists.json"

# The fingerprint of v2 as published (28 Nov 2026). If this fails, the v2 file was changed: put it back; a change is a NEW version.
V2_FORM_SHA = "f5cb4ebc7ffbd7fb2234fcedcdb3065f119fce56163f35f194af2d708564f604"
MEASLES = {"C-CBOVIS", "C-CCELLULOSAE", "C-COVIS"}


def canon(o):
    return json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def norm(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def notif(form):
    return next(i for i in form["items"] if i["item_key"] == "am.notifiable")


class OfficialListsTests(SimpleTestCase):
    def test_codes_are_unique_and_every_name_or_synonym_leads_to_one_entry(self):
        lists = read(LISTS)
        entries = lists["diseases"] + lists["condemnation_conditions"]
        codes = [e["code"] for e in entries]
        self.assertEqual(len(codes), len(set(codes)))
        owners = {}
        for e in entries:
            for k in [e["code"], e["name"], *e["synonyms"]]:
                owners.setdefault(norm(k), set()).add(e["code"])
        shared = {k: v for k, v in owners.items() if len(v) > 1}
        self.assertTrue(all(v <= MEASLES for v in shared.values()), shared)        # only 'measles' & co, resolved by the carcass species
        self.assertEqual(owners[norm("Cysticercus bovis")], {"C-CBOVIS"})          # Louis's example: measles = Cysticercus bovis (cattle)
        self.assertEqual(owners[norm("Snotsiekte")], {"D-BMCF"})
        self.assertEqual(owners[norm("hog cholera")], {"D-CSF"})

    def test_every_entry_names_its_source_species_and_dispositions_from_the_lists_own_vocabulary(self):
        lists = read(LISTS)
        for e in lists["diseases"] + lists["condemnation_conditions"]:
            with self.subTest(code=e["code"]):
                self.assertTrue(e["sources"])
                self.assertTrue(set(e["sources"]) <= set(lists["sources"]))
                self.assertTrue(set(e["species"]) <= set(lists["species_codes"]))
                self.assertTrue(set(e.get("dispositions", [])) <= set(lists["dispositions"]))
                self.assertLessEqual(len(e["name"]), 100)                         # the server keeps a disease name of up to 100 characters
        for d in lists["diseases"]:
            self.assertNotEqual(d["controlled"], d["notifiable"], d["code"])       # the Act: a controlled OR a notifiable disease
        for c in lists["condemnation_conditions"]:
            self.assertIn(c["dispositions_status"], ("FROM_REGULATION", "FROM_MANUAL", "FROM_VPH_2025", "TO_CONFIRM"), c["code"])

    def test_the_legacy_placeholder_names_have_a_home(self):
        legacy = read(LISTS)["matching"]["legacy_names"]
        self.assertEqual((legacy["Brucellosis"], legacy["Lumpy Skin Disease"], legacy["Tuberculosis"]), (["D-BRUC"], ["D-LSD"], ["D-TB"]))
        self.assertEqual(legacy["Swine Fever"], ["D-ASF", "D-CSF"])               # cannot be split: a person decides


class V3DataTests(SimpleTestCase):
    def test_the_v2_form_file_is_unchanged(self):
        self.assertEqual(hashlib.sha256(canon(read(V2)).encode()).hexdigest(), V2_FORM_SHA)

    def test_v3_is_v2_with_only_the_disease_menu_changed(self):
        v2, v3 = read(V2), read(V3)
        self.assertEqual((v3["form_code"], v3["version_no"], v3["placeholder"]), ("RM-MORNING", 3, True))
        self.assertEqual([i["item_key"] for i in v3["items"]], [i["item_key"] for i in v2["items"]])
        self.assertEqual([i for i in v3["items"] if i["item_key"] != "am.notifiable"],
                         [i for i in v2["items"] if i["item_key"] != "am.notifiable"])
        n2, n3 = notif(v2), notif(v3)
        for k in ("section", "label", "kind", "options", "status"):
            self.assertEqual(n3[k], n2[k], k)

    def test_the_menu_is_the_official_list_with_its_codes_and_no_other(self):
        n3 = notif(read(V3))
        official = {d["name"]: d["code"] for d in read(LISTS)["diseases"]}
        self.assertEqual(n3["disease_codes"], {n: official[n] for n in n3["disease_list"]})
        self.assertEqual(set(n3["disease_list"]), set(official))                  # every listed red meat disease, nothing else
        self.assertNotIn("Other", n3["disease_list"])                             # "picked from a menu, never typed"
        self.assertEqual(n3["disease_list"][-1], "Any animal disease or infectious agent not known to occur in South Africa")
        self.assertTrue(all(len(n) <= 100 for n in n3["disease_list"]))
        self.assertNotIn("examples", n3["disease_list_note"])


class V3LoadTests(TestCase):
    def test_v3_loads_publishes_and_carries_names_and_codes_to_the_phone(self):
        v1 = publish(load_form_file(V1))
        v2 = publish(load_form_file(V2))
        v3 = publish(load_form_file(V3))
        self.assertEqual(current_version("RM-MORNING").pk, v3.pk)                    # new days open on v3
        n3 = next(i for i in version_as_data(v3)["items"] if i["item_key"] == "am.notifiable")
        self.assertEqual(n3["disease_list"][0], "African swine fever")
        self.assertEqual(n3["disease_codes"]["Foot and mouth disease"], "D-FMD")
        n2 = next(i for i in version_as_data(v2)["items"] if i["item_key"] == "am.notifiable")
        self.assertEqual(n2["disease_list"], ["Brucellosis", "Lumpy Skin Disease", "Swine Fever", "Tuberculosis", "Other"])   # v2 as it was
        self.assertNotIn("disease_codes", n2)
        self.assertEqual(load_form_file(V3).pk, v3.pk)                               # loading it again changes nothing
        self.assertEqual(v1.items.count(), 16)
