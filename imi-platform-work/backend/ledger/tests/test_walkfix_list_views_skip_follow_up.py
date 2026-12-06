"""Walk fix, 17 Nov 2026 (Mac): the phone's open-days list and the manager's day list do NOT build the Follow-up box.

Found by the browser walks of batch A part 1: A5 put the Follow-up box (every earlier CAR of the abattoir, about 9 database questions
each) into the day picture, and both lists build the full day picture for EVERY day they list. Neither list shows the box. On the shared
development database (136 earlier CARs, 50 open days) the phone's open-days list took more than 20 seconds (it was 0,77 s before batch A),
so a second phone could not join the day. The cost of a list must not grow with the abattoir's CAR history; the day's own picture (and the
Morning report) still carry the box, unchanged. Invented data only."""
import datetime
import uuid

from django.db import connection
from django.test.utils import CaptureQueriesContext

from ledger.models import DailyRecord

from .helpers import now_sa, record_id_for
from .test_car_a4_receipt_and_reply import A4Case


class ListViewsSkipFollowUpTests(A4Case):
    def setUp(self):
        super().setUp()
        y = now_sa().date() - datetime.timedelta(days=3)
        self.old = DailyRecord.objects.create(record_id=uuid.UUID(record_id_for(self.ab_a, y)), abattoir=self.ab_a, record_date=y,
                                              shift="Shift 1", form_version=self.v1, opened_by=self.insp1)
        self.today_rid = self.rid

    def earlier_cars(self, k):
        self.rid = str(self.old.pk)
        for _ in range(k):
            self.raise_nc(due_on=self.due)
        self.rid = self.today_rid

    def queries(self, who, path):
        self.client.force_login(who.user)
        self.client.get(path)                       # warm-up: the first call after a sign-in asks a few one-off questions
        with CaptureQueriesContext(connection) as q:
            r = self.client.get(path)
        self.assertEqual(r.status_code, 200, r.content[:200])
        return len(q), r.json()

    def test_the_lists_cost_the_same_with_1_or_6_earlier_cars(self):
        self.earlier_cars(1)
        od1, body = self.queries(self.insp1, "/api/v1/open-days")
        self.assertIn(self.today_rid, [d["record_id"] for d in body["open_days"]])
        mt1, body = self.queries(self.rm, "/api/v1/manager/today")
        self.assertIn(self.today_rid, [r["record_id"] for r in body["records"]])
        self.earlier_cars(5)
        od6, _ = self.queries(self.insp1, "/api/v1/open-days")
        mt6, _ = self.queries(self.rm, "/api/v1/manager/today")
        self.assertEqual(od6, od1, "the open-days list must not build the Follow-up box")
        self.assertEqual(mt6, mt1, "the manager's day list must not build the Follow-up box")

    def test_the_days_own_picture_and_the_report_still_carry_the_box(self):
        self.earlier_cars(2)
        box = self.state()["follow_up"]
        self.assertEqual(len(box["cars"]), 2)
        self.assertTrue(box["not_part_of_signed_morning"])
