"""Third round (Fable re-check P3-2, 19 Nov 2026): what goes on PAPER. Before, "Print" under one CAR printed the WHOLE office page
(Today's mornings, alerts, the list, and the hidden full register of every abattoir of the manager). Now, in the print medium:
- with one CAR's print open: ONLY that CAR's print block;
- otherwise (the "Print the register" button, or the browser's print): ONLY the print-only register table;
- never Today's mornings, the alerts, the screen list or the open CAR box. The outside-FSA name rule is unchanged.
- item 5 (Louis 19 Nov 2026): the printed register follows the abattoir dropdown and names the abattoir chosen.
Checked by emulating the print medium in the browser (what is visible), as the regional manager at 1280.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_p3_print_media.py"""
import secrets

from car_walk import DESK, Errors, day, mgr_row, mgr_sign_in
from harness import Phone, Servers, check, finish, watch_outside

HIDDEN_ON_PAPER = ("today", "alerts", "alerts-empty", "cars-list", "cars-filter-needs_me", "cars-search", "who", "dev-banner")


def visible(p, testid):
    loc = p.locator(f"[data-testid={testid}]")
    return loc.count() > 0 and loc.first.is_visible()


def main():
    from playwright.sync_api import sync_playwright
    tag = secrets.token_hex(3)
    with Servers():
        api = Phone("insp2")
        api.open_and_fill()
        r = api.send("nc.raise", {"level": "Minor", "area": "Other", "category": "Records", "description": f"Print media walk ({tag}, invented)", "due_on": day(3)})
        check("a CAR is raised (and the day is in Today's mornings)", r["outcome"] == "accepted", r)
        num = r["car_number"]
        errs = Errors()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            m = errs.watch(b.new_context(**DESK).new_page(), "rm1 at 1280")
            m.set_default_timeout(20000)
            watch_outside(m)
            mgr_sign_in(m, "rm1")
            m.locator("[data-testid=today]").wait_for()
            mgr_row(m, num)
            check("on the SCREEN: Today's mornings, the list and the open CAR are shown; the register table is not",
                  visible(m, "today") and visible(m, "cars-list") and visible(m, "car-open") and not visible(m, "cars-print-table"))
            check("a 'Print the register' button is offered", m.locator("[data-testid=cars-print-register]").count() == 1)
            # ---- paper, no CAR print open: only the register table
            m.emulate_media(media="print")
            try:
                check("on PAPER (no CAR print open): the register table is printed", visible(m, "cars-print-table"))
                for t in HIDDEN_ON_PAPER + ("car-open",):
                    check(f"on PAPER (no CAR print open): '{t}' is NOT printed", not visible(m, t))
            finally:
                m.emulate_media(media="screen")
            # ---- paper, one CAR's print open: only that block
            m.click(f'[data-testid="car-print-{num}"]')
            m.wait_for_selector("[data-testid=car-print]")
            m.emulate_media(media="print")
            try:
                check("on PAPER (one CAR's print open): that CAR's print block is printed", visible(m, "car-print")
                      and num in m.inner_text("[data-testid=car-print]"))
                for t in HIDDEN_ON_PAPER + ("cars-print-table",):
                    check(f"on PAPER (one CAR's print open): '{t}' is NOT printed", not visible(m, t))
                check("on PAPER (one CAR's print open): the CAR box around it (fields, buttons) is NOT printed",
                      not m.locator(f'[data-testid="car-withdraw-{num}"], [data-testid="car-review-{num}"]').first.is_visible())
            finally:
                m.emulate_media(media="screen")
            m.click("[data-testid=car-print] >> text=Close")
            check("after Close, the screen is as before", visible(m, "today") and visible(m, "car-open"))
            # ---- third round item 5 (Fable P3-4; Louis 19 Nov 2026 "yes go with your recommendation on all"): the register print follows
            # the abattoir dropdown; its sentence names the abattoir; 'All my abattoirs' prints all in scope
            m.select_option("[data-testid=cars-abattoir]", "INV-B")
            m.emulate_media(media="print")
            try:
                rows_b = m.locator("[data-testid=cars-print-table] tbody tr").count()
                cap = m.locator("[data-testid=cars-print-table] caption").all_inner_texts()
                check("on PAPER with Abattoir B chosen: only Abattoir B's CARs (it has none) are printed", rows_b == 0, rows_b)
                check("on PAPER with Abattoir B chosen: the sentence names the abattoir", any("Abattoir B, pig line (invented)" in c for c in cap), str(cap))
            finally:
                m.emulate_media(media="screen")
            m.select_option("[data-testid=cars-abattoir]", "")
            m.emulate_media(media="print")
            try:
                n_all = sum(int(m.get_attribute(f"[data-testid=cars-filter-{x}]", "data-count")) for x in ("needs_me", "waiting", "closed"))
                rows_all = m.locator("[data-testid=cars-print-table] tbody tr").count()
                check(f"on PAPER with 'All my abattoirs': every CAR in scope is printed ({rows_all} = {n_all})", rows_all == n_all and n_all > 0, (rows_all, n_all))
                cap = " ".join(m.locator("[data-testid=cars-print-table] caption").all_inner_texts())
                check("on PAPER with 'All my abattoirs': no single abattoir is named", "Abattoir B" not in cap, cap)
            finally:
                m.emulate_media(media="screen")
            errs.check("the manager page")
            b.close()
    finish()


if __name__ == "__main__":
    main()
