"""Fix batch 8, P3-1 (Fable re-check of fix batch 7, 23 Nov 2026): TWO TABS open the new phone page for the first time at once on a phone
that holds the older code's data. Before the fix each tab made its own salt for the fingerprints and the last save won: the other tab
then kept writing days and messages under fingerprints the stored salt can no longer reproduce (that person could never claim them).
Now the salt is got-or-made in one step of the phone's store, so both tabs use the same one.
Check: after both tabs open and each records an answer (in turn, twice), every fingerprint in the store is reproducible from the
stored salt. Invented data only; no full ID number is printed.
Build first: sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_fix8_two_tabs_salt.py"""
import datetime
import secrets

from harness import NX, PW, SA, Servers, check, finish, watch_outside
from staff_pick import person_id
from test_fix7_phone_owner_migration import ID_NO, TO_OLD_SHAPE
from test_phone_page import PIN, has, tap, type_in, wait_text

# every fingerprint key in the store (day partitions, outbox owners) must be legacyKey(stored salt, one of the older login names)
CONSISTENT = """(logins) => new Promise((res) => { const q = indexedDB.open('imi-phone'); q.onsuccess = () => {
  const st = q.result.transaction('kv').objectStore('kv');
  const g = (k) => new Promise((r) => { const x = st.get(k); x.onsuccess = () => r(x.result); });
  Promise.all(['ownerSalt', 'daysBy', 'outbox'].map(g)).then(async ([salt, by, ob]) => {
    const hex = async (s) => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s))), (x) => x.toString(16).padStart(2, '0')).join('');
    const ok = new Set(); for (const l of logins) ok.add('h:' + (await hex(salt + '\\n' + l.toLowerCase())).slice(0, 32));
    const keys = [...Object.keys(by || {}), ...((ob && ob.items) || []).map((x) => x.owner)].filter((k) => typeof k === 'string' && k.startsWith('h:'));
    res({ salt: typeof salt === 'string', n: keys.length, bad: keys.filter((k) => !ok.has(k)).length });
  }); }; })"""


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        shift = "F8T " + datetime.datetime.now(SA).strftime("%H%M%S") + secrets.token_hex(2)
        ka = "p:" + person_id("insp1")
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            watch_outside(p)
            errs = []
            p.on("pageerror", lambda e: errs.append(str(e)))
            p.goto(f"http://127.0.0.1:{NX}/phone")
            p.wait_for_selector('[data-testid="phone-signin"]')
            type_in(p, "ph-login", "insp1")
            type_in(p, "ph-password", PW)
            tap(p, "ph-login-go")
            p.wait_for_selector('[data-testid="pin-set"]')
            type_in(p, "pin1", PIN)
            type_in(p, "pin2", PIN)
            tap(p, "pin-go")
            p.wait_for_selector('[data-testid="open-day"]')
            p.fill('[data-testid="shift"]', shift)
            tap(p, "ab-INV-A")
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            ctx.route("**/api/v1/sync", lambda route: route.abort())        # no signal from here on, in every tab
            tap(p, "part-morning")
            tap(p, "yn-pre.soap-no")
            wait_text(p, "waiting", "1 waiting")
            p.wait_for_timeout(1500)
            p.goto(f"http://127.0.0.1:{NX}/")
            p.evaluate(TO_OLD_SHAPE, [ka, "insp1", ID_NO])

            # ---- two tabs open the new page at the same moment. Tab 1's first fingerprints are made slowly (its SHA-256 waits 3 s, a test
            # hook in that tab only), so tab 2 opens while tab 1 is still between reading the store and saving the change-over
            p.add_init_script("""(() => { const d = crypto.subtle.digest.bind(crypto.subtle); let n = 0;
              crypto.subtle.digest = (a, b) => (n++ < 3 && location.pathname === '/phone' ? new Promise((r) => setTimeout(r, 3000)).then(() => d(a, b)) : d(a, b)); })()""")
            p2 = ctx.new_page()
            p2.set_default_timeout(20000)
            p2.on("pageerror", lambda e: errs.append(str(e)))
            p2.goto(f"http://127.0.0.1:{NX}/")
            go = "() => { setTimeout(() => { location.href = '/phone'; }, 50); }"
            p.evaluate(go)
            p.wait_for_timeout(800)
            p2.evaluate(go)
            tabs = (p, p2)
            for t in tabs:
                t.wait_for_selector('[data-testid="pin-check"]')
            for t in tabs:
                type_in(t, "pin1", PIN)
                tap(t, "pin-go")
                t.wait_for_selector('[data-testid="status"]')
                t.wait_for_timeout(800)
            r = p.evaluate(CONSISTENT, ["insp1", ID_NO])
            check("after both tabs opened, the salt reproduces every fingerprint", r["salt"] and r["n"] >= 2 and r["bad"] == 0, str(r))
            # ---- each tab records an answer, in turn, twice: what each writes must still fit the stored salt
            for i, t in enumerate((p, p2, p, p2)):
                if has(t, "part-morning"):
                    tap(t, "part-morning")
                if not has(t, "yn-pre.floor-yes"):
                    check(f"tab {1 + i % 2} shows the Morning", False)
                    continue
                tap(t, "yn-pre.floor-yes" if i % 2 == 0 else "yn-pre.floor-no")
                t.wait_for_timeout(700)
                r = p.evaluate(CONSISTENT, ["insp1", ID_NO])
                check(f"after write {i + 1} (tab {1 + i % 2}) every fingerprint still fits the stored salt", r["bad"] == 0, str(r))
            check("no script errors on the phone pages", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
