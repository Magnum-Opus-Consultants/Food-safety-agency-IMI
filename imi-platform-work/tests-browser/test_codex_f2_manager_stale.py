"""Codex round 1, finding 2 (13 Nov 2026), from the regional manager's side of the glass: the manager page after a sign-out or an end of session.

Walk 1: the North manager (rm1) opens a record's ledger and leaves the page; the session ends (the cookies go, the page's own 30-second
        refresh meets a 401). The South manager (rm2) then signs in on that page. The North manager's ledger (inspection details, correction
        history) must NOT reappear under the South manager's sign-in, and nothing of the North manager's lists may stay.
Walk 2: the ledger request is still on its way when the North manager signs out and the South manager signs in; the late answer is the
        North manager's and must be thrown away.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_codex_f2_manager_stale.py"""
from harness import NX, PW, Phone, Servers, check, finish, watch_outside

SLOW_LEDGER = """(() => { const real = window.fetch.bind(window); window.__ledgerDelay = 0;
  window.fetch = (url, opts) => (/\\/api\\/v1\\/records\\/[^/]+\\/ledger/.test(String(url)) && window.__ledgerDelay)
    ? new Promise((res) => setTimeout(res, window.__ledgerDelay)).then(() => real(url, opts)) : real(url, opts); })()"""


def sign_in(page, login):
    page.wait_for_selector("[data-testid=signin]")
    page.fill("[data-testid=login-name]", login)
    page.fill("[data-testid=login-password]", PW)
    page.click("[data-testid=login-go]")
    page.wait_for_selector("[data-testid=who]")


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        ph = Phone()
        ph.open_and_fill()
        ph.send("decision.record", {"verdict": "may", "reasons": "", "phone_facts_hash": ph.state()["facts_hash"]})
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 1280, "height": 800})
            page = ctx.new_page()
            page.set_default_timeout(20000)
            watch_outside(page)
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.add_init_script(SLOW_LEDGER)
            page.clock.install()
            page.goto(f"http://127.0.0.1:{NX}/manager")

            # ---- walk 1: the session ends, another manager signs in
            sign_in(page, "rm1")
            row = page.locator(f"[data-testid=row-{ph.rid}]")
            row.wait_for()
            page.click(f"[data-testid=ledger-{ph.rid}]")
            page.wait_for_selector("[data-testid=ledger]")
            check("the North manager has the INV-A ledger open", "INV-A" in page.locator("[data-testid=ledger]").inner_text())
            ctx.clear_cookies()                                    # the session is gone (ended, or the cookie expired)
            page.clock.fast_forward(31000)                         # the page's own 30-second refresh meets a 401
            page.wait_for_selector("[data-testid=signin]")
            check("the page is back at the sign-in", page.locator("[data-testid=signin]").count() == 1)
            sign_in(page, "rm2")                                   # the South manager
            page.wait_for_timeout(1500)
            check("walk 1: the North manager's ledger does NOT come back under the South manager's sign-in", page.locator("[data-testid=ledger]").count() == 0,
                  page.locator("main").inner_text()[:300])
            check("walk 1: no INV-A record of the North manager's list is shown to the South manager", page.locator(f"[data-testid=row-{ph.rid}]").count() == 0)
            page.clock.fast_forward(31000)
            page.wait_for_timeout(1500)
            check("walk 1: and the page's next refresh does not bring it back", page.locator("[data-testid=ledger]").count() == 0)
            page.click("[data-testid=signout]")
            page.wait_for_selector("[data-testid=signin]")

            # ---- walk 2: a ledger answer that arrives after the sign-out belongs to the person who asked
            sign_in(page, "rm1")
            page.locator(f"[data-testid=row-{ph.rid}]").wait_for()
            page.evaluate("window.__ledgerDelay = 2500")
            page.click(f"[data-testid=ledger-{ph.rid}]")
            page.click("[data-testid=signout]")
            page.wait_for_selector("[data-testid=signin]")
            sign_in(page, "rm2")
            page.evaluate("window.__ledgerDelay = 0")
            page.clock.fast_forward(4000)
            page.wait_for_timeout(2500)
            check("walk 2: the late ledger answer of the North manager is thrown away", page.locator("[data-testid=ledger]").count() == 0, page.locator("main").inner_text()[:300])
            check("no script errors on the manager page", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
