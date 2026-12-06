"""QA report of fix-codex-r2 (14 Nov 2026), defect 5: the phone's Back button left the inspector page (open /phone from the start page,
go into Morning, Ante-mortem, press Back: the browser left /phone, and coming forward asked for the PIN again).
Now Back steps through the phone's own screens (Ante-mortem -> Pre-operational -> the three parts) and stays on /phone; from the three
parts, Back leaves the page as usual (the inspector is never trapped). The in-page buttons still work.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_fix_p2_back_button.py"""
from harness import NX, Phone, Servers, check, finish, watch_outside
from test_codex_f4_server_picture import sign_in
from test_phone_page import has, tap, wait_text


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        api = Phone("insp1")
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            watch_outside(p)
            errs = []
            p.on("pageerror", lambda e: errs.append(str(e)))
            p.goto(f"http://127.0.0.1:{NX}/")
            sign_in(p, "insp1")                                  # goes to /phone from the start page
            p.fill('[data-testid="shift"]', api.shift)
            tap(p, "ab-INV-A")
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            tap(p, "part-morning")
            tap(p, "msec-am")
            p.wait_for_selector('[data-testid="am"]')
            p.go_back()
            p.wait_for_timeout(500)
            check("Back from Ante-mortem: still on /phone", p.url.endswith("/phone"), p.url)
            check("Back from Ante-mortem: the Pre-operational screen of the Morning", has(p, "preop") and not has(p, "am"))
            check("no PIN asked", not has(p, "pin-check"))
            p.go_back()
            p.wait_for_timeout(500)
            check("Back again: the three parts, still on /phone", has(p, "home") and p.url.endswith("/phone"), p.url)
            # the in-page buttons still work, and Back after them too
            tap(p, "part-production")
            p.wait_for_selector('[data-testid="production"]')
            tap(p, "back-home")
            p.wait_for_selector('[data-testid="home"]')
            tap(p, "raise-nc-home")
            p.wait_for_selector('[data-testid="nc"]')
            p.go_back()
            p.wait_for_timeout(500)
            check("Back from Raise non-conformance: the three parts", has(p, "home") and p.url.endswith("/phone"), p.url)
            # not trapped: from the three parts Back leaves the page
            p.go_back()
            p.wait_for_timeout(800)
            check("Back from the three parts leaves the phone page (not trapped)", not p.url.endswith("/phone"), p.url)
            p.go_forward()
            p.wait_for_timeout(800)
            check("forward again: the phone page", p.url.endswith("/phone"), p.url)
            check("no page errors", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
