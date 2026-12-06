"""Item 3: the form as DATA, versioned; a published version is frozen in the database; swapping a version needs no code."""
import copy
import json
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError, connection, transaction
from django.test import TestCase

from formdefs.loader import DATA_DIR, current_version, load_form_file, publish
from formdefs.models import FormItem, FormVersion

V1 = DATA_DIR / "RM-MORNING-v1.json"
INSERT_ITEM = ("INSERT INTO formdefs_formitem (form_item_id, form_version_id, item_key, order_no, section, label, kind, group_key, repeat_min,"
               " repeat_max, required, number_required, direction, limit_num, unit, fail_value, problem_value, area, critical, photo_if_no,"
               " status, source_ref, details) VALUES (gen_random_uuid(), %s, 'x.new', 99, 's', 'l', %s, '', 1, 1, true, false, %s, %s,"
               " '', '', '', '', false, false, 'FROM_CALL', 'r', '{}')")


def v1_data():
    return json.loads(V1.read_text())


class DataFileTests(TestCase):
    def test_v1_is_marked_as_the_demo_placeholder(self):
        d = v1_data()
        self.assertIs(d["placeholder"], True)
        self.assertIn("PLACEHOLDER", d["source_document"])
        self.assertIn("NOT McAuley", d["source_document"])

    def test_v1_has_the_16_items_of_the_design_with_their_status(self):
        d = v1_data()
        keys = [i["item_key"] for i in d["items"]]
        self.assertEqual(len(keys), 16)
        self.assertEqual(len(set(keys)), 16)
        status = {i["item_key"]: i["status"] for i in d["items"]}
        # design 2.3: CONFIRMED 1, FROM REGULATION 2, FROM CALL 6, TO BE CONFIRMED 7
        counts = {s: list(status.values()).count(s) for s in set(status.values())}
        self.assertEqual(counts, {"CONFIRMED": 1, "FROM_REGULATION": 2, "FROM_CALL": 6, "TO_BE_CONFIRMED": 7})
        self.assertEqual(status["am.notifiable"], "CONFIRMED")

    def test_v1_limits_match_the_phone_and_the_design(self):
        items = {i["item_key"]: i for i in v1_data()["items"]}
        self.assertEqual(items["pre.chiller.temp"]["direction"], "max")
        self.assertEqual(items["pre.chiller.temp"]["limit_variants"]["limits"], {"Fresh": 7, "Frozen": -12})
        self.assertEqual((items["pre.ster"]["direction"], items["pre.ster"]["limit_num"], items["pre.ster"]["repeat_min"]), ("min", 82, 2))
        self.assertEqual((items["pre.hw"]["direction"], items["pre.hw"]["limit_num"], items["pre.hw"]["repeat_min"]), ("min", 40, 2))

    def test_no_red_meat_item_is_critical_in_v1(self):
        # design 2.3: no red meat item is critical until McAuley names them
        self.assertFalse(any(i.get("critical") for i in v1_data()["items"]))


class LoadAndFreezeTests(TestCase):
    def setUp(self):
        self.v1 = load_form_file(V1)
        publish(self.v1, signed_off_by=None)

    def test_loaded_and_published(self):
        self.assertEqual(self.v1.state, "published")
        self.assertEqual(self.v1.items.count(), 16)
        self.assertEqual(current_version("RM-MORNING").version_no, 1)

    def test_loading_the_same_file_again_changes_nothing(self):
        again = load_form_file(V1)
        self.assertEqual(again.pk, self.v1.pk)
        self.assertEqual(FormVersion.objects.count(), 1)

    def test_loading_a_changed_file_under_the_same_number_is_refused(self):
        d = v1_data()
        d["items"][0]["label"] = "changed"
        with self.assertRaises(ValueError):
            load_form_file(d)

    def _sql(self, sql, params=()):
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute(sql, params)

    def test_database_refuses_changing_an_item_of_a_published_version(self):
        with self.assertRaises(DatabaseError):
            self._sql("UPDATE formdefs_formitem SET limit_num = 90 WHERE item_key = 'pre.ster'")

    def test_database_refuses_deleting_an_item_of_a_published_version(self):
        with self.assertRaises(DatabaseError):
            self._sql("DELETE FROM formdefs_formitem WHERE item_key = 'pre.soap'")

    def test_database_refuses_adding_an_item_to_a_published_version(self):
        with self.assertRaisesRegex(DatabaseError, "frozen"):
            self._sql(INSERT_ITEM, (self.v1.pk, "yes_no", "none", None))

    def test_database_refuses_editing_a_published_version_row(self):
        with self.assertRaises(DatabaseError):
            self._sql("UPDATE formdefs_formversion SET source_document = 'x' WHERE form_version_id = %s", (self.v1.pk,))
        with self.assertRaises(DatabaseError):
            self._sql("DELETE FROM formdefs_formversion WHERE form_version_id = %s", (self.v1.pk,))

    def test_published_may_only_become_retired(self):
        self._sql("UPDATE formdefs_formversion SET state = 'retired' WHERE form_version_id = %s", (self.v1.pk,))
        with self.assertRaises(DatabaseError):
            self._sql("UPDATE formdefs_formversion SET state = 'published' WHERE form_version_id = %s", (self.v1.pk,))

    def test_a_draft_can_still_be_changed(self):
        d = v1_data()
        d["version_no"] = 2
        v2 = load_form_file(d)
        self._sql("UPDATE formdefs_formitem SET label = 'draft edit' WHERE form_version_id = %s AND item_key = 'pre.soap'", (v2.pk,))
        self.assertEqual(v2.items.get(item_key="pre.soap").label, "draft edit")

    def test_reading_limit_shape_is_checked_in_the_database(self):
        d = v1_data()
        d["version_no"] = 3
        d["items"] = [i for i in d["items"] if i["item_key"] != "pre.ster"]
        v3 = load_form_file(d)
        self._sql(INSERT_ITEM, (v3.pk, "reading", "max", 5))  # the same statement works for a proper reading on a draft
        with self.assertRaisesRegex(DatabaseError, "formitem_direction_only_readings"):  # a yes/no item cannot carry a direction
            self._sql(INSERT_ITEM.replace("x.new", "x.bad"), (v3.pk, "yes_no", "max", 5))


class SwapTests(TestCase):
    """Design 2.3 and test suite 9: a later version replaces the placeholder with NO code change; old versions stay as they were."""

    def test_swap_to_version_2_by_data_only(self):
        v1 = load_form_file(V1)
        publish(v1, signed_off_by=None)
        d = v1_data()
        d["version_no"] = 2
        d["placeholder"] = False
        d["source_document"] = "Invented test version 2 (stands in for McAuley's real form)"
        for it in d["items"]:
            if it["item_key"] == "pre.ster":
                it["limit_num"] = 85
                it["status"] = "CONFIRMED"
        d["items"].append({"item_key": "pre.knife", "section": "Slaughter floor", "label": "Knife sterilizers in place? (test item)",
                           "kind": "yes_no", "fail_value": "no", "status": "CONFIRMED", "source_ref": "test"})
        v2 = load_form_file(d)
        publish(v2, signed_off_by="Invented signer (test)")
        self.assertEqual(current_version("RM-MORNING").version_no, 2)
        self.assertEqual(v2.items.get(item_key="pre.ster").limit_num, 85)
        self.assertEqual(v2.items.count(), 17)
        # version 1 is untouched and still readable
        v1.refresh_from_db()
        self.assertEqual(v1.items.get(item_key="pre.ster").limit_num, 82)
        self.assertEqual(v1.items.count(), 16)
        self.assertEqual(v1.state, "published")

    def test_copy_tool_makes_a_draft_copy(self):
        v1 = load_form_file(V1)
        publish(v1, signed_off_by=None)
        call_command("form_copy", "RM-MORNING", "1")
        v2 = FormVersion.objects.get(form__form_code="RM-MORNING", version_no=2)
        self.assertEqual(v2.state, "draft")
        self.assertEqual(v2.items.count(), 16)
        self.assertEqual(current_version("RM-MORNING").version_no, 1)  # a draft is never used

    def test_publish_tool_refuses_a_version_already_published(self):
        v1 = load_form_file(V1)
        publish(v1, signed_off_by=None)
        with self.assertRaises(CommandError):
            call_command("form_publish", "RM-MORNING", "1")


class FormRouteTests(TestCase):
    def setUp(self):
        v1 = load_form_file(V1)
        publish(v1, signed_off_by=None)
        from people.models import Assignment, Person
        p = Person.create_with_user("formreader", "Form reader (invented)", password=None)
        Assignment.objects.create(person=p, role_id="inspector", scope_type="abattoir", scope_value="INV-A")
        self.user = p.user

    def test_a_signed_in_user_with_no_role_is_refused(self):
        """Item 6, deny by default: signed in is not enough; the role must carry form.read."""
        self.client.force_login(get_user_model().objects.create_user("bare"))
        self.assertEqual(self.client.get("/api/v1/forms/RM-MORNING/versions/1").status_code, 403)

    def test_signed_out_is_refused(self):
        self.assertIn(self.client.get("/api/v1/forms/RM-MORNING/versions/1").status_code, (401, 403))

    def test_signed_in_gets_the_form_as_data(self):
        self.client.force_login(self.user)
        res = self.client.get("/api/v1/forms/RM-MORNING/versions/1")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["form_code"], "RM-MORNING")
        self.assertEqual(body["version_no"], 1)
        self.assertIs(body["placeholder"], True)
        self.assertEqual(len(body["items"]), 16)
        ster = [i for i in body["items"] if i["item_key"] == "pre.ster"][0]
        self.assertEqual((ster["direction"], ster["limit_num"], ster["unit"], ster["status"]), ("min", 82, "°C", "FROM_REGULATION"))
        self.assertIn("immutable", res["Cache-Control"])

    def test_a_draft_or_missing_version_is_404(self):
        self.client.force_login(self.user)
        d = v1_data()
        d["version_no"] = 2
        load_form_file(d)
        self.assertEqual(self.client.get("/api/v1/forms/RM-MORNING/versions/2").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/forms/RM-MORNING/versions/9").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/forms/NOPE/versions/1").status_code, 404)

    def test_current_version_route(self):
        self.client.force_login(self.user)
        res = self.client.get("/api/v1/forms/RM-MORNING/current")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["version_no"], 1)

    def test_only_get(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.post("/api/v1/forms/RM-MORNING/versions/1", {}, content_type="application/json").status_code, 405)
