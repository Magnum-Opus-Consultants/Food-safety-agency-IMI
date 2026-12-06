"""Fix batch 7, A-P3-2 (Fable read-only review, 23 Nov 2026): on the desk the regional manager opens a CAR and its print box; at the
page's own 30-second refresh that CAR is no longer in the list (here: the list answer is changed on its way to the page, as if the CAR
had dropped out of the window). The open CAR is then reset to the first of the list, and its print box must close with it: before the
fix the print of the CAR that dropped off stayed open under ANOTHER CAR.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_fix7_print_drops_with_car.py"""
import json
import secrets
import time

from car_walk import DESK, Errors, day, mgr_sign_in
from harness import Phone, Servers, check, finish, watch_outside


def main():
    from playwright.sync_api import sync_playwright
    tag = secrets.token_hex(3)
    with Servers():
        api = Phone("insp2")
        api.open_and_fill()
        for i in range(2):                      # at least two CARs in the regional manager's list
            r = api.send("nc.raise", {"level": "Minor", "area": "Other", "category": "Records",
                                      "description": f"Print drops walk {i} ({tag}, invented)", "due_on": day(3)})
            check(f"CAR {i + 1} raised", r["outcome"] == "accepted", r)
        errs = Errors()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            m = errs.watch(b.new_context(**DESK).new_page(), "rm1 at 1280")
            m.set_default_timeout(20000)
            watch_outside(m)
            mgr_sign_in(m, "rm1")
            m.locator("[data-testid=cars-list]").wait_for()
            x = m.locator("[data-testid=car-open]").get_attribute("data-car")
            m.click(f'[data-testid="car-print-{x}"]')
            m.wait_for_selector("[data-testid=car-print]")
            check("the print box of the open CAR is open", m.locator("[data-testid=car-print]").count() == 1)

            def drop_x(route):
                resp = route.fetch()
                body = resp.json()
                body["rows"] = [r for r in body.get("rows", []) if r.get("N2") != x]
                route.fulfill(response=resp, body=json.dumps(body), headers={**resp.headers, "content-type": "application/json"})
            m.route("**/api/v1/cars/register*", drop_x)
            end = time.time() + 50
            while time.time() < end and m.locator(f'[data-testid="car-row-{x}"]').count():
                m.wait_for_timeout(1000)
            check("the page refreshed itself and the CAR dropped off the list", m.locator(f'[data-testid="car-row-{x}"]').count() == 0)
            m.wait_for_timeout(800)
            now = m.locator("[data-testid=car-open]").get_attribute("data-car") if m.locator("[data-testid=car-open]").count() else None
            check("another CAR (or none) is open now", now != x, now)
            check("the print box of the CAR that dropped off is closed with it", m.locator("[data-testid=car-print]").count() == 0,
                  m.inner_text("[data-testid=car-print]")[:120] if m.locator("[data-testid=car-print]").count() else "")
            m.unroute("**/api/v1/cars/register*")
            errs.check("the manager page")
            b.close()
    finish()


if __name__ == "__main__":
    main()
