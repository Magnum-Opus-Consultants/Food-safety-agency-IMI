"""Fix batch 7, P2-1 (Fable read-only review, 23 Nov 2026), from the inspector's side of the glass: a phone that still holds what the
OLDER phone code kept (the login name as the owner of the outbox, the days and the staff list, and in the sign-in) is updated.

Inspector A (insp1) leaves one answer unsent. The phone's store is then put back into the older code's shape (owner = login name), with
one more unsent message of another, older sign-in whose login name is an (invented) ID number. On the next opening:
- no login name is left in the store (fingerprints only), the ID number appears nowhere, and A's unsent answer is still waiting;
- the line for the other sign-in shows only the last 4 digits;
- with signal again, A's answer goes out under A's name (his sign-in still works);
- A signs in again after the PIN was typed wrong five times: his work is claimed under his person id, no fingerprint of his is left.
Invented data only; no full ID number is printed. Build first: sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_fix7_phone_owner_migration.py"""
import datetime
import json
import re
import secrets

from harness import NX, PW, SA, Servers, check, django, finish, watch_outside
from staff_pick import person_id
from test_codex_f1_shared_phone import idb_get
from test_phone_page import PIN, has, tap, txt, type_in, wait_text

ID_NO = "8001015009087"        # invented (a well-known sample number); never printed

TO_OLD_SHAPE = """([pk, login, idno]) => new Promise((res, rej) => { const q = indexedDB.open('imi-phone'); q.onsuccess = () => {
  const st = q.result.transaction('kv', 'readwrite').objectStore('kv');
  const g = (k) => new Promise((r) => { const x = st.get(k); x.onsuccess = () => r(x.result); });
  Promise.all(['auth', 'outbox', 'daysBy', 'staffList', 'setup'].map(g)).then(([a, o, by, sl, su]) => {
    const re = (x) => (x && x.owner === pk ? (() => { const { ownerLabel, ...y } = x; return { ...y, owner: login }; })() : x);
    o.items = o.items.map(re);
    o.items.push({ message_id: crypto.randomUUID(), type: 'entry.set', record_id: 'older-sign-in-record', form_version_id: 'x', entered_at: new Date().toISOString(),
                   base_chain_seq: null, payload: { item_key: 'pre.floor', slot: 1, answer: 'yes' }, urgent: false, owner: idno });
    const nby = {}; for (const [k, v] of Object.entries(by || {})) nby[k === pk ? login : k] = v;
    st.put({ token: a.token, device_id: a.device_id, person: { display_name: a.person.display_name, login_name: login } }, 'auth');
    st.put(o, 'outbox'); st.put(nby, 'daysBy');
    if (sl) st.put({ ...sl, login }, 'staffList');
    if (su) st.put({ ...su, person: { ...su.person, login_name: login } }, 'setup');      // the older server's set-up copy (fix batch 8, P3-2)
    st.delete('ownerSalt');
    st.transaction.oncomplete = () => res(true); st.transaction.onerror = () => rej(st.transaction.error);
  }); }; })"""


def no_digit_run(text):
    """No piece of 6 or more digits of the ID number anywhere (tokens, hashes and CAR numbers hold digit runs of their own)."""
    return not any(ID_NO[i:i + 6] in text for i in range(len(ID_NO) - 5))


def no_labels(ob):
    """The outbox without the labels shown to another person (an ordinary login name may be its own hint, as on the server)."""
    return {**ob, "items": [{k: v for k, v in x.items() if k != "ownerLabel"} for x in ob["items"]]}


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        shift = "F7 " + datetime.datetime.now(SA).strftime("%H%M%S") + secrets.token_hex(2)
        ka = "p:" + person_id("insp1")
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            watch_outside(p)
            errs = []
            p.on("pageerror", lambda e: errs.append(str(e)))

            def sign_in(login):
                type_in(p, "ph-login", login)
                type_in(p, "ph-password", PW)
                tap(p, "ph-login-go")
                p.wait_for_selector('[data-testid="pin-set"]')
                type_in(p, "pin1", PIN)
                type_in(p, "pin2", PIN)
                tap(p, "pin-go")
                p.wait_for_selector('[data-testid="status"]')
                p.wait_for_timeout(1200)

            def unlock():
                p.reload()
                p.wait_for_selector('[data-testid="pin-check"]')
                type_in(p, "pin1", PIN)
                tap(p, "pin-go")
                p.wait_for_selector('[data-testid="status"]')
                p.wait_for_timeout(1200)

            def kept():
                return {k: idb_get(p, k) for k in ("auth", "daysBy", "outbox", "staffList", "setup")}

            p.goto(f"http://127.0.0.1:{NX}/phone")
            p.wait_for_selector('[data-testid="phone-signin"]')
            sign_in("insp1")
            p.wait_for_selector('[data-testid="open-day"]')
            p.fill('[data-testid="shift"]', shift)
            tap(p, "ab-INV-A")
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            tap(p, "part-morning")
            p.route("**/api/v1/sync", lambda route: route.abort())
            tap(p, "yn-pre.soap-no")
            wait_text(p, "waiting", "1 waiting")
            check("the new phone code keeps A's work under his person id", ka in (idb_get(p, "daysBy") or {}))

            # ---- the store is put back into the OLDER code's shape (as a phone updated today would hold it)
            # the phone page is left first (to the health page of the same server): a phone page still open would write its own
            # picture back over the store after the change (its retry timer), which made this walk fail now and then
            p.wait_for_timeout(1500)
            p.goto(f"http://127.0.0.1:{NX}/")
            p.wait_for_timeout(500)
            p.evaluate(TO_OLD_SHAPE, [ka, "insp1", ID_NO])
            old = json.dumps(kept())
            check("the older shape is in place (login name as owner and in the sign-in; an ID-number owner)",
                  '"insp1"' in old and "login_name" in old and ID_NO in old)

            # ---- the page opens with the new code: the store is turned, nothing unsent is lost
            p.goto(f"http://127.0.0.1:{NX}/phone")
            unlock()
            now = kept()
            text = json.dumps(now)
            owners = [x.get("owner") for x in now["outbox"]["items"]]
            check("no login name is left as an owner or a key, and the sign-in keeps no login_name",
                  '"insp1"' not in json.dumps([now["daysBy"], no_labels(now["outbox"]), now["staffList"]]) and "login_name" not in json.dumps(now["auth"])
                  and "login_name" not in json.dumps(now["setup"])
                  and all(re.fullmatch(r"h:[0-9a-f]{32}", o or "") for o in owners), str(["fingerprint" if re.fullmatch(r"h:[0-9a-f]{32}", o or "") else "NOT a fingerprint" for o in owners]))
            check("no run of the ID number anywhere in what the phone keeps", no_digit_run(text))
            check("A's own unsent answer is labelled with his display name (what another person would be shown)",
                  [x.get("ownerLabel") for x in now["outbox"]["items"] if x.get("record_id") != "older-sign-in-record"] == ["Inspector Test 1 (invented)"])
            check("the phone has its own salt for the fingerprints", isinstance(idb_get(p, "ownerSalt"), str) and len(idb_get(p, "ownerSalt")) == 32)
            check("A's unsent answer is still waiting", "1 waiting" in txt(p, "waiting"), txt(p, "waiting"))
            check("the other older sign-in's message is shown with the last 4 digits only",
                  "...9087" in txt(p, "others") and no_digit_run(txt(p, "others")), "others line present" if has(p, "others") else "no others line")
            try:
                p.wait_for_selector('[data-testid="day-line"]', timeout=10000)
            except Exception:
                pass
            check("A's own day is still on his screen after the change", has(p, "home") and shift in txt(p, "day-line"))

            # ---- signal again: A's answer goes out under A's name
            p.unroute("**/api/v1/sync")
            unlock()
            wait_text(p, "waiting", "Nothing waiting")
            soap = django("shell", "-c", "from ledger.models import Entry; "
                          f"print('AUTH=' + ','.join(Entry.objects.filter(item_key='pre.soap', answer='no', record__shift={json.dumps(shift)}).values_list('author__login_name', flat=True)))")
            check("the unsent answer went out under A's own name", soap.stdout.split("AUTH=")[-1].strip().split(",") == ["insp1"], soap.stdout[-200:])

            # ---- A signs in again (PIN wrong five times): his fingerprinted work is claimed under his person id
            p.reload()
            p.wait_for_selector('[data-testid="pin-check"]')
            for _ in range(5):
                type_in(p, "pin1", "0000")
                tap(p, "pin-go")
            p.wait_for_selector('[data-testid="phone-signin"]')
            sign_in("insp1")
            by = idb_get(p, "daysBy") or {}
            check("after A's new sign-in his days are under his person id and no fingerprint of his is left",
                  ka in by and shift in json.dumps(by[ka]) and not any(k.startswith("h:") and shift in json.dumps(v) for k, v in by.items()), str([k[:2] for k in by]))
            check("A sees his own day again", has(p, "home") and shift in txt(p, "day-line"))
            check("the claim was saved with his data: the kept sign-in carries no claim any more (fix batch 8, P3-4)",
                  "claim" not in (idb_get(p, "auth") or {}) and (idb_get(p, "auth") or {}).get("person", {}).get("person_id"))
            check("the other older sign-in's message stays apart, shown with the last 4 digits only", "...9087" in txt(p, "others") and no_digit_run(txt(p, "others")))
            check("no script errors on the phone page", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
