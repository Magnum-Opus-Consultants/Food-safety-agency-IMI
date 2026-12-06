"""Form version 2 (design addendum 08, 14 Nov 2026; Louis's answers Q1 to Q5 of 14 Nov 2026) as DATA, and the v1 freeze.

Version 1 is published and frozen: its data file and every v1 test vector stay byte-for-byte as they were (a day recorded under
v1 stays under v1 for ever). Version 2 is a NEW data file; loading it changes nothing of v1.
"""
import hashlib
import json
from pathlib import Path

from django.conf import settings
from django.db import DatabaseError, connection, transaction
from django.test import TestCase

from formdefs.loader import DATA_DIR, current_version, load_form_file, publish, version_as_data

V1 = DATA_DIR / "RM-MORNING-v1.json"
V2 = DATA_DIR / "RM-MORNING-v2.json"
VECTORS = Path(settings.BASE_DIR).parent / "shared" / "rules-vectors.json"

# The fingerprints of v1 as it was published and reviewed (14 Nov 2026, branch fix-codex-r2 at 900b7a8). If one of these tests
# fails, a v1 file or a v1 vector was changed: put it back; a change is a NEW version (v2, v3 ...) or a new v2 vector.
V1_FORM_SHA = "4ae8604989cb1ba8b7e564c51c4c5a80e42b57a8c525c282829af4d153b469c9"
V1_VECTORS_SHA = "e8931659ad3f54a42b0868b12b8b22b408b169ec94ca5a2bb8118bdf3c7e703c"


def canon(o):
    return json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def v2_data():
    return json.loads(V2.read_text(encoding="utf-8"))


class V1FrozenTests(TestCase):
    def test_the_v1_form_file_is_unchanged(self):
        self.assertEqual(hashlib.sha256(canon(json.loads(V1.read_text(encoding="utf-8"))).encode()).hexdigest(), V1_FORM_SHA)

    def test_every_v1_vector_block_is_unchanged(self):
        """Everything in the vectors file except the note and the new "v2" block is v1's and frozen."""
        vec = json.loads(VECTORS.read_text(encoding="utf-8"))
        v1 = {k: v for k, v in vec.items() if k not in ("_note", "v2")}
        self.assertEqual(hashlib.sha256(canon(v1).encode()).hexdigest(), V1_VECTORS_SHA)


class V2DataTests(TestCase):
    def test_v2_is_version_2_of_the_same_form_and_still_a_placeholder(self):
        d = v2_data()
        self.assertEqual((d["form_code"], d["version_no"], d["placeholder"]), ("RM-MORNING", 2, True))
        self.assertIn("McAuley's forms of 13 Nov 2026", d["source_document"])

    def test_the_new_items_and_the_changed_limits(self):
        items = {i["item_key"]: i for i in v2_data()["items"]}
        keys = [i["item_key"] for i in v2_data()["items"]]
        self.assertEqual(keys[0], "pre.facility")                                   # A: first item of the pre-op
        for k in ("pre.facility", "pre.water_supply", "pre.drains"):                 # A and Louis's Q3 (hints only)
            self.assertEqual((items[k]["kind"], items[k]["fail_value"]), ("yes_no", "no"), k)
            self.assertTrue(items[k]["commence_hint"], k)
        self.assertTrue(items["pre.facility"]["photo_if_no"])
        for k in ("pre.ster", "pre.hw"):                                             # B, C: default 5, at most 40, site-adjustable
            self.assertEqual((items[k]["repeat_min"], items[k]["repeat_max"], items[k]["site_adjustable"]), (5, 40, True), k)
            self.assertTrue(items[k]["corrective_action"], k)                        # D, E
        self.assertEqual(items["pre.ster"]["commence_hint_when"], "all_out")         # I: ALL sterilisers out
        self.assertEqual(items["am.lot"]["lot_fields"], ["species", "species_other", "permits", "procedures", "lk", "defects", "action"])
        self.assertEqual(items["am.lot"]["species_options"], ["Bovine", "Sheep", "Pig", "Goat", "Other"])
        self.assertEqual(items["am.notifiable"]["disease_list_note"], "examples, not the official list")   # J
        self.assertFalse(any(i.get("critical") for i in items.values()))            # Q4: no form flag blocks MAY

    def test_every_v1_item_is_still_in_v2(self):
        v1 = {i["item_key"] for i in json.loads(V1.read_text(encoding="utf-8"))["items"]}
        self.assertTrue(v1 <= {i["item_key"] for i in v2_data()["items"]})

    def test_v2_loads_publishes_and_carries_its_new_fields_to_the_phone(self):
        v1 = publish(load_form_file(V1))
        v2 = publish(load_form_file(V2))
        self.assertEqual(current_version("RM-MORNING").pk, v2.pk)                    # new days open on v2
        data = {i["item_key"]: i for i in version_as_data(v2)["items"]}
        self.assertEqual(data["pre.ster"]["commence_hint_when"], "all_out")
        self.assertEqual(data["am.lot"]["lot_fields"][0], "species")
        self.assertEqual(data["pre.facility"]["status"], "FROM_McAULEY")
        old = {i["item_key"]: i for i in version_as_data(v1)["items"]}               # v1 as it was
        self.assertEqual((old["pre.ster"]["repeat_min"], old["pre.ster"]["repeat_max"]), (2, 20))
        self.assertNotIn("pre.facility", old)
        self.assertNotIn("commence_hint", old["pre.floor"])

    def test_v2_is_frozen_once_published(self):
        v2 = publish(load_form_file(V2))
        with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as cur:
            cur.execute("UPDATE formdefs_formitem SET repeat_min = 1 WHERE form_version_id = %s AND item_key = 'pre.ster'", [str(v2.pk)])
