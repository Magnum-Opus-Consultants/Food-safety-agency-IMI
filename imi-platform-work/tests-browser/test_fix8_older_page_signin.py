"""Fix batch 8, P2-A (Fable re-check of fix batch 7, 23 Nov 2026), from the inspector's side of the glass.

Inspector A (insp1) leaves one answer unsent. Then the phone is left in the shape the OLDER phone page leaves it in when inspector C
(insp3) signs in on it against the new server: the sign-in kept with NO owner key (the server no longer sends login_name), A's unsent
message still waiting. The new page must:
- refuse a sign-in without the page mark (what the older page sends) with "open this page again with signal";
- treat the kept sign-in with no owner key as NOT signed in (the sign-in form, not the PIN), and send nothing;
- after C signs in properly, keep A's message apart (not sent under C); after A signs in again it goes under A.
Also: the service worker's cache name is new (older saved copies of the page are dropped).
Invented data only. Build first: sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_fix8_older_page_signin.py"""
import datetime
import json
import secrets

from harness import NX, PW, SA, Phone, Servers, check, django, finish, watch_outside
from staff_pick import person_id
from test_codex_f1_shared_phone import idb_get
from test_phone_page import PIN, has, tap, txt, type_in, wait_text

OLDER_SIGN_IN = """([tok, dev, name]) => new Promise((res, rej) => { const q = indexedDB.open('imi-phone'); q.onsuccess = () => {
  const st = q.result.transaction('kv', 'readwrite').objectStore('kv');
  st.put({ token: tok, device_id: dev, person: { display_name: name } }, 'auth');      // login_name: undefined is dropped when stored
  st.transaction.oncomplete = () => res(true); st.transaction.onerror = () => rej(st.transaction.error); }; })"""

NO_MARK_SIGN_IN = """(pw) => fetch('/api/v1/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ login_name: 'insp3', password: pw, client: 'phone', device_label: 'older page' }) })
  .then(async (r) => ({ status: r.status, body: await r.json() }))"""


def authors(shift):
    r = django("shell", "-c", "from ledger.models import Entry; "
               f"print('AUTH=' + ','.join(Entry.objects.filter(item_key='pre.soap', answer='no', record__shift={json.dumps(shift)}).values_list('author__login_name', flat=True)))")
    return r.stdout.split("AUTH=")[-1].strip()


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        shift = "F8 " + datetime.datetime.now(SA).strftime("%H%M%S") + secrets.token_hex(2)
        ka = "p:" + person_id("insp1")
        c = Phone("insp3")                   # a real phone pass of C, as the older page would have got it (the harness sends the mark)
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
            check("A's answer is waiting under A", any(x.get("owner") == ka for x in (idb_get(p, "outbox") or {}).get("items", [])))

            # ---- the older page's sign-in, as it would go now: refused (it sends no page mark)
            p.wait_for_timeout(1500)
            p.goto(f"http://127.0.0.1:{NX}/")
            r = p.evaluate(NO_MARK_SIGN_IN, PW)
            check("a phone sign-in without the page mark is refused: 'open this page again with signal'",
                  r["status"] == 426 and r["body"].get("code") == "client_too_old" and "open this page again with signal" in r["body"].get("detail", "").lower(),
                  str(r)[:200])
            sw = p.evaluate("() => fetch('/sw.js').then((r) => r.text())")
            check("the service worker has a new cache name and drops older ones", "imi-phone-v2" in sw and "caches.delete" in sw)

            # ---- the phone as the older page leaves it after C signed in (before this fix): a sign-in with no owner key
            p.evaluate(OLDER_SIGN_IN, [c.tok, c.dev, "Inspector Test 3 (invented)"])
            p.unroute("**/api/v1/sync")
            p.goto(f"http://127.0.0.1:{NX}/phone")
            p.wait_for_timeout(2500)
            check("the new page treats the kept sign-in with no owner as NOT signed in (the sign-in form, not the PIN)",
                  has(p, "phone-signin") and not has(p, "pin-check"))
            p.wait_for_timeout(2000)
            check("nothing was sent: A's answer is not on the server under anyone", authors(shift) == "", authors(shift))
            check("A's answer is still kept on the phone", any(x.get("owner") == ka for x in (idb_get(p, "outbox") or {}).get("items", [])))

            # ---- C signs in properly: A's work stays apart
            sign_in("insp3")
            p.wait_for_timeout(1500)
            check("A's answer did not go out under C's sign-in", authors(shift) == "", authors(shift))
            check("the phone says A's work is waiting, naming A", "Inspector Test 1 (invented)" in txt(p, "others"), txt(p, "status")[:200])

            # ---- A signs in again: it goes under A
            p.reload()
            p.wait_for_selector('[data-testid="pin-check"]')
            for _ in range(5):
                type_in(p, "pin1", "0000")
                tap(p, "pin-go")
            p.wait_for_selector('[data-testid="phone-signin"]')
            sign_in("insp1")
            wait_text(p, "waiting", "Nothing waiting")
            check("after A signs in again his answer goes out under A", authors(shift) == "insp1", authors(shift))
            check("no script errors on the phone page", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
