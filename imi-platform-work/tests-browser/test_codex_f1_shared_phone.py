"""Codex round 1, finding 1 (13 Nov 2026), from the inspector's side of the glass: a SHARED phone.

Inspector A (INV-A) works a day, with one answer still unsent, then the PIN is typed wrong five times. Inspector C (INV-C, another
abattoir) signs in legitimately and sets a new PIN. The phone must NOT show A's day, answers or decisions to C. A's work is kept
on the phone separately (and its unsent answer is not sent under C's name); when A signs in again, A's own day is back.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_codex_f1_shared_phone.py"""
import datetime
import json
import secrets

from harness import NX, PW, SA, Phone, Servers, check, django, finish, watch_outside
from staff_pick import person_id
from test_phone_page import PIN, has, tap, txt, type_in, wait_text


def idb_keys(p):
    return p.evaluate("""() => new Promise(r => { const q = indexedDB.open('imi-phone'); q.onsuccess = () => {
        const t = q.result.transaction('kv').objectStore('kv').getAllKeys(); t.onsuccess = () => r(t.result); }; })""")


def idb_get(p, key):
    return p.evaluate("""(k) => new Promise(r => { const q = indexedDB.open('imi-phone'); q.onsuccess = () => {
        const t = q.result.transaction('kv').objectStore('kv').get(k); t.onsuccess = () => r(t.result === undefined ? null : t.result); }; })""", key)


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        api = Phone()
        shift = "F1 " + datetime.datetime.now(SA).strftime("%H%M%S") + secrets.token_hex(2)
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            watch_outside(p)
            errs = []
            p.on("pageerror", lambda e: errs.append(str(e)))

            def sign_in(login, first=True):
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
            tap(p, "yn-pre.floor-yes")
            wait_text(p, "waiting", "Nothing waiting")
            check("A's day is on A's screen", shift in txt(p, "day-line") or has(p, "yn-pre.floor-yes"))
            # one answer of A's stays unsent (the sync call is cut before it leaves the phone)
            p.route("**/api/v1/sync", lambda route: route.abort())
            tap(p, "yn-pre.soap-no")
            wait_text(p, "waiting", "1 waiting")
            p.reload()
            p.wait_for_selector('[data-testid="pin-check"]')
            for _ in range(5):
                type_in(p, "pin1", "0000")
                tap(p, "pin-go")
            p.wait_for_selector('[data-testid="phone-signin"]')
            p.unroute("**/api/v1/sync")

            # ---- inspector C signs in on the same phone
            sign_in("insp3")
            page_text = p.locator("main").inner_text()
            check("C is NOT shown A's day (the open-day screen comes, not A's home)", has(p, "open-day") and not has(p, "home"), page_text[:200])
            check("C does not see A's shift name anywhere", shift not in page_text, page_text[:200])
            check("C has no way into A's Morning or Production", not has(p, "part-morning") and not has(p, "part-production"))
            # fix batch 7 (P2-1): the line names A by display name, never by login name (a login name may be an ID number)
            check("the phone says A's unsent work is waiting and is NOT sent, naming A by display name",
                  "Inspector Test 1 (invented)" in txt(p, "others") and "insp1" not in txt(p, "others"), txt(p, "status")[:300])
            p.wait_for_timeout(1500)
            soap = django("shell", "-c", "from ledger.models import Entry; print('N=' + str(Entry.objects.filter(item_key='pre.soap', answer='no', author__login_name='insp3').count()))")
            check("A's unsent answer did not go under C's name", "N=0" in soap.stdout, soap.stdout)
            # C reloads: still nothing of A's
            p.reload()
            p.wait_for_selector('[data-testid="pin-check"]')
            type_in(p, "pin1", PIN)
            tap(p, "pin-go")
            p.wait_for_selector('[data-testid="status"]')
            p.wait_for_timeout(800)
            check("after a reload C still sees none of A's day", has(p, "open-day") and shift not in p.locator("main").inner_text())
            keys = idb_keys(p)
            allby = idb_get(p, "daysBy") or {}
            ka, kc = "p:" + person_id("insp1"), "p:" + person_id("insp3")      # fix batch 7 (P2-1): kept by person id, not login name
            check("A's cached work is kept on the phone, apart from C's", ka in allby and len(allby.get(ka, {})) >= 1 and not allby.get(kc), str(list(allby)))
            check("the phone keeps only the listed things", set(keys) <= {"auth", "pin", "setup", "form", "forms", "days", "daysBy", "outbox", "pinFails", "staffList", "ownerSalt", "prodDefs"}, str(keys))
            kept = json.dumps([idb_get(p, k) for k in ("daysBy", "outbox", "staffList")])
            check("no login name is kept as whose-work key on the phone (days, outbox, staff list); the sign-in keeps no login_name",
                  '"insp1"' not in kept and '"insp3"' not in kept and "login_name" not in json.dumps(idb_get(p, "auth")))
            sl = idb_get(p, "staffList") or {}
            check("PICKLIST: the FSA-people list on the phone is C's own (A's colleagues are not kept for C)", sl.get("login") == kc
                  and "Inspector Test 2 (invented)" not in str(sl), str(sl)[:200])

            # ---- A signs in again: A's own day is back, and the unsent answer goes under A's name
            p.reload()
            p.wait_for_selector('[data-testid="pin-check"]')
            for _ in range(5):
                type_in(p, "pin1", "0000")
                tap(p, "pin-go")
            p.wait_for_selector('[data-testid="phone-signin"]')
            sign_in("insp1")
            wait_text(p, "waiting", "Nothing waiting")
            check("A signs in again: A's own day is on the screen", has(p, "home") and shift in txt(p, "day-line"), txt(p, "day-line"))
            soap = django("shell", "-c", "from ledger.models import Entry; print('AUTH=' + ','.join(Entry.objects.filter(item_key='pre.soap', answer='no').values_list('author__login_name', flat=True)))")
            check("the unsent answer went under A's own name", "insp1" in soap.stdout.split("AUTH=")[-1], soap.stdout)
            check("no script errors on the phone page", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
