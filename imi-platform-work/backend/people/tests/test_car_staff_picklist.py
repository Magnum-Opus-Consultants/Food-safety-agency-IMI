"""Batch A part 2, PICKLIST (Louis, 17 Nov 2026: "yes" to a pick list of that abattoir's FSA people on the phone's Raise screen).

Why: part 1's walks showed the phone could not link an FSA-staff CAR to the person (`recipient_person`), and Louis's protections for
FSA staff (cannot close or review his own CAR, his own reply does not count, name only for those allowed, in-app line) work only then.

Tested here:
- the read route `GET /api/v1/phone/fsa-people` gives the signed-in INSPECTOR the FSA people of HIS abattoir(s) only: inspectors and
  vets with a login, a current assignment to that abattoir, active; never the caller himself; id, display name and role ONLY
  (no login name, no e-mail, no phone number);
- every other role, another abattoir, a signed-out caller and a malformed abattoir id are refused;
- a raise naming a person who is not (or no longer) on that list when the message ARRIVES is stored and flagged, never refused
  (the part 1 rule: a raise is never refused for its recipient). Invented data only."""
import datetime
import uuid

from django.test import TestCase
from django.utils import timezone

from ledger.models import NcDetail
from ledger.tests.helpers import make_world, person
from ledger.tests.test_car_a1_raise_details import A1Case
from people.auth import new_phone_session
from people.models import Assignment, Person

URL = "/api/v1/phone/fsa-people"


def staff_world(tc):
    make_world(tc)
    tc.vet_a = person("vet-a", [("veterinarian", "abattoir", "INV-A")])
    tc.vet_c = person("vet-c", [("veterinarian", "abattoir", "INV-C")])
    tc.vet_nl = Person.create_with_user("vet-nl", "vet-nl (invented, no login)", password=None, has_login=False)
    Assignment.objects.create(person=tc.vet_nl, role_id="veterinarian", scope_type="abattoir", scope_value="INV-A")
    tc.gone = person("insp-gone", [("inspector", "abattoir", "INV-A")])
    Person.objects.filter(pk=tc.gone.pk).update(active=False)
    tc.ended = Person.create_with_user("insp-ended", "insp-ended (invented)", password=None)
    yesterday = timezone.localdate() - datetime.timedelta(days=1)
    Assignment.objects.create(person=tc.ended, role_id="inspector", scope_type="abattoir", scope_value="INV-A",
                              valid_from=yesterday - datetime.timedelta(days=30), valid_to=yesterday)
    tc.later = Person.create_with_user("insp-later", "insp-later (invented)", password=None)
    Assignment.objects.create(person=tc.later, role_id="inspector", scope_type="abattoir", scope_value="INV-A",
                              valid_from=timezone.localdate() + datetime.timedelta(days=3))


class PickListRouteTests(TestCase):
    def setUp(self):
        staff_world(self)

    def get(self, who, query=""):
        self.client.logout()
        if who is not None:
            self.client.force_login(who.user)
        return self.client.get(URL + query)

    def test_the_inspector_gets_his_abattoirs_inspectors_and_vets_never_himself(self):
        r = self.get(self.insp1)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r["Cache-Control"], "no-store")
        lists = r.json()["abattoirs"]
        self.assertEqual(set(lists), {str(self.ab_a.pk)})                       # his own abattoir only (INV-C is not his)
        got = {x["person_id"]: x for x in lists[str(self.ab_a.pk)]}
        self.assertEqual(set(got), {str(self.insp2.pk), str(self.vet_a.pk)})
        self.assertEqual(got[str(self.insp2.pk)]["role"], "inspector")
        self.assertEqual(got[str(self.vet_a.pk)]["role"], "veterinarian")
        self.assertEqual(got[str(self.insp2.pk)]["display_name"], "insp2 (invented)")

    def test_only_id_name_and_role_leave_the_server(self):
        r = self.get(self.insp1).json()
        self.assertEqual(set(r), {"abattoirs", "fetched_at", "person_id"})
        self.assertEqual(r["person_id"], str(self.insp1.pk))                     # the caller's own id: the phone keeps the list per person
        for rows in r["abattoirs"].values():
            for x in rows:
                self.assertEqual(set(x), {"person_id", "display_name", "role"})
        self.assertNotIn("@", str(r))                                            # no e-mail address of anyone

    def test_people_who_are_not_eligible_are_left_out(self):
        ids = {x["person_id"] for x in self.get(self.insp1).json()["abattoirs"][str(self.ab_a.pk)]}
        for p in (self.insp1, self.insp3, self.vet_c, self.vet_nl, self.gone, self.ended, self.later, self.rm, self.arm, self.imi, self.peo):
            self.assertNotIn(str(p.pk), ids, p.login_name)

    def test_a_person_with_two_roles_at_the_abattoir_is_listed_once(self):
        Assignment.objects.create(person=self.insp2, role_id="veterinarian", scope_type="abattoir", scope_value="INV-A")
        rows = [x for x in self.get(self.insp1).json()["abattoirs"][str(self.ab_a.pk)] if x["person_id"] == str(self.insp2.pk)]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["role"], "inspector, veterinarian")

    def test_the_inspector_of_the_other_abattoir_sees_only_his(self):
        lists = self.get(self.insp3).json()["abattoirs"]
        self.assertEqual(set(lists), {str(self.ab_c.pk)})
        self.assertEqual({x["person_id"] for x in lists[str(self.ab_c.pk)]}, {str(self.vet_c.pk)})

    def test_one_abattoir_asked_for_in_scope_and_out_of_scope(self):
        r = self.get(self.insp1, f"?abattoir_id={self.ab_a.pk}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(set(r.json()["abattoirs"]), {str(self.ab_a.pk)})
        self.assertEqual(self.get(self.insp1, f"?abattoir_id={self.ab_c.pk}").status_code, 403)       # not his abattoir
        self.assertEqual(self.get(self.insp1, f"?abattoir_id={uuid.uuid4()}").status_code, 403)        # unknown: same answer, nothing told
        self.assertEqual(self.get(self.insp1, "?abattoir_id=not-a-uuid").status_code, 422)

    def test_every_other_role_and_a_signed_out_caller_are_refused(self):
        for p in (self.rm, self.rm_s, self.arm, self.imi, self.peo, self.vet_a, self.vet_nl, self.gone, self.ended):
            self.assertIn(self.get(p).status_code, (401, 403), p.login_name)
        self.assertIn(self.get(None).status_code, (401, 403))

    def test_the_phone_token_works(self):
        _, tok = new_phone_session(self.insp1, "phone (test)")
        self.client.logout()
        r = self.client.get(URL, HTTP_AUTHORIZATION=f"Bearer {tok}", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(r.status_code, 200)
        self.assertIn(str(self.insp2.pk), str(r.json()))

    def test_only_get_is_allowed(self):
        self.client.force_login(self.insp1.user)
        self.assertEqual(self.client.post(URL, {}, content_type="application/json").status_code, 405)


class PickListRaiseFlagTests(A1Case):
    """A person picked on the phone may have left the list by the time the message arrives (offline raise): stored and flagged."""

    def setUp(self):
        super().setUp()
        self.vet_a = person("vet-a", [("veterinarian", "abattoir", "INV-A")])

    def test_a_person_on_the_list_is_linked_with_no_flag(self):
        for p in (self.insp2, self.vet_a):
            r = self.raise_nc(recipient_type="fsa_staff", recipient_person_id=str(p.pk))
            self.assertEqual(r["outcome"], "accepted", r)
            self.assertNotIn("recipient_not_on_list", r["flags"])
        self.assertEqual({d.recipient_person for d in NcDetail.objects.all()}, {self.insp2, self.vet_a})

    def test_a_person_no_longer_on_the_list_is_stored_and_flagged_never_refused(self):
        yesterday = timezone.localdate() - datetime.timedelta(days=1)
        Assignment.objects.filter(person=self.insp2).update(valid_from=yesterday - datetime.timedelta(days=10), valid_to=yesterday)
        r = self.raise_nc(recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk))
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertIn("recipient_not_on_list", r["flags"])
        self.assertEqual(NcDetail.objects.get().recipient_person, self.insp2)        # kept: the protections still bind him

    def test_a_person_switched_off_or_of_another_abattoir_is_flagged(self):
        Person.objects.filter(pk=self.insp2.pk).update(active=False)
        r1 = self.raise_nc(recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk))
        r2 = self.raise_nc(recipient_type="fsa_staff", recipient_person_id=str(self.insp3.pk))
        r3 = self.raise_nc(recipient_type="fsa_staff", recipient_person_id=str(self.rm.pk))       # a manager: never on the phone's list
        for r in (r1, r2, r3):
            self.assertEqual(r["outcome"], "accepted", r)
            self.assertIn("recipient_not_on_list", r["flags"])
        self.assertEqual(NcDetail.objects.count(), 3)

    def test_the_raiser_himself_keeps_part_1s_flag_only(self):
        r = self.raise_nc(recipient_type="fsa_staff", recipient_person_id=str(self.insp1.pk))
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertIn("raiser_is_recipient", r["flags"])
        self.assertNotIn("recipient_not_on_list", r["flags"])

    def test_an_unknown_person_keeps_part_1s_flag_only(self):
        r = self.raise_nc(recipient_type="fsa_staff", recipient_person_id=str(uuid.uuid4()))
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertIn("recipient_person_unknown", r["flags"])
        self.assertNotIn("recipient_not_on_list", r["flags"])

    def test_the_flag_reads_in_plain_words_without_a_name(self):
        from ledger.car import FLAG_TEXT
        self.assertIn("recipient_not_on_list", FLAG_TEXT)
        self.assertNotIn("_", FLAG_TEXT["recipient_not_on_list"])
