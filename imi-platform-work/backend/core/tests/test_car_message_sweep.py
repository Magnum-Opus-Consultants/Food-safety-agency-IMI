"""Batch A part 1, item A15 (the part that needs no browser and no demo port): every NEW phone message type of the CAR, sent by every
kind of caller. Only an inspector of the abattoir (sync.morning, in scope) is accepted; an inspector of another abattoir is told
"wrong_abattoir"; every other role cannot use the phone route at all (403). The website routes are in test_permission_sweep.
The browser walks and the backup drill run only in the head agent's slot (brief 12, rule 1). Invented data only."""
import base64
import uuid

from people.models import Assignment, Device, Person

from ledger.tests.helpers import now_sa, results, sync
from ledger.tests.test_decisions import MorningCase

SIG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 200).decode()
CAR_TYPES = ["nc.issue", "nc.reply", "nc.receipt", "nc.check", "nc.due_change"]


class CarMessageSweep(MorningCase):
    def setUp(self):
        super().setUp()
        self.nc = self.send("nc.raise", {"area": "Lairage", "category": "c", "level": "Major", "description": "Sweep (test)",
                                         "immediate_action": "x (test)", "due_on": now_sa().date().isoformat()})[0]
        self.callers = {}
        for role, scope_type, scope in (("arm", "province", "PN"), ("rm", "province", "PN"), ("imi_manager", "national", ""),
                                        ("ho", "national", ""), ("veterinarian", "abattoir", "INV-A"), ("peo", "province", "PN"),
                                        ("caretaker", "national", "")):
            p = Person.create_with_user(f"sweep-{role}", f"sweep {role} (invented)", password=None)
            Assignment.objects.create(person=p, role_id=role, scope_type=scope_type, scope_value=scope)
            self.callers[role] = (p, Device.objects.create(person=p, label=f"phone {role}", token_hash=uuid.uuid4().hex + uuid.uuid4().hex[:32]))

    def payload(self, t):
        base = {"nc_id": self.nc["nc_id"]}
        return {"nc.issue": {**base, "recipient_type": "abattoir", "signature_png": SIG, "car_hash": "x"},
                "nc.reply": {**base, "root_cause": "r", "corrective_action": "c", "signed_on_paper": True},
                "nc.receipt": {**base, "signed_on_paper": True},
                "nc.check": {**base, "effective": True},
                "nc.due_change": {**base, "due_on": now_sa().date().isoformat(), "reason": "r"}}[t]

    def msg(self, t):
        return {"message_id": str(uuid.uuid4()), "type": t, "record_id": self.rid, "entered_at": now_sa().isoformat(timespec="seconds"),
                "payload": self.payload(t)}

    def test_every_car_message_by_every_caller(self):
        checked = 0
        for t in CAR_TYPES:
            for role, (p, dev) in self.callers.items():
                with self.subTest(type=t, role=role):
                    self.client.force_login(p.user)
                    from ledger.tests.helpers import body
                    res = self.client.post("/api/v1/sync", body(dev, [self.msg(t)]), content_type="application/json")
                    self.assertEqual(res.status_code, 403, (t, role, res.status_code))
                    checked += 1
            with self.subTest(type=t, role="inspector of another abattoir"):
                r = results(sync(self, self.insp3, self.dev3, [self.msg(t)]))[0]
                self.assertEqual(r["reason_code"], "wrong_abattoir")
            with self.subTest(type=t, role="inspector of the abattoir"):
                r = results(sync(self, self.insp2, self.dev2, [self.msg(t)]))[0]
                self.assertNotIn(r["reason_code"], ("wrong_abattoir", "unknown_message_type", "not_permitted"), (t, r))
        self.assertEqual(checked, len(CAR_TYPES) * 7)
