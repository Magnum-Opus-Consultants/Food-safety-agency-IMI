"""Shared test set-up for the ledger items: invented abattoirs, people, a device, the v1 form, message builders."""
import datetime
import hashlib
import json
import uuid
from pathlib import Path

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from formdefs.loader import load_form_file, publish
from people.models import Abattoir, Assignment, Device, Person, SlaughterLine

V1_FILE = Path(settings.BASE_DIR) / "formdefs" / "data" / "RM-MORNING-v1.json"
SA = datetime.timezone(datetime.timedelta(hours=2))
BASE_VALUES = json.loads((Path(settings.BASE_DIR).parent / "shared" / "rules-vectors.json").read_text(encoding="utf-8"))["base_day"]["values"]


def make_world(tc):
    """Attach to the test case: v1 form, abattoirs A (2 chillers, province N), C (province S), people and devices."""
    tc.v1 = publish(load_form_file(V1_FILE))
    tc.ab_a = Abattoir.objects.create(code="INV-A", name="A (invented)", species_group="red_meat", province="PN", tier="low", chiller_count=2)
    tc.ab_c = Abattoir.objects.create(code="INV-C", name="C (invented)", species_group="red_meat", province="PS", tier="low", chiller_count=2)
    # Production (spec 29 Nov 2026): an entry names its line by line_no, so each abattoir has its Line 1 (as seed_invented gives them)
    SlaughterLine.objects.create(abattoir=tc.ab_a, name="Line 1", species=["Cattle", "Sheep"])
    SlaughterLine.objects.create(abattoir=tc.ab_c, name="Line 1", species=["Cattle"])
    tc.insp1 = person("insp1", [("inspector", "abattoir", "INV-A")])
    tc.insp2 = person("insp2", [("inspector", "abattoir", "INV-A")])
    tc.insp3 = person("insp3", [("inspector", "abattoir", "INV-C")])
    tc.arm = person("arm1", [("arm", "province", "PN")])
    tc.rm = person("rm1", [("rm", "province", "PN")])
    tc.rm_s = person("rm2", [("rm", "province", "PS")])
    tc.imi = person("imi1", [("imi_manager", "national", "")])
    tc.peo = person("peo1", [("peo", "province", "PN")])
    tc.dev1 = Device.objects.create(person=tc.insp1, label="phone 1", token_hash=uuid.uuid4().hex + uuid.uuid4().hex[:32])
    tc.dev2 = Device.objects.create(person=tc.insp2, label="phone 2", token_hash=uuid.uuid4().hex + uuid.uuid4().hex[:32])
    tc.dev3 = Device.objects.create(person=tc.insp3, label="phone 3", token_hash=uuid.uuid4().hex + uuid.uuid4().hex[:32])


def person(login, roles):
    p = Person.create_with_user(login, f"{login} (invented)", password=None)
    for r, st, sv in roles:
        Assignment.objects.create(person=p, role_id=r, scope_type=st, scope_value=sv)
    return p


def now_sa():
    return timezone.now().astimezone(SA)


def iso(dt):
    return dt.isoformat(timespec="seconds")


def record_id_for(abattoir, date, shift="Shift 1"):
    from ledger.ids import record_id
    return str(record_id(abattoir.abattoir_id, date, shift))


def msg(mtype, record, payload, form_version=None, entered=None, base=None, urgent=False, mid=None):
    m = {"message_id": mid or str(uuid.uuid4()), "type": mtype, "record_id": str(record), "entered_at": iso(entered or now_sa()),
         "base_chain_seq": base, "urgent": urgent, "payload": payload}
    if form_version is not None:
        m["form_version_id"] = str(form_version)
    return m


def open_msg(tc, abattoir=None, date=None, shift="Shift 1", form_version=None):
    ab = abattoir or tc.ab_a
    date = date or now_sa().date()
    return msg("day.open", record_id_for(ab, date, shift),
               {"abattoir_id": str(ab.abattoir_id), "record_date": date.isoformat(), "shift": shift},
               form_version=form_version or tc.v1.pk)


def entry_msg(tc, record, item_key, slot, value, form_version=None, base=None, mid=None):
    return msg("entry.set", record, {"item_key": item_key, "slot": slot, **value}, form_version=form_version or tc.v1.pk, base=base, mid=mid)


# One valid Production message per item key (spec 29 Nov 2026), as (slot, data), for abattoir A (tier low, Line 1: Cattle, Sheep).
PROD_VALID = {
    "prod.count": (101, {"line": 1, "species": "Cattle", "head": 12}),
    "prod.carcass_condemnation": (1, {"line": 1, "species": "Cattle", "none": True}),
    "prod.offal_condemnation": (1, {"line": 1, "species": "Cattle", "none": True}),
    "prod.post_mortem_done": (1, {"line": 1, "answer": "yes"}),
    "prod.scheduled_check": (101, {"line": 1, "check": "ster1", "ok": "yes", "value": 84.0}),    # needs a medium abattoir
    "prod.stun_to_bleed": (1, {"species": "Cattle", "seconds": 45.2, "source": "timer"}),
    "prod.bleeding": (1, {"species": "Cattle", "value": 9, "unit": "minutes"}),
    "prod.detained": (1, {"carcass_no": "112", "species": "Cattle", "reason": "Lesions in the liver, for the vet (test)"}),
    "prod.notifiable": (1, {"status": "none", "disease": ""}),
    "prod.complete": (1, {"done": True}),
}


def prod_msg(tc, record, item_key, slot=None, data="valid", **kw):
    """An entry.set message with the Production payload {"item_key", "slot", "data"}; data defaults to the valid example of that key."""
    s, d = PROD_VALID.get(item_key, (1, None))
    return entry_msg(tc, record, item_key, s if slot is None else slot, {"data": d if data == "valid" else data}, **kw)


def full_morning_msgs(tc, record, overrides=None):
    vals = dict(BASE_VALUES)
    vals.update(overrides or {})
    out = []
    for k, v in vals.items():
        if v is None:
            continue
        item, _, slot = k.rpartition("#")
        out.append(entry_msg(tc, record, item, int(slot), v))
    return out


def body(device, messages, device_time=None):
    return {"device_id": str(device.device_id), "device_time": iso(device_time or now_sa()), "app_version": "test", "messages": messages}


def sync(tc, user_person, device, messages, device_time=None):
    tc.client.force_login(user_person.user)
    res = tc.client.post("/api/v1/sync", body(device, messages, device_time), content_type="application/json")
    return res


def results(res):
    assert res.status_code == 200, (res.status_code, res.content[:300])
    return res.json()["results"]


def raw_sql(sql, params=()):
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description is not None else None


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()
