"""A hands-on run of the API over real HTTP, against a running server (default http://127.0.0.1:3470).

Uses the invented people of `seed_invented`; the password is read from IMI_SEED_PASSWORD in THIS shell and never printed.
Opens a new shift each run (so it never collides with an earlier day) and walks the red meat Morning:
whole morning, may NOT commence, a Critical non-conformance, MAY refused, release, resolution, MAY, the report.
Run:  IMI_SEED_PASSWORD=... python3 scripts/smoke_api.py
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.request
import uuid

BASE = os.environ.get("IMI_BASE", "http://127.0.0.1:3470") + "/api/v1/"
SA = datetime.timezone(datetime.timedelta(hours=2))
NS = uuid.UUID("6f1d3a0e-5b7c-5e7a-9c43-1e2f0a9b8c7d")
VEC = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "shared", "rules-vectors.json"), encoding="utf-8"))


def call(path, data=None, tok=None, method=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(data).encode() if data is not None else None,
                                 method=method or ("POST" if data is not None else "GET"),
                                 headers={"Content-Type": "application/json", "X-IMI-Phone-Page": "2",       # fix batch 8: the phone page mark
                                          **({"Authorization": "Bearer " + tok} if tok else {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main():
    pw = os.environ["IMI_SEED_PASSWORD"]
    st, lg = call("auth/login", {"login_name": "insp1", "password": pw, "client": "phone", "device_label": "smoke"})
    assert st == 200, (st, lg)
    tok, dev = lg["token"], lg["device_id"]
    st, su = call("setup", tok=tok)
    ab = su["abattoirs"][0]
    fv = su["forms"]["RM-MORNING"]["form_version_id"]
    now = datetime.datetime.now(SA)
    shift = "Smoke " + now.strftime("%H%M%S")
    rid = str(uuid.uuid5(NS, f"{ab['abattoir_id']}|{now.date().isoformat()}|{shift}"))

    def send(mtype, payload):
        m = {"message_id": str(uuid.uuid4()), "type": mtype, "record_id": rid, "form_version_id": fv,
             "entered_at": datetime.datetime.now(SA).isoformat(timespec="seconds"), "payload": payload}
        st, body = call("sync", {"device_id": dev, "device_time": datetime.datetime.now(SA).isoformat(timespec="seconds"), "messages": [m]}, tok)
        assert st == 200, (st, body)
        r = body["results"][0]
        return r

    out = []
    out.append(("day.open", send("day.open", {"abattoir_id": ab["abattoir_id"], "record_date": now.date().isoformat(), "shift": shift})["outcome"]))
    def facts():
        return call(f"records/{rid}/state", tok=tok)[1]["facts_hash"]

    bad = 0
    for k, v in VEC["base_day"]["values"].items():
        item, _, slot = k.rpartition("#")
        bad += send("entry.set", {"item_key": item, "slot": int(slot), **v})["outcome"] != "accepted"
    out.append(("whole morning, entries refused", bad))
    r = send("entry.set", {"item_key": "prod.count", "slot": 1, "value": "3"})
    out.append(("Production before any decision", r["outcome"], r["warnings"]))
    for step, mtype, payload in [
        ("may NOT commence", "decision.record", {"verdict": "not", "reasons": "Smoke test reasons (invented)"}),
        ("Production under the instruction", "entry.set", {"item_key": "prod.count", "slot": 1, "value": "4"}),
        ("Critical NC", "nc.raise", {"area": "Slaughter floor", "category": "Hygiene", "level": "Critical", "description": "Smoke (invented)",
                                     "immediate_action": "Stopped (invented)"}),
        ("MAY before the resolution (R10; an open Critical gates nothing)", "decision.record", {"verdict": "may", "reasons": "x", "phone_facts_hash": facts()}),
    ]:
        r = send(mtype, payload)
        out.append((step, r["outcome"], r["reason_code"]))
        if mtype == "nc.raise":
            hold = r["hold_id"]
            out.append(("CAR number", r["car_number"]))
    out.append(("resolution (the Critical is still open: nothing waits for its release)", send("resolution.record", {"text": "Fixed and re-inspected (invented)"})["outcome"]))
    out.append(("MAY", send("decision.record", {"verdict": "may", "reasons": "Fixed (invented)", "phone_facts_hash": facts()})["outcome"]))
    out.append(("release (optional, written reasons)", send("line.release", {"hold_id": hold, "reason": "Fixed (invented)"})["outcome"]))
    r = send("entry.set", {"item_key": "prod.count", "slot": 1, "value": "5"})
    out.append(("Production after MAY", r["outcome"], r["warnings"]))
    st, rep = call(f"records/{rid}/morning-report", tok=tok)
    out.append(("report", st, rep.get("decision", {}).get("verdict"), len(rep.get("history", []))))
    for extra in EXTRA_STEPS:
        out.extend(extra(send, call, tok, rid))
    call("auth/logout", {}, tok)
    for line in out:
        print(" | ".join(str(x) for x in line))


EXTRA_STEPS = []

if __name__ == "__main__":
    sys.exit(main())
