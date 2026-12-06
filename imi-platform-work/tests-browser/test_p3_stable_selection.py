"""Second round (Fable P3-1 on register C, 19 Nov 2026): on the desk the open CAR must not switch under the manager's hands. The first
CAR of the list is open by default; the manager opens its Withdraw form; meanwhile a more urgent CAR arrives (a Critical overdue for a
long time, so it sorts FIRST) and the page refreshes itself (every 30 seconds). Before the fix the right side switched to the new CAR
while the form of the earlier one stayed on the screen. Now the same CAR and its form stay; after Cancel it still stays at the next
refresh, while the list itself shows the new CAR first.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_p3_stable_selection.py"""
import secrets
import time

from car_walk import DESK, Errors, car_of, day, mgr_sign_in, tiny_png
from harness import Phone, Servers, check, finish, watch_outside


def first_line(m):
    return m.locator('[data-testid^="car-row-"]').first.get_attribute("data-testid").removeprefix("car-row-")


def wait_refresh(m, before, seconds=45):
    """Wait until the page's own 30-second refresh has brought a new 'Needs me' count (the new CAR is listed)."""
    end = time.time() + seconds
    while time.time() < end:
        if int(m.get_attribute("[data-testid=cars-filter-needs_me]", "data-count")) != before:
            return True
        m.wait_for_timeout(1000)
    return False


def main():
    from playwright.sync_api import sync_playwright
    tag = secrets.token_hex(3)
    with Servers():
        api = Phone("insp2")
        api.open_and_fill()
        errs = Errors()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            m = errs.watch(b.new_context(**DESK).new_page(), "rm1 at 1280")
            m.set_default_timeout(20000)
            watch_outside(m)
            mgr_sign_in(m, "rm1")
            m.locator("[data-testid=cars-list]").wait_for()
            x = m.locator("[data-testid=car-open]").get_attribute("data-car")
            check("the first CAR of the list is open by default", x == first_line(m), (x, first_line(m)))
            m.click(f'[data-testid="car-withdraw-{x}"]')
            m.wait_for_selector("[data-testid=car-act]")
            n0 = int(m.get_attribute("[data-testid=cars-filter-needs_me]", "data-count"))
            # a more urgent CAR arrives: a Critical, issued, overdue for longer than any other (it sorts first)
            back = 400 + (int(time.time()) // 600) % 3000
            r = api.send("nc.raise", {"level": "Critical", "area": "Evisceration", "category": "Contamination", "immediate_action": "Carcass held (invented)",
                                      "description": f"Stable selection walk ({tag}, invented)", "due_on": day(-back)})
            check("a new Critical is raised", r["outcome"] == "accepted", r)
            y = r["car_number"]
            c = car_of(api, y)
            r = api.send("nc.issue", {"nc_id": c["nc_id"], "recipient_type": "abattoir", "signature_png": tiny_png(), "car_hash": c["car_hash"]})
            check(f"and issued, overdue {back} days", r["outcome"] == "accepted", r)
            check("the page refreshed itself and lists the new CAR", wait_refresh(m, n0))
            check("the new CAR is now FIRST in the list", first_line(m) == y, first_line(m))
            check("with the Withdraw form open, the SAME CAR stays open (not the new first one)",
                  m.locator("[data-testid=car-open]").get_attribute("data-car") == x, m.locator("[data-testid=car-open]").get_attribute("data-car"))
            check("and its form is still the form of that CAR", f"Withdraw CAR {x}" in m.inner_text("[data-testid=car-act]"))
            m.locator("[data-testid=car-act] button", has_text="Cancel").click()
            n1 = int(m.get_attribute("[data-testid=cars-filter-needs_me]", "data-count"))
            r = api.send("nc.raise", {"level": "Minor", "area": "Other", "category": "Records", "description": f"Stable selection walk 2 ({tag}, invented)",
                                      "due_on": day(3)})
            check("one more CAR (raised today: it needs the regional manager)", r["outcome"] == "accepted", r)
            check("the page refreshed again", wait_refresh(m, n1))
            check("without a form the chosen CAR still stays open at the refresh", m.locator("[data-testid=car-open]").get_attribute("data-car") == x)
            errs.check("the manager page")
            b.close()
    finish()


if __name__ == "__main__":
    main()
