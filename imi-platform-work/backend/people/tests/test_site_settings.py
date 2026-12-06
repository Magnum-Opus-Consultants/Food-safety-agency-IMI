"""Form v2 (design addendum 08 3.2, R19, R20; Louis Q2 of 14 Nov 2026): a site's sterilizer / hand-wash minimum.

Only the regional manager or head office (permission site.settings.write) may set it, with a reason, from 1 to the form's maximum (40);
never the inspector. Lines are never overwritten. The day PINS the numbers when it is opened (a settings snapshot), and is judged by
that snapshot all day, whatever is set later. A v1 day has no snapshot (the v1 form's own minimum, 2)."""
import copy
import datetime
import json
from pathlib import Path

from django.conf import settings
from django.db import DatabaseError, transaction
from django.test import TestCase

from formdefs.loader import load_form_file, publish
from ledger.models import DailyRecord
from ledger.tests.helpers import entry_msg, make_world, now_sa, open_msg, person, raw_sql, record_id_for, results, sync
from people.models import SiteItemSetting

V2_FILE = Path(settings.BASE_DIR) / "formdefs" / "data" / "RM-MORNING-v2.json"
V2_BASE = json.loads((Path(settings.BASE_DIR).parent / "shared" / "rules-vectors.json").read_text(encoding="utf-8"))["v2"]["base_day"]["values"]
SOURCE = "QMS SOP-HYG-007 version 3 (invented)"


class SiteSettingCase(TestCase):
    def setUp(self):
        make_world(self)
        self.v1_rid = record_id_for(self.ab_a, now_sa().date(), "Shift v1")
        results(sync(self, self.insp1, self.dev1, [open_msg(self, shift="Shift v1")]))
        self.v2 = publish(load_form_file(V2_FILE))
        self.ho = person("ho1", [("ho", "national", "")])

    def set_n(self, who, n, item="pre.ster", ab=None, reason="Small abattoir: 3 sterilizers (test)", source=None, **extra):
        self.client.force_login(who.user)
        body = {"abattoir_id": str((ab or self.ab_a).abattoir_id), "item_key": item, "required_readings": n, "reason": reason, **extra}
        if source is not False:
            body["source_document"] = SOURCE if source is None else source   # Louis, 14 Nov 2026: the facility's own document (required)
        return self.client.post("/api/v1/manager/site-settings/set", body, content_type="application/json")

    def open_v2(self, shift):
        rid = record_id_for(self.ab_a, now_sa().date(), shift)
        r = results(sync(self, self.insp1, self.dev1, [open_msg(self, shift=shift, form_version=self.v2.pk)]))[0]
        assert r["outcome"] == "accepted", r
        return rid

    def fill(self, rid, drop=()):
        vals = {k: v for k, v in copy.deepcopy(V2_BASE).items() if k not in drop}
        msgs = [entry_msg(self, rid, k.rpartition("#")[0], int(k.rpartition("#")[2]), v, form_version=self.v2.pk) for k, v in vals.items()]
        for i in range(0, len(msgs), 20):
            assert all(r["outcome"] == "accepted" for r in results(sync(self, self.insp1, self.dev1, msgs[i:i + 20])))

    def state(self, rid, who=None):
        self.client.force_login((who or self.insp1).user)
        return self.client.get(f"/api/v1/records/{rid}/state").json()


class SiteSettingTests(SiteSettingCase):
    def test_the_regional_manager_sets_3_and_the_next_v2_day_pins_it(self):
        self.assertEqual(self.set_n(self.rm, 3).status_code, 200)
        rid = self.open_v2("Shift A")
        self.assertEqual(self.state(rid)["settings_snapshot"], {"pre.ster": 3, "pre.hw": 5})
        self.fill(rid, drop=("pre.ster#4", "pre.ster#5"))
        st = self.state(rid)
        self.assertTrue(st["complete"], st["missing"])
        rec = DailyRecord.objects.get(pk=rid)
        self.assertEqual(len(rec.settings_hash), 64)

    def test_a_change_after_opening_does_not_change_the_day_and_a_joining_phone_gets_the_same_snapshot(self):
        rid = self.open_v2("Shift B")                                  # pinned at the default 5
        self.assertEqual(self.set_n(self.rm, 3).status_code, 200)      # 09:00: the regional manager changes it
        self.fill(rid, drop=("pre.ster#4", "pre.ster#5"))
        self.assertIn("Sterilizer: at least 5 readings (3 so far)", self.state(rid)["missing"])
        self.assertEqual(self.state(rid, who=self.insp2)["settings_snapshot"], {"pre.ster": 5, "pre.hw": 5})
        self.client.force_login(self.insp2.user)
        od = self.client.get("/api/v1/open-days").json()["open_days"]
        self.assertEqual(next(d for d in od if d["record_id"] == rid)["settings_snapshot"], {"pre.ster": 5, "pre.hw": 5})

    def test_head_office_may_set_it_the_inspector_the_assistant_and_another_province_may_not(self):
        self.assertEqual(self.set_n(self.ho, 4).status_code, 200)
        self.assertEqual(self.set_n(self.insp1, 3).status_code, 403)
        self.assertEqual(self.set_n(self.arm, 3).status_code, 403)
        self.assertEqual(self.set_n(self.rm_s, 3).status_code, 403)    # INV-A is not in the South
        self.assertEqual(SiteItemSetting.objects.count(), 1)

    def test_bounds_reason_and_item_are_checked(self):
        self.assertEqual(self.set_n(self.rm, 0).json()["reason_code"], "out_of_range")
        self.assertEqual(self.set_n(self.rm, 41).json()["reason_code"], "out_of_range")
        self.assertEqual(self.set_n(self.rm, "3").json()["reason_code"], "out_of_range")
        self.assertEqual(self.set_n(self.rm, 3, reason="  ").json()["reason_code"], "reasons_required")
        self.assertEqual(self.set_n(self.rm, 3, item="pre.floor").json()["reason_code"], "not_adjustable")
        self.assertEqual(self.set_n(self.rm, 3, valid_from=(now_sa().date() - datetime.timedelta(days=1)).isoformat()).json()["reason_code"], "no_backdating")
        self.assertEqual(self.set_n(self.rm, 40).status_code, 200)
        self.assertEqual(self.set_n(self.rm, 1).status_code, 200)

    def test_lines_are_never_overwritten_and_the_list_shows_the_current_number(self):
        self.set_n(self.rm, 3)
        self.set_n(self.rm, 4, reason="Fourth sterilizer fitted (test)")
        self.client.force_login(self.rm.user)
        lst = self.client.get("/api/v1/manager/site-settings").json()
        row = next(x for x in lst["abattoirs"] if x["abattoir_code"] == "INV-A")
        self.assertEqual(row["current"]["pre.ster"]["required_readings"], 4)
        self.assertEqual(row["current"]["pre.hw"]["required_readings"], 5)          # the form's default
        self.assertEqual([h["required_readings"] for h in row["history"]], [3, 4])
        self.assertTrue(lst["can_set"])
        with self.assertRaises(DatabaseError):
            raw_sql("UPDATE people_siteitemsetting SET required_readings = 9")
        with self.assertRaises(DatabaseError):
            raw_sql("DELETE FROM people_siteitemsetting")

    def test_the_database_refuses_an_inspector_and_a_number_out_of_range(self):
        with self.assertRaises(DatabaseError), transaction.atomic():
            SiteItemSetting.objects.create(abattoir=self.ab_a, form_code="RM-MORNING", item_key="pre.ster", required_readings=3,
                                           set_by=self.insp1, reason="x", valid_from=now_sa().date())
        with self.assertRaises(DatabaseError), transaction.atomic():
            SiteItemSetting.objects.create(abattoir=self.ab_a, form_code="RM-MORNING", item_key="pre.ster", required_readings=0,
                                           set_by=self.rm, reason="x", valid_from=now_sa().date())

    def test_a_v1_day_has_no_snapshot_and_keeps_its_own_minimum(self):
        self.set_n(self.rm, 3)
        st = self.state(self.v1_rid)
        self.assertIsNone(st["settings_snapshot"])
        self.assertIsNone(DailyRecord.objects.get(pk=self.v1_rid).settings_snapshot)
        with self.assertRaises(DatabaseError):
            raw_sql("UPDATE ledger_dailyrecord SET settings_snapshot = '{}'::jsonb")      # the day record stays append-only

    def test_the_phone_set_up_carries_the_numbers_for_a_new_day(self):
        self.set_n(self.rm, 3)
        self.client.force_login(self.insp1.user)
        su = self.client.get("/api/v1/setup").json()
        self.assertEqual(su["site_settings"][str(self.ab_a.abattoir_id)], {"pre.ster": 3, "pre.hw": 5})


class SiteSettingSourceTests(SiteSettingCase):
    """Louis, 14 Nov 2026: a site's reading numbers follow the facility's OWN internal controls (its quality management system); FSA is
    the regulatory control and conforms to them. So every number set carries a REQUIRED source: the facility's own document reference
    (for example its procedure number and version), stored with the number in the same append-only line, and shown on the manager page."""

    def test_a_number_without_its_source_is_refused_and_nothing_is_stored(self):
        self.assertEqual(self.set_n(self.rm, 3, source=False).json()["reason_code"], "source_required")
        self.assertEqual(self.set_n(self.rm, 3, source="   ").json()["reason_code"], "source_required")
        self.assertEqual(self.set_n(self.rm, 3, source=7).json()["reason_code"], "source_required")
        self.assertEqual(self.set_n(self.rm, 3, source="x" * 301).json()["reason_code"], "source_too_long")
        self.assertEqual(SiteItemSetting.objects.count(), 0)

    def test_the_source_is_stored_with_the_number_and_listed_with_the_current_number_and_the_history(self):
        self.assertEqual(self.set_n(self.rm, 3, source="  QMS SOP-HYG-007 v3 (invented)  ").status_code, 200)
        self.assertEqual(SiteItemSetting.objects.get().source_document, "QMS SOP-HYG-007 v3 (invented)")
        self.client.force_login(self.rm.user)
        row = next(x for x in self.client.get("/api/v1/manager/site-settings").json()["abattoirs"] if x["abattoir_code"] == "INV-A")
        self.assertEqual(row["current"]["pre.ster"], {"required_readings": 3, "source_document": "QMS SOP-HYG-007 v3 (invented)"})
        self.assertEqual(row["current"]["pre.hw"], {"required_readings": 5, "source_document": None})      # the form's default: no source
        self.assertEqual(row["history"][0]["source_document"], "QMS SOP-HYG-007 v3 (invented)")

    def test_the_database_refuses_a_line_without_a_source_and_never_changes_one(self):
        with self.assertRaises(Exception), transaction.atomic():      # no source at all (a TypeError before the field exists; then the database)
            SiteItemSetting.objects.create(abattoir=self.ab_a, form_code="RM-MORNING", item_key="pre.ster", required_readings=3,
                                           set_by=self.rm, reason="Small abattoir (test)", valid_from=now_sa().date())
        with self.assertRaises(DatabaseError), transaction.atomic():
            SiteItemSetting.objects.create(abattoir=self.ab_a, form_code="RM-MORNING", item_key="pre.ster", required_readings=3,
                                           set_by=self.rm, reason="Small abattoir (test)", source_document="  ", valid_from=now_sa().date())
        self.assertEqual(self.set_n(self.rm, 3).status_code, 200)
        with self.assertRaises(DatabaseError):
            raw_sql("UPDATE people_siteitemsetting SET source_document = 'other'")

    def test_the_source_does_not_change_the_number_the_day_pins(self):
        self.set_n(self.rm, 3)
        rid = self.open_v2("Shift S")
        self.assertEqual(self.state(rid)["settings_snapshot"], {"pre.ster": 3, "pre.hw": 5})


class SetLastCountsTests(SiteSettingCase):
    """Louis, 16 Nov 2026 (B7, "All agree"): when two numbers are on file for one abattoir, the one SET LAST counts (from its own start
    date on), not the one with the latest start date."""

    def _on(self, days):
        return now_sa().date() + datetime.timedelta(days=days)

    def test_a_later_set_line_with_an_earlier_start_date_overrules_an_older_line_with_a_later_start_date(self):
        from formdefs.loader import current_version
        from people.site_settings import numbers_for, sources_for
        self.assertEqual(self.set_n(self.rm, 8, valid_from=self._on(10).isoformat(), source="DOC-8 (invented)").status_code, 200)
        self.assertEqual(self.set_n(self.rm, 6, valid_from=self._on(1).isoformat(), source="DOC-6 (invented)").status_code, 200)  # second thoughts
        fv = current_version("RM-MORNING")
        self.assertEqual(numbers_for(self.ab_a, fv, on=self._on(0))["pre.ster"], 5)       # nothing has started yet: the form's default
        self.assertEqual(numbers_for(self.ab_a, fv, on=self._on(5))["pre.ster"], 6)
        self.assertEqual(numbers_for(self.ab_a, fv, on=self._on(10))["pre.ster"], 6)      # the older line with the later date does NOT come back
        self.assertEqual(numbers_for(self.ab_a, fv, on=self._on(30))["pre.ster"], 6)
        self.assertEqual(sources_for(self.ab_a, fv, on=self._on(10))["pre.ster"], "DOC-6 (invented)")

    def test_the_reverse_a_later_set_line_with_a_later_start_date_counts_from_its_own_date(self):
        from formdefs.loader import current_version
        from people.site_settings import numbers_for, sources_for
        self.assertEqual(self.set_n(self.rm, 6, valid_from=self._on(1).isoformat(), source="DOC-6 (invented)").status_code, 200)
        self.assertEqual(self.set_n(self.rm, 8, valid_from=self._on(10).isoformat(), source="DOC-8 (invented)").status_code, 200)
        fv = current_version("RM-MORNING")
        self.assertEqual(numbers_for(self.ab_a, fv, on=self._on(5))["pre.ster"], 6)       # the later-set line has not started yet
        self.assertEqual(numbers_for(self.ab_a, fv, on=self._on(10))["pre.ster"], 8)
        self.assertEqual(sources_for(self.ab_a, fv, on=self._on(5))["pre.ster"], "DOC-6 (invented)")
        self.assertEqual(sources_for(self.ab_a, fv, on=self._on(10))["pre.ster"], "DOC-8 (invented)")


class OfflineOpenKeepsItsNumberTests(SiteSettingCase):
    """Fable QA P2-3 (16 Nov 2026): a day opened with NO signal (the phone shows the number it had then) must keep that number when it
    first reaches the server, even if the regional manager set a new number "from today" in between. The manager page promises "Days
    already open keep their number"."""

    def _early_today(self):
        now = now_sa()
        midnight = now.replace(hour=0, minute=0, second=1, microsecond=0)
        return max(midnight, now - datetime.timedelta(hours=2))

    def test_a_day_opened_offline_before_a_new_number_keeps_the_old_number_when_it_syncs(self):
        from ledger.tests.helpers import msg
        opened_at = self._early_today()                                   # 05:00 in Fable's story: no signal, the phone shows 5
        rid = record_id_for(self.ab_a, now_sa().date(), "Shift offline")
        m = open_msg(self, shift="Shift offline", form_version=self.v2.pk)
        m = msg("day.open", rid, m["payload"], form_version=self.v2.pk, entered=opened_at, mid=m["message_id"])
        self.assertEqual(self.set_n(self.rm, 8).status_code, 200)        # 07:00: the regional manager sets 8 "from today"
        r = results(sync(self, self.insp1, self.dev1, [m]))[0]           # 09:00: the phone syncs
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(self.state(rid)["settings_snapshot"], {"pre.ster": 5, "pre.hw": 5})

    def test_a_day_opened_after_the_new_number_was_set_takes_the_new_number(self):
        self.assertEqual(self.set_n(self.rm, 8).status_code, 200)
        rid = self.open_v2("Shift later")
        self.assertEqual(self.state(rid)["settings_snapshot"], {"pre.ster": 8, "pre.hw": 5})
