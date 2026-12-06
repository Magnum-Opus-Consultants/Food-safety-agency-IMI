"""Fix batch 4 (19 Nov 2026), item 1: Fable re-check of 18 Nov, P3-1 (`car.py:209`).

The neutral words "the FSA-staff recipient is to be checked by the regional manager" were printed for ONE case only (the raiser named
himself as the FSA-staff recipient). A reader who learnt what the sentence stands for could then pair it with the register's N4 (the
raiser's name, read by every record reader) and know who the recipient is. Fix (Fable's second option): for a viewer who may not see the
staff name, the THREE recipient flags (raiser_is_recipient, recipient_person_unknown, recipient_not_on_list) all read the same one
sentence, so the sentence no longer marks the raiser case. The regional manager in scope and the IMI manager still read the plain words.
Invented people only."""
import json
import uuid

from .test_fable2_fix_p1_1_recipient_typed_lines import RAISER_FLAG, RecipientTypedLinesCase

SHARED = "the FSA-staff recipient is to be checked by the regional manager"
UNKNOWN = "the FSA-staff recipient named is not on the people list"
NOT_ON_LIST = "the FSA-staff recipient named is not (or no longer) an inspector or vet of this abattoir with a login"


class RecipientFlagsOneSentenceTests(RecipientTypedLinesCase):
    def three_cars(self):
        a = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(self.insp1.pk))
        b = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(uuid.uuid4()))
        c = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(self.rm.pk))
        self.assertIn("raiser_is_recipient", a["flags"])
        self.assertIn("recipient_person_unknown", b["flags"])
        self.assertIn("recipient_not_on_list", c["flags"])
        return a["car_number"], b["car_number"], c["car_number"]

    def test_the_record_state_reads_one_sentence_for_all_three_recipient_flags(self):
        ns = self.three_cars()
        flags = [self.car(n)["raise_flags"] for n in ns]
        for n, f in zip(ns, flags):
            with self.subTest(car=n):
                self.assertEqual([x for x in f if x != "due date not set"], [SHARED])
                for plain in (RAISER_FLAG, UNKNOWN, NOT_ON_LIST):
                    self.assertNotIn(plain, json.dumps(self.car(n)))
        self.assertEqual(flags[0], flags[1])          # the raiser case can no longer be told apart from the other two
        self.assertEqual(flags[0], flags[2])

    def test_the_ledger_view_reads_one_sentence_for_those_not_allowed_and_plain_words_for_the_rm_and_imi_manager(self):
        self.three_cars()
        for who in (self.arm, self.ho):
            with self.subTest(who=who.login_name):
                led = self.ledger(who)
                for plain in (RAISER_FLAG, UNKNOWN, NOT_ON_LIST):
                    self.assertNotIn(plain, led)
                self.assertEqual(led.count(SHARED), 3)
        for who in (self.rm, self.imi):
            with self.subTest(who=who.login_name):
                led = self.ledger(who)
                for plain in (RAISER_FLAG, UNKNOWN, NOT_ON_LIST):
                    self.assertIn(plain, led)
