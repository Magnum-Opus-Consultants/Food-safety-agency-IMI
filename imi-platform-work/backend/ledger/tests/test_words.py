"""28 Nov 2026, Louis's document section 2A: "Everything must link: an entry is shown in the same format wherever it is seen. If the
app and the website show the same entry differently, the website is wrong."

The shared formatter (ledger/words.py) writes every answer in the inspector's words: the question's label from the day's own form
version, the row as the inspector sees it (Chiller 1, Sterilizer reading 2, the lot's own number), Yes/No, readings with their unit
and a decimal comma, the lot fields by name, the notifiable disease as None / Suspected: <disease> / Confirmed: <disease>. The ledger
(its "text"), the history of changes, the held changes, the correction requests and the inspector's notification all use it. The
technical line ("what", item key and slot) is kept unchanged beside it."""
import copy
import json
import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from ledger import words as W
from ledger.models import Notification

from .helpers import entry_msg, results, sync
from .test_close_and_corrections import SIG
from .test_corrective_action import CaCase
from .test_decisions import MorningCase
from .test_form_v2_days import V2_BASE, FormV2DayCase

DATA = Path(settings.BASE_DIR) / "formdefs" / "data"
KEYISH = re.compile(r"\b(pre|am|prod)\.[a-z_.]+|#\d|[{}]|'[a-z_]+':")


def form_items(v):
    return {i["item_key"]: i for i in json.loads((DATA / f"RM-MORNING-v{v}.json").read_text(encoding="utf-8"))["items"]}


V1, V2, V3 = form_items(1), form_items(2), form_items(3)


class WordsOfOneAnswerTests(SimpleTestCase):
    """The formatter alone, on the published form files (no database)."""

    def line(self, items, key, slot, value):
        return W.answer_line(items.get(key), slot, value, key)

    def test_louis_preview_lines(self):
        self.assertEqual(self.line(V1, "pre.chiller.clean", 1, {"answer": "yes"}), "Chiller 1 clean: Yes")
        self.assertEqual(self.line(V1, "pre.chiller.empty", 2, {"answer": "no"}), "Chiller 2 empty and ready: No")
        self.assertEqual(self.line(V1, "pre.chiller.product", 1, {"answer": "Fresh"}), "Chiller 1 product: Fresh")
        self.assertEqual(self.line(V1, "pre.chiller.temp", 1, {"value": "6"}), "Chiller 1 product temperature: 6 °C")
        self.assertEqual(self.line(V1, "pre.ster", 1, {"number": "1", "value": "82"}), "Sterilizer reading 1: No. 1, 82 °C")
        self.assertEqual(self.line(V1, "pre.hw", 2, {"number": "2", "value": "41"}), "Hand-wash basin reading 2: No. 2, 41 °C")
        self.assertEqual(self.line(V1, "am.lot", 1, {"lot": "Lot 1", "insp": "12", "doa": "0", "dip": "0", "em": "0", "fit": "12"}),
                         "Lot 1: inspected 12, dead on arrival 0, dead in pen 0, emergency 0, fit 12")
        self.assertEqual(self.line(V1, "am.notifiable", 1, {"status": "none", "disease": ""}), "Notifiable disease: None")

    def test_yes_no_questions_use_the_form_label_without_hints_or_question_mark(self):
        self.assertEqual(self.line(V1, "pre.soap", 1, {"answer": "no"}), "Soap at all hand-wash basins: No")
        self.assertEqual(self.line(V1, "pre.floor", 1, {"answer": "yes"}), "Slaughter floor, all equipment clean: Yes")
        self.assertEqual(self.line(V1, "am.dead", 1, {"answer": "no"}), "Dead or dying in the pens: No")
        self.assertEqual(self.line(V2, "pre.facility", 1, {"answer": "yes"}), "Facility clean: Yes")
        self.assertEqual(self.line(V2, "pre.water_supply", 1, {"answer": "no"}), "Potable water available at the slaughter floor: No")

    def test_readings_decimal_comma_number_and_half_typed_rows(self):
        self.assertEqual(self.line(V2, "pre.ster", 2, {"number": "S2", "value": "83.5"}), "Sterilizer reading 2: No. S2, 83,5 °C")
        self.assertEqual(self.line(V1, "pre.chiller.temp", 2, {"value": "-12.5"}), "Chiller 2 product temperature: -12,5 °C")
        self.assertEqual(self.line(V2, "pre.ster", 1, {"number": "S1", "value": ""}), "Sterilizer reading 1: No. S1, reading not typed yet")
        self.assertEqual(self.line(V2, "pre.ster", 6, {"number": "", "value": ""}), "Sterilizer reading 6: empty row")
        self.assertEqual(self.line(V2, "pre.hw", 3, {"number": "", "value": "40"}), "Hand-wash basin reading 3: no number, 40 °C")

    def test_lots_by_their_own_number_with_every_field_named(self):
        lot = dict(V2_BASE["am.lot#1"], lot="Lot 1128-A", insp="36", fit="36")
        self.assertEqual(self.line(V2, "am.lot", 1, lot),
                         "Lot 1128-A: species Bovine, inspected 36, dead on arrival 0, dead in pen 0, emergency 0, last kill 0, fit 36, "
                         "permits present Yes, procedures followed Yes")
        lot2 = dict(lot, lot="R-17", species="Other", species_other="Ostrich", dip="1", fit="35", defects="One DIP, blood smear taken",
                    action="Vet called")
        self.assertEqual(self.line(V2, "am.lot", 2, lot2),
                         "Lot R-17: species Other (Ostrich), inspected 36, dead on arrival 0, dead in pen 1, emergency 0, last kill 0, fit 35, "
                         "permits present Yes, procedures followed Yes; defects: One DIP, blood smear taken; action taken: Vet called")
        self.assertEqual(self.line(V2, "am.lot", 3, dict(lot, lot="", insp="", species="", permits="")),
                         "Lot 3: species -, inspected -, dead on arrival 0, dead in pen 0, emergency 0, last kill 0, fit 36, permits present -, "
                         "procedures followed Yes")

    def test_notifiable_disease(self):
        self.assertEqual(W.answer_text(V2["am.notifiable"], {"status": "suspected", "disease": "Anthrax"}), "Suspected: Anthrax")
        self.assertEqual(W.answer_text(V2["am.notifiable"], {"status": "confirmed", "disease": "Lumpy Skin Disease"}), "Confirmed: Lumpy Skin Disease")
        self.assertEqual(W.answer_text(V2["am.notifiable"], {"status": "suspected", "disease": ""}), "Suspected (disease not named yet)")

    def test_cleared_answers_and_removed_lots(self):
        self.assertEqual(self.line(V1, "pre.chiller.temp", 1, None), "Chiller 1 product temperature: cleared")
        self.assertEqual(self.line(V2, "am.lot", 2, None), "Lot 2: removed")

    def test_a_correction_proposal_reads_like_a_stored_answer(self):
        self.assertEqual(W.answer_text(V1["pre.ster"], {"number": "2", "value": "84"}), "No. 2, 84 °C")
        self.assertEqual(W.answer_text(V1["pre.floor"], {"answer": "no"}), "No")

    def test_production_probe_entries_are_named_in_words_too(self):
        self.assertEqual(W.answer_line(None, 1, {"value": "120"}, "prod.count"), "Production count: 120")
        self.assertEqual(W.answer_line(None, 2, {"answer": "done"}, "prod.scheduled_check"), "Scheduled check 2: Done")

    def test_no_line_of_any_form_version_shows_a_computer_key_or_a_raw_value(self):
        samples = {"yes_no": [{"answer": "yes"}, {"answer": "no"}], "choice": [{"answer": "Fresh"}], "reading": [{"number": "3", "value": "82.5"}, {"value": "6"}],
                   "lot": [dict(V2_BASE["am.lot#1"])], "notifiable": [{"status": "none", "disease": ""}, {"status": "confirmed", "disease": "Anthrax"}]}
        for items in (V1, V2, V3):
            for key, item in items.items():
                for v in samples[item["kind"]] + [None]:
                    s = self.line(items, key, 2, v)
                    self.assertIsNone(KEYISH.search(s), s)
                    self.assertNotIn("(Yes = problem)", s)


class LedgerWordsTests(MorningCase):
    """Over the API: the ledger keeps its lines, their number and order, and adds each line in words."""

    def ledger(self):
        self.client.force_login(self.rm.user)
        return self.client.get(f"/api/v1/records/{self.rid}/ledger").json()

    def test_every_entry_line_is_in_words_and_the_technical_line_is_kept(self):
        self.decide("may")
        body = self.ledger()
        ev = body["events"]
        texts = [e["text"] or e["what"] for e in ev]                                         # as the website shows them
        self.assertEqual([e["chain_seq"] for e in ev], sorted(e["chain_seq"] for e in ev))
        for e in ev:
            if e["event_type"] == "entry":
                self.assertIsNone(KEYISH.search(e["text"]), e["text"])
                self.assertRegex(e["what"], r"^morning (pre|am)\.[a-z_.]+ #\d+: ")          # unchanged
            else:
                self.assertIsNone(e["text"])                         # a decision line is already in words: shown from "what", sent once
        for want in ("Chiller 1 clean: Yes", "Chiller 1 product: Fresh", "Chiller 1 product temperature: 6 °C", "Sterilizer reading 2: No. 2, 83 °C",
                     "Hand-wash basin reading 1: No. 1, 40 °C", "Soap at all hand-wash basins: Yes", "Dead or dying in the pens: No",
                     "Lot 1: inspected 12, dead on arrival 0, dead in pen 0, emergency 0, fit 12", "Notifiable disease: None"):
            self.assertIn(want, texts)
        self.assertRegex(texts[-1], r"^decision 1: MAY commence")
        self.assertTrue(body["chain_check"]["ok"])

    def test_a_held_change_and_its_card_are_in_words(self):
        seen = self.state()["last_chain_seq"]
        self.put("pre.floor", 1, {"answer": "no"})
        held = results(sync(self, self.insp2, self.dev2, [entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"}, base=seen)]))[0]
        self.assertEqual(held["outcome"], "held")
        texts = [e["text"] for e in self.ledger()["events"]]
        self.assertIn("Slaughter floor, all equipment clean: Yes [held for the regional manager]", texts)
        c = self.client.get("/api/v1/manager/conflicts").json()["conflicts"][0]
        self.assertEqual((c["what"], c["current"]["text"], c["held"]["text"]), ("Slaughter floor, all equipment clean", "No", "Yes"))
        self.assertEqual((c["held"]["value"], c["current"]["value"]), ({"answer": "yes"}, {"answer": "no"}))     # kept as it was
        self.client.post(f"/api/v1/manager/conflicts/{c['case_id']}/settle", {"outcome": "apply_held", "note": "Phoned both (test)"},
                         content_type="application/json")
        h = self.ledger()["history"][0]
        self.assertEqual((h["what"], h["old_text"], h["new_text"], h["route_text"]),
                         ("Slaughter floor, all equipment clean", "No", "Yes", "held change settled by the regional manager"))

    def test_a_correction_request_its_history_and_the_inspector_notification_are_in_words(self):
        self.decide("may")
        self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})
        req = self.send("correction.request", {"item_key": "pre.ster", "slot": 2, "proposed": {"number": "2", "value": "84"},
                                               "reason": "Typed 83 instead of 84 (test)"})[0]["request_id"]
        self.client.force_login(self.rm.user)
        c = self.client.get("/api/v1/manager/corrections").json()["corrections"][0]
        self.assertEqual((c["what"], c["current_text"], c["proposed_text"]), ("Sterilizer reading 2", "No. 2, 83 °C", "No. 2, 84 °C"))
        self.assertEqual((c["current"], c["proposed"]), ({"number": "2", "value": "83"}, {"number": "2", "value": "84"}))  # kept as it was
        self.assertEqual(self.client.post(f"/api/v1/manager/corrections/{req}/approve", {"note": "Paper copy (test)"},
                                          content_type="application/json").status_code, 200)
        body = self.ledger()
        h = body["history"][0]
        self.assertEqual((h["old"], h["new"]), ("2 83", "2 84"))                                  # kept as it was
        self.assertEqual((h["what"], h["old_text"], h["new_text"], h["route_text"]),
                         ("Sterilizer reading 2", "No. 2, 83 °C", "No. 2, 84 °C", "correction approved"))
        self.assertIn("Sterilizer reading 2: No. 2, 84 °C [by an approved correction]", [e["text"] for e in body["events"]])
        n = Notification.objects.get(person=self.insp1).text
        self.assertIn("Your correction of Sterilizer reading 2 (", n)
        self.assertIn(": No. 2, 83 °C became No. 2, 84 °C.", n)
        self.assertIsNone(KEYISH.search(n), n)


class LedgerWordsFollowTheDaysFormTests(FormV2DayCase):
    def test_each_day_is_written_with_its_own_form_version(self):
        self.fill_v2({"am.lot#1": dict(copy.deepcopy(V2_BASE["am.lot#1"]), lot="1128-A")})
        self.client.force_login(self.rm.user)
        v2 = [e["text"] for e in self.client.get(f"/api/v1/records/{self.rid}/ledger").json()["events"]]
        self.assertIn("Lot 1128-A: species Bovine, inspected 12, dead on arrival 0, dead in pen 0, emergency 0, last kill 0, fit 12, "
                      "permits present Yes, procedures followed Yes", v2)
        self.assertIn("Facility clean: Yes", v2)
        self.assertIn("Sterilizer reading 5: No. 5, 87 °C", v2)
        r = self.put("am.lot", 1, {"lot": "Lot 1", "insp": "12", "doa": "0", "dip": "0", "em": "0", "fit": "12"}, rid=self.v1_rid, fv=self.v1.pk)
        self.assertEqual(r["outcome"], "accepted", r)
        self.client.force_login(self.rm.user)
        v1 =[e["text"] for e in self.client.get(f"/api/v1/records/{self.v1_rid}/ledger").json()["events"]]
        self.assertEqual([t for t in v1 if t.startswith("Lot ")],
                         ["Lot 1: inspected 12, dead on arrival 0, dead in pen 0, emergency 0, fit 12"])     # a v1 lot has no species


class CorrectiveActionWordsTests(CaCase):
    def test_the_corrective_action_and_its_sign_off_name_the_reading_in_words(self):
        r, m = self.ca()
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(self.signoff(m["message_id"], recheck="83.5")["outcome"], "accepted")
        self.client.force_login(self.rm.user)
        ev = self.client.get(f"/api/v1/records/{self.rid}/ledger").json()["events"]
        by = {e["event_type"]: e for e in ev}
        self.assertEqual(by["corrective_action"]["text"],
                         "corrective action for Sterilizer reading 3 (No. 3, 80 °C): Element replaced (test) "
                         "(responsible: Maintenance, J. (abattoir, invented))")
        self.assertEqual(by["ca_signoff"]["text"], "corrective action completed, signed: Sterilizer reading 3; re-check 83,5 °C OK")
        self.assertIn("pre.ster #3", by["corrective_action"]["what"])                              # the technical line is kept
