"""Louis, 16 Nov 2026 (second sheet, answer 6; Fable QA R5-Q6): a day opened on a phone whose time is EARLIER than a new site number set
the same day keeps the older number for that day (unchanged, ledger/sync.py) AND the manager page shows a flag. Invented data only."""
from ledger.tests.helpers import msg, now_sa, open_msg, record_id_for, results, sync

from . import test_site_settings as T


class OlderNumberFlagTests(T.SiteSettingCase):
    _early_today = T.OfflineOpenKeepsItsNumberTests._early_today

    def today_row(self, rid):
        self.client.force_login(self.rm.user)
        return next(r for r in self.client.get("/api/v1/manager/today").json()["records"] if r["record_id"] == rid)

    def test_the_older_number_is_kept_and_flagged_on_the_manager_page(self):
        rid = record_id_for(self.ab_a, now_sa().date(), "Shift offline")
        m = open_msg(self, shift="Shift offline", form_version=self.v2.pk)
        m = msg("day.open", rid, m["payload"], form_version=self.v2.pk, entered=self._early_today(), mid=m["message_id"])
        self.assertEqual(self.set_n(self.rm, 8).status_code, 200)
        self.assertEqual(results(sync(self, self.insp1, self.dev1, [m]))[0]["outcome"], "accepted")
        self.assertEqual(self.state(rid)["settings_snapshot"], {"pre.ster": 5, "pre.hw": 5})          # kept (unchanged)
        row = self.today_row(rid)
        self.assertEqual(row["older_number_flags"], ["pre.ster: this day keeps 5 (the phone opened it before the number 8 was set); "
                                                     "the regional manager decides"])

    def test_a_day_opened_after_the_new_number_has_no_flag(self):
        self.assertEqual(self.set_n(self.rm, 8).status_code, 200)
        rid = self.open_v2("Shift later")
        self.assertEqual(self.today_row(rid)["older_number_flags"], [])
