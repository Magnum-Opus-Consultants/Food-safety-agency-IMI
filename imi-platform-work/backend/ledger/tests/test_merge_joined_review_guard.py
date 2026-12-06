"""Batch A part 2 integration (18 Nov 2026), merge hazard 1: ledger/0061 (A9) and ledger/0071 (A14) BOTH replace the database function
imi_guard_nc_review (0071 also imi_car_current_round). Merged side by side, whichever runs last silently wins. ledger/0102 re-creates both
with the two changes joined. These tests hold every earlier rule of the review guard IN THE DATABASE (raw SQL, the program bypassed), one
test per rule, plus the Fable-fix triggers that sit beside it (ledger/0090-0093). Invented data only."""
from django.db import DatabaseError

from ledger.models import NcReview

from .helpers import raw_sql
from .test_car_a9_rm_correction import A9Case
from .test_car_a14_vet_check import A14Case


class JoinedCase(A9Case, A14Case):
    def raw_review(self, number, who=None, outcome="accepted", round_no=1, without=False, text="", due=None):
        c = self.car(number)
        raw_sql("INSERT INTO ledger_ncreview (review_id, nc_id, record_id, message_id, reviewed_by_id, outcome, review_text, round_no,"
                " new_due_on, accepted_without_check, signature_png, content_hash, recorded_at) VALUES (gen_random_uuid(), %s, %s, %s, %s,"
                " %s, %s, %s, %s, %s, '\\x00', 'h', now())",
                (c["nc_id"], self.rid, self.receipt().pk, (who or self.rm).pk, outcome, text, round_no, due, without))

    def refused(self, *a, **kw):
        before = NcReview.objects.count()
        with self.assertRaises(DatabaseError):
            self.raw_review(*a, **kw)
        self.assertEqual(NcReview.objects.count(), before)

    def issued_replied(self, level):
        n = self.raise_nc(level=level, due_on=self.due)["car_number"]
        self.issue(n)
        self.reply(n)
        return n


class JoinedReviewGuardTests(JoinedCase):
    # ---- A9 (ledger/0061): the check-on-site rule reads the CORRECTED level ----
    def test_a9_minor_corrected_to_major_needs_an_effective_check_in_the_database(self):
        n = self.issued_replied("Minor")
        r = self.correct(n, level="Major", immediate_action="Line stopped (test)")
        self.assertEqual(r.status_code, 200, r.content)
        self.refused(n)                                                # raised Minor, now Major: no check -> refused

    def test_a9_major_corrected_to_minor_is_accepted_without_a_check_in_the_database(self):
        n = self.issued_replied("Major")
        self.assertEqual(self.correct(n, level="Minor").status_code, 200)
        self.raw_review(n)                                             # raised Major, now Minor: no check needed
        self.assertEqual(NcReview.objects.count(), 1)

    # ---- A14 (ledger/0071): the vet's checks count in the round and in "a Major needs an effective check" ----
    def test_a14_an_effective_vet_check_counts_for_the_acceptance_in_the_database(self):
        n = self.issued_replied("Major")
        self.refused(n)                                                # no check of any kind yet
        self.assertEqual(self.vet_check(n, True).status_code, 200)
        self.raw_review(n)
        self.assertEqual(NcReview.objects.count(), 1)

    def test_a14_a_vet_not_effective_starts_the_next_round_in_the_database(self):
        n = self.issued_replied("Major")
        self.assertEqual(self.vet_check(n, False, new_due_on=self.day(4)).status_code, 200)
        self.assertEqual(raw_sql("SELECT imi_car_current_round(%s)", (self.car(n)["nc_id"],))[0][0], 2)
        self.refused(n, outcome="closed_no_reply", round_no=1, text="x (test)")     # round 1 is over (IMI36)

    def test_a9_and_a14_together_minor_corrected_to_major_closed_on_the_vets_check(self):
        n = self.issued_replied("Minor")
        self.assertEqual(self.correct(n, level="Major", immediate_action="Line stopped (test)").status_code, 200)
        self.refused(n)
        self.assertEqual(self.vet_check(n, True).status_code, 200)
        self.raw_review(n)
        self.assertEqual(NcReview.objects.count(), 1)

    # ---- ledger/0041 rules kept in the joined body ----
    def test_0041_never_the_raiser_and_never_the_fsa_staff_recipient(self):
        n = self.ready_major(recipient_type="fsa_staff", recipient_person_id=str(self.rm.pk))
        self.check(n, True)
        self.refused(n, who=self.rm)                                   # the RM is the recipient (IMI34)
        self.refused(n, who=self.insp1)                                # the raiser (IMI31/IMI34)

    def test_0041_an_fsa_staff_car_is_closed_only_by_the_rm_or_the_imi_manager(self):
        n = self.ready_major(recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk))
        self.check(n, True)
        self.refused(n, who=self.arm)                                  # IMI31
        self.raw_review(n, who=self.rm)
        self.assertEqual(NcReview.objects.count(), 1)

    def test_0041_accepted_needs_a_reply_of_the_current_round(self):
        n = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.issue(n)
        self.refused(n)                                                # no reply (IMI37)

    def test_0041_without_check_only_on_an_fsa_staff_car_and_with_a_reason(self):
        n = self.ready_major()
        self.refused(n, without=True, text="nobody else can check (test)")          # abattoir CAR: never without a check
        s = self.ready_major(recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk))
        self.raw_review(s, without=True, text="nobody else can check (test)")
        self.assertEqual(NcReview.objects.count(), 1)

    def test_0041_a_closed_car_is_not_reviewed_again(self):
        n = self.issued_replied("Minor")
        self.raw_review(n)
        self.refused(n)                                                # IMI36

    # ---- the Fable-fix triggers beside it (ledger/0091, 0092) ----
    def test_fix_p3_2_returned_needs_a_reply_of_the_current_round(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.issue(n)
        self.refused(n, outcome="returned", text="x (test)", due=self.due)          # IMIF2

    def test_fix_p3_3_a_counting_inspector_check_before_the_issue_is_refused(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        with self.assertRaises(DatabaseError):                                       # IMIF3
            raw_sql("INSERT INTO ledger_nccheck (check_id, nc_id, record_id, done_on_record_id, message_id, entered_by_id, effective, note,"
                    " new_due_on, recheck_value, recheck_limit, recheck_direction, recheck_result, round_no, counts, flags, recorded_at)"
                    " VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, true, '', NULL, NULL, NULL, '', '', 1, true, '[]', now())",
                    (self.car(n)["nc_id"], self.rid, self.rid, self.receipt().pk, self.insp1.pk))
