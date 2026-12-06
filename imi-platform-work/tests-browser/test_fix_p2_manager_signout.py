"""QA report of fix-codex-r2 (14 Nov 2026), defect 4: "Sign out" on the manager page showed the sign-in form at once, before the server
had answered; with the sign-out call blocked, the manager was still signed in when the page was opened again (on a shared office computer
the next person is in as that manager).
Now the page clears the manager's lists at once, says "Signing out..." and shows the signed-out form only after the server has answered.
If the call fails, the page says plainly that signing out FAILED and offers to try again.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_fix_p2_manager_signout.py"""
from harness import NX, Servers, check, finish, watch_outside
from test_codex_f2_manager_stale import sign_in


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_page(viewport={"width": 1280, "height": 800})
            page.set_default_timeout(20000)
            watch_outside(page)
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.goto(f"http://127.0.0.1:{NX}/manager")
            sign_in(page, "rm1")
            page.wait_for_selector("[data-testid=today], [data-testid=today-empty]")

            # 1: the sign-out call never reaches the server
            page.route("**/api/v1/auth/logout", lambda route: route.abort())
            page.click("[data-testid=signout]")
            page.wait_for_selector("[data-testid=signout-failed]")
            check("a failed sign-out does NOT show the sign-in form", page.locator("[data-testid=signin]").count() == 0)
            check("it says plainly that signing out failed", "FAILED" in page.inner_text("[data-testid=signout-failed]"), page.inner_text("main")[:300])
            check("the manager's lists are no longer on the screen", page.locator("[data-testid=today], [data-testid=alerts]").count() == 0)
            page.unroute("**/api/v1/auth/logout")

            # 2: a slow sign-out says "Signing out..." until the server answers
            held = []
            page.route("**/api/v1/auth/logout", lambda route: held.append(route))      # held until the walk lets it go
            page.click("[data-testid=signout-retry]")
            page.wait_for_selector("[data-testid=signing-out]")
            for _ in range(50):
                if held:
                    break
                page.wait_for_timeout(100)
            page.wait_for_timeout(500)
            check("while the server has not answered: 'Signing out...' and no sign-in form", page.locator("[data-testid=signin]").count() == 0 and len(held) == 1)
            if held:
                held[0].continue_()
            page.wait_for_selector("[data-testid=signin]", timeout=15000)
            check("after the server answered: the sign-in form", page.locator("[data-testid=signin]").count() == 1)
            page.unroute("**/api/v1/auth/logout")

            # 3: opening the page again: really signed out
            page.goto(f"http://127.0.0.1:{NX}/manager")
            page.wait_for_selector("[data-testid=signin], [data-testid=who]")
            check("opened again: signed out (the sign-in form, not 'Signed in as')", page.locator("[data-testid=signin]").count() == 1
                  and page.locator("[data-testid=who]").count() == 0, page.inner_text("main")[:200])
            check("no page errors", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
