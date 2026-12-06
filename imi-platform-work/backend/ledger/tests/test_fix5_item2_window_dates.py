"""Fix batch 5 (19 Nov 2026), item 2 (Fable P3-3): the register printed for outside FSA says which CARs it holds.

The page prints the window line from the `window` the register returns. When a caller sends a date (date_from / date_to), that date
replaces the default window, so the window must carry the dates sent, or the paper could not say what it holds. Invented data only."""
from .test_fix4_item2_register_speed_and_window import RegisterCase


class WindowDatesTests(RegisterCase):
    def test_the_window_names_the_dates_the_caller_sent_and_none_by_default(self):
        w = self.reg(self.imi)[0]["window"]
        self.assertEqual((w["date_from"], w["date_to"], w["older_shown"]), (None, None, False))
        self.assertTrue(w["from"])
        w = self.reg(self.imi, "?date_from=2026-01-01&date_to=2026-03-31")[0]["window"]
        self.assertEqual((w["date_from"], w["date_to"], w["from"]), ("2026-01-01", "2026-03-31", None))
        w = self.reg(self.imi, "?date_to=2026-03-31&for=external")[0]["window"]
        self.assertEqual((w["date_from"], w["date_to"]), (None, "2026-03-31"))
        w = self.reg(self.imi, "?older=1")[0]["window"]
        self.assertEqual((w["date_from"], w["date_to"], w["older_shown"]), (None, None, True))
