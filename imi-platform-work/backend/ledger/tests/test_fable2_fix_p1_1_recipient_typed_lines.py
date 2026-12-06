"""Fable review part 2 (18 Nov 2026), P1-1: a line flagged "typed by the recipient" named the FSA staff member beside the flag, so the
system itself labelled a named person as the recipient of a CAR against FSA staff.

Louis, 16 Nov 2026 (second sheet, answer 4): the NAME of an FSA staff member on a CAR against him is seen only by those allowed on EVERY
route (the regional manager in scope and the IMI manager: car.STAFF_NAME_ROLES / car.may_see_staff_name). Everyone else sees "FSA staff".

Routes covered: the record state (the same for every phone and every reader: always hidden), the vet's list (vets only: hidden), the
managers' ledger view (hidden for the assistant regional manager and head office; shown to the regional manager in scope and the IMI
manager). The raise flag "the raiser named himself or herself as the FSA-staff recipient" is handled the same way: beside the register's
N4 (the raiser's name, read by every record reader) it named the recipient too. Invented people only."""
import json

from people.models import Person

from .helpers import person
from .test_car_a14_vet_check import A14Case

RAISER_FLAG = "the raiser named himself or herself as the FSA-staff recipient"


class RecipientTypedLinesCase(A14Case):
    def setUp(self):
        super().setUp()
        self.vet_b = person("vet-b14", [("veterinarian", "abattoir", "INV-A")])          # another vet of the same abattoir

    def vet_staff_car(self):
        """A Major CAR against vet A (picked from the list), issued and replied; vet A then checks his own CAR on the vet page."""
        n = self.ready_major(recipient_type="fsa_staff", recipient_person_id=str(self.vet_a.pk))
        r = self.vet_check(n, True, who=self.vet_a)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(r.json()["counts"])
        self.assertIn("typed_by_recipient", r.json()["flags"])
        return n

    def ledger(self, who):
        self.client.force_login(who.user)
        r = self.client.get(f"/api/v1/records/{self.rid}/ledger")
        self.assertEqual(r.status_code, 200, (who.login_name, r.content))
        return json.dumps(r.json()["events"])


class VetRecipientTests(RecipientTypedLinesCase):
    def test_the_record_state_never_names_the_vet_beside_typed_by_the_recipient(self):
        n = self.vet_staff_car()
        c = self.car(n)
        line = c["vet_checks"][0]
        self.assertIn("typed by the recipient: does not count", line["flag_texts"])
        self.assertEqual(line["vet"], "FSA staff")
        self.assertNotIn(self.vet_a.display_name, json.dumps(c))
        self.assertNotIn(self.vet_a.display_name, json.dumps(self.state()))

    def test_another_vet_of_the_abattoir_reads_no_name_on_his_list(self):
        n = self.vet_staff_car()
        res = self.vet_list(self.vet_b)
        self.assertEqual(res.status_code, 200)
        row = next(c for c in res.json()["cars"] if c["car_number"] == n)
        self.assertEqual(row["vet_checks"][0]["vet"], "FSA staff")
        self.assertNotIn(self.vet_a.display_name, res.content.decode())

    def test_the_ledger_view_names_him_only_to_the_rm_in_scope_and_the_imi_manager(self):
        self.vet_staff_car()
        for who in (self.rm, self.imi):
            with self.subTest(who=who.login_name):
                self.assertIn(self.vet_a.display_name, self.ledger(who))
        for who in (self.arm, self.ho):
            with self.subTest(who=who.login_name):
                body = self.ledger(who)
                self.assertNotIn(self.vet_a.display_name, body)
                self.assertIn("check on site by the vet (FSA staff)", body)

    def test_a_vet_check_not_by_the_recipient_still_shows_the_vets_name(self):
        n = self.ready_major(recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk))
        self.assertTrue(self.vet_check(n, True, who=self.vet_b).json()["counts"])
        c = self.car(n)
        self.assertEqual(c["vet_checks"][0]["vet"], self.vet_b.display_name)
        self.assertIn(self.vet_b.display_name, self.ledger(self.arm))


class InspectorRecipientTests(RecipientTypedLinesCase):
    def test_his_own_reply_and_check_carry_no_name_in_the_record_state(self):
        n = self.raised_and_issued("fsa_staff", person=self.insp2)
        mine = self.reply(n, who=self.insp2, dev=self.dev2)
        self.assertIn("typed_by_recipient", mine["flags"])
        self.assertTrue(self.reply(n)["counts"])                                   # insp1 types it: counts
        chk = self.check(n, True, who=self.insp2, dev=self.dev2)
        self.assertIn("typed_by_recipient", chk["flags"])
        c = self.car(n)
        r = next(x for x in c["replies"] if x["reply_id"] == mine["reply_id"])
        self.assertEqual(r["entered_by"], "FSA staff")
        k = next(x for x in c["checks"] if x["check_id"] == chk["check_id"])
        self.assertEqual(k["by"], "FSA staff")
        self.assertNotIn(self.insp2.display_name, json.dumps(c))
        # a line typed by someone else keeps its author's name
        other = next(x for x in c["replies"] if x["reply_id"] != mine["reply_id"])
        self.assertEqual(other["entered_by"], self.insp1.display_name)


class RaiserFlagTests(RecipientTypedLinesCase):
    def raiser_named_himself(self):
        r = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(self.insp1.pk))
        self.assertIn("raiser_is_recipient", r["flags"])
        return r["car_number"]

    def test_the_raiser_flag_is_never_next_to_the_raisers_name_for_those_not_allowed(self):
        n = self.raiser_named_himself()
        row = next(x for x in self.register(self.arm).json()["rows"] if x["N2"] == n)
        self.assertEqual(row["N4"], self.insp1.display_name)                       # the register names the raiser to every reader
        self.assertNotIn(RAISER_FLAG, json.dumps(self.car(n)))                    # so the record state may not say he is the recipient
        for who in (self.arm, self.ho):
            with self.subTest(who=who.login_name):
                self.assertNotIn(RAISER_FLAG, self.ledger(who))
        for who in (self.rm, self.imi):
            with self.subTest(who=who.login_name):
                self.assertIn(RAISER_FLAG, self.ledger(who))
        self.assertIn("the FSA-staff recipient is to be checked by the regional manager", self.car(n)["raise_flags"])
