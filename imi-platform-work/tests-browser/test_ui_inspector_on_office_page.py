"""UI item 1 (18 Nov 2026; Louis tried the inspector's walk on the OFFICE page and found "nothing there", "no raise button"): an
inspector who signs in on the office page (/manager) is told in plain words that the work is on the phone page, with a link to /phone,
instead of an empty manager page. The page asks the server nothing a manager page asks (no manager/* or cars/* call, so no refusals),
shows no CAR register, no "Today's mornings" and no "Could not load"; sign-out still works.
The rule (front end only, no server rule changed): the message shows when the person holds 'sync.morning' (the inspector's phone
permission) and NONE of the office-page permissions ('record.read', 'vet.nc_check'). A person who is both an inspector and a manager or
a vet holds 'record.read' and keeps the office page exactly as now.
Controls: the regional manager (rm1) and a vet (vet1) see the office page as before (who, mornings or the vet's part, the CAR register),
without the message. Desk 1280 x 800 and phone 360 x 800 (no sideways scroll).
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_ui_inspector_on_office_page.py"""
from car_walk import DESK, PHONE, mgr_sign_in
from harness import NX, Servers, check, finish, watch_outside

MSG = "You are signed in as an inspector. Your work is on the phone page."


def office_calls(page):
    seen = []
    page.on("request", lambda r: seen.append(r.url) if any(x in r.url for x in ("/api/v1/manager/", "/api/v1/cars/", "/api/v1/vet/")) else None)
    return seen


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            for label, opts in (("desk", DESK), ("phone", PHONE)):
                ctx = b.new_context(**opts)
                p = ctx.new_page()
                watch_outside(p)
                errs = []
                p.on("pageerror", lambda e: errs.append(str(e)))
                calls = office_calls(p)
                mgr_sign_in(p, "insp1")
                box = p.locator("[data-testid=phone-only]")
                try:
                    box.wait_for(timeout=10000)
                except Exception:                             # the old page: no message (reported as FAIL lines below, not a crash)
                    pass
                p.wait_for_timeout(1500)                      # time for any list request the page might still make
                txt = box.inner_text() if box.count() else "(no message on the page)"
                check(f"{label}: the inspector reads the plain message on the office page", MSG in txt, txt)
                link = p.locator("[data-testid=phone-only-link]")
                check(f"{label}: there is a link to the phone page", link.count() == 1 and link.get_attribute("href") == "/phone",
                      str(link.count()))
                body = p.inner_text("main")
                check(f"{label}: no CAR register for the inspector", p.locator("[data-testid=cars-register]").count() == 0)
                check(f"{label}: no 'Today's mornings' and no 'Alerts' heading", "Today's mornings" not in body and "Alerts (last 7 days)" not in body, body[:300])
                check(f"{label}: no 'Could not load' on the page", "Could not load" not in body, body[:300])
                check(f"{label}: the page asked the server for no manager list (no refusal made)", calls == [], str(calls[:3]))
                check(f"{label}: the inspector's name is shown with a sign-out button",
                      "Inspector Test 1" in p.inner_text("[data-testid=who]") and p.locator("[data-testid=signout]").count() == 1)
                check(f"{label}: no sideways scroll", p.evaluate("document.documentElement.scrollWidth <= window.innerWidth"))
                if label == "desk" and link.count() == 1:
                    link.click()
                    p.wait_for_url(f"http://127.0.0.1:{NX}/phone")
                    p.wait_for_selector("[data-testid=phone-signin], [data-testid=ph-login]", timeout=15000)
                    check("the link opens the phone page", p.url.endswith("/phone"))
                    p.goto(f"http://127.0.0.1:{NX}/manager")
                    p.locator("[data-testid=phone-only]").wait_for()
                p.click("[data-testid=signout]")
                p.wait_for_selector("[data-testid=signin]")
                check(f"{label}: sign out returns to the sign-in form", p.locator("[data-testid=phone-only]").count() == 0)
                check(f"{label}: no script errors", errs == [], str(errs[:2]))
                ctx.close()

            # controls: the regional manager and the vet see the office page as before, without the message
            ctx = b.new_context(**DESK)
            p = ctx.new_page()
            watch_outside(p)
            mgr_sign_in(p, "rm1")
            p.wait_for_selector("[data-testid=today], [data-testid=today-empty]")
            p.wait_for_selector("[data-testid=cars-list], [data-testid=cars-empty]")  # P3 register C: the list replaces the table
            body = p.inner_text("main")
            check("regional manager: no phone message", p.locator("[data-testid=phone-only]").count() == 0)
            check("regional manager: Today's mornings, Alerts and the CAR register as before",
                  "Today's mornings" in body and "Alerts (last 7 days)" in body and p.locator("[data-testid=cars-register]").count() == 1)
            check("regional manager: the sign-off lists (corrections, conflicts) as before",
                  p.locator("[data-testid=conflicts]").count() == 1)
            p.click("[data-testid=signout]")
            p.wait_for_selector("[data-testid=signin]")
            mgr_sign_in(p, "vet1")
            p.wait_for_selector("[data-testid=vet-cars]")
            p.wait_for_selector("[data-testid=cars-list], [data-testid=cars-empty]")  # P3 register C: the list replaces the table
            body = p.inner_text("main")
            check("vet: no phone message", p.locator("[data-testid=phone-only]").count() == 0)
            check("vet: the vet's part and the CAR register as before",
                  p.locator("[data-testid=vet-cars]").count() == 1 and p.locator("[data-testid=cars-register]").count() == 1)
            check("vet: Today's mornings as before (the vet holds record.read, so vetOnly is off, as now)", "Today's mornings" in body)
            ctx.close()
            b.close()
    finish()


if __name__ == "__main__":
    main()
