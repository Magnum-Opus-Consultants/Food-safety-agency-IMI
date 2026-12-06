"""Fix batch 4 (19 Nov 2026), item 2: the manager's CAR register opens on a date window and has a visible "Show older CARs" switch.

By default the register lists the CARs raised in the last 90 days plus every older CAR still open (an old overdue CAR never drops off the
screen); the page says so in words. Ticking "Show older CARs" asks the server for every CAR (older=1) and the words change. Every testid
of the register is unchanged. The IMI manager's national register (every CAR of the development database) must load well inside the
walks' 20 s wait (it timed out on 18 Nov before the bulk read).
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_fix4_register_window.py"""
import time

from car_walk import DESK, PHONE, car_of, day, mgr_sign_in, tiny_png
from harness import Phone, Servers, check, django, finish, watch_outside

NAME1 = "Inspector Test 1 (invented)"        # third round: the staff member of the walk's own CAR to FSA staff (a real comparison)


def staff_car():
    """Third round (Fable re-check appendix): the walk raises its OWN CAR to FSA staff (insp1), so the outside-FSA print check always
    compares something: inside FSA the printed table names him, outside FSA it must not."""
    r = django("shell", "-c", "from people.models import Person; print('PID=' + str(Person.objects.get(login_name='insp1').pk))")
    pid = next(x[4:] for x in r.stdout.split() if x.startswith("PID="))
    api = Phone("insp2")
    api.open_and_fill()
    res = api.send("nc.raise", {"level": "Minor", "area": "Other", "category": "Records", "description": "fix4 walk: staff CAR (invented)",
                                "recipient_type": "fsa_staff", "recipient_person_id": pid, "due_on": day(3)})
    assert res["outcome"] == "accepted", res
    c = car_of(api, res["car_number"])
    res = api.send("nc.issue", {"nc_id": c["nc_id"], "recipient_type": "fsa_staff", "recipient": "inspector", "recipient_person_id": pid,
                                "signature_png": tiny_png(), "car_hash": c["car_hash"]})
    assert res["outcome"] == "accepted", res
    return c["car_number"]


def total(p):
    """P3 register C: the register lists one of three lists at a time (and 12 lines at a time); the CARs it holds are the three counts."""
    return sum(int(p.locator(f"[data-testid=cars-filter-{b}]").get_attribute("data-count") or 0) for b in ("needs_me", "waiting", "closed")) \
        if p.locator("[data-testid=cars-list]").count() else 0


STAFF_NUM = {}


def print_window_walk(p, who):
    """Fix batch 5, item 2 (Fable P3-3, 19 Nov 2026): the register printed 'for outside FSA' says on the paper itself (a line that is
    part of the table) which CARs it holds when the default window applies; when every CAR is listed, no such line.
    Second round (Fable P2-1 on register C, 19 Nov 2026): the paper again holds the FULL table (N1 to N9, every CAR of the window): a
    print-only table, hidden on the screen. Checked in the PRINT medium: the table is shown, has one row per CAR the three counts name,
    carries the line, and (outside FSA) no FSA staff member's name; on the screen it is hidden."""
    ext = p.locator("[data-testid=cars-external]")
    older = p.locator("[data-testid=cars-older]")
    line = p.locator("[data-testid=cars-print-window]")
    table = p.locator("[data-testid=cars-print-table]")
    if older.is_checked():
        older.uncheck()
    ext.check()
    p.locator("[data-testid=cars-window]", has_text="last 90 days").wait_for(timeout=20000)
    p.wait_for_selector('[data-testid=cars-list][data-for="external"], [data-testid=cars-empty]', timeout=20000)
    n = total(p)
    check(f"{who}: the outside-FSA register has rows to print (the development database holds CARs)", n > 0)
    check(f"{who}: on the SCREEN the print table is hidden", table.count() == 1 and not table.is_visible())
    p.emulate_media(media="print")
    try:
        check(f"{who}: in PRINT the full table is shown", table.count() == 1 and table.is_visible())
        rows = table.locator("tbody tr").count() if table.count() else 0
        check(f"{who}: the printed table holds EVERY CAR of the window ({rows} rows = the three counts {n})", rows == n and n > 0, (rows, n))
        head = table.locator("thead").inner_text() if table.count() else ""
        check(f"{who}: the printed table has the columns N1 to N9", all(f"N{i}" in head for i in range(1, 10)), head)
        txt = line.inner_text() if line.count() else "(no line on the print)"
        check(f"{who}: the outside-FSA print says it holds the last 90 days and every older CAR still open",
              "last 90 days" in txt and "still open" in txt and "Show older CARs" in txt, txt)
        check(f"{who}: the line is part of the printed table (its caption)", p.locator("[data-testid=cars-print-table] caption [data-testid=cars-print-window], "
              "[data-testid=cars-print-table] caption[data-testid=cars-print-window]").count() == 1)
        staff = [t for t in table.locator("[data-testid=car-print-recipient]").all_inner_texts() if t.startswith("FSA staff")]
        mine = table.locator("tbody tr", has_text=STAFF_NUM["n"]).locator("[data-testid=car-print-recipient]")
        check(f"{who}: the outside-FSA printed table holds the walk's own CAR to FSA staff (a real comparison)", mine.count() == 1)
        check(f"{who}: ... its recipient reads 'FSA staff', never the staff member's name; no recipient of any CAR names a person of FSA staff",
              mine.count() == 1 and mine.inner_text() == "FSA staff: FSA staff" and all(t == "FSA staff: FSA staff" for t in staff),
              (mine.inner_text() if mine.count() else "", staff[:3]))
    finally:
        p.emulate_media(media="screen")
    older.check()
    p.locator("[data-testid=cars-window]", has_text="also the older closed").wait_for(timeout=20000)
    p.wait_for_selector("[data-testid=cars-list], [data-testid=cars-empty]", timeout=20000)
    check(f"{who}: when every CAR is listed the print carries no window line", line.count() == 0, line.text_content() if line.count() else "")
    older.uncheck()
    p.locator("[data-testid=cars-window]", has_text="last 90 days").wait_for(timeout=20000)
    ext.uncheck()
    p.wait_for_selector('[data-testid=cars-list][data-for="inside"], [data-testid=cars-empty]', timeout=20000)
    p.emulate_media(media="print")
    try:
        mine = table.locator("tbody tr", has_text=STAFF_NUM["n"]).locator("[data-testid=car-print-recipient]")
        check(f"{who}: inside FSA the printed table DOES name the staff member on that CAR (so the outside check compares a real name)",
              mine.count() == 1 and NAME1 in mine.inner_text(), mine.inner_text() if mine.count() else "")
    finally:
        p.emulate_media(media="screen")
    check(f"{who}: the inside-FSA register keeps its own screen sentence and no print line", line.count() == 0)


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        STAFF_NUM["n"] = staff_car()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            for who in ("imi1", "rm1"):
                ctx = b.new_context(**DESK)
                p = ctx.new_page()
                watch_outside(p)
                errs = []
                p.on("pageerror", lambda e: errs.append(str(e)))
                asked = []
                p.on("request", lambda r: asked.append(r.url) if "/api/v1/cars/register" in r.url else None)
                t0 = time.monotonic()
                mgr_sign_in(p, who)
                ok = True
                try:
                    p.wait_for_selector("[data-testid=cars-list], [data-testid=cars-empty]", timeout=20000)
                except Exception:
                    ok = False
                secs = time.monotonic() - t0
                check(f"{who}: the CAR register loads within the walks' 20 s wait ({secs:.1f} s)", ok)
                win = p.locator("[data-testid=cars-window]")
                txt = win.inner_text() if win.count() else "(no window line)"
                check(f"{who}: the page says which CARs it shows (last 90 days and every older open CAR)",
                      "last 90 days" in txt and "still open" in txt, txt)
                check(f"{who}: the first request uses the default window (no older=1)", bool(asked) and all("older=1" not in u for u in asked),
                      str(asked[:2]))
                n_default = total(p)
                box = p.locator("[data-testid=cars-older]")
                check(f"{who}: a visible 'Show older CARs' switch", box.count() == 1 and box.is_visible())
                if box.count() == 1:
                    box.check()
                    try:                     # (a string wait_for_function is refused by the page's content policy: no eval)
                        p.locator("[data-testid=cars-window]", has_text="also the older closed").wait_for(timeout=20000)
                    except Exception:
                        pass
                    p.wait_for_selector("[data-testid=cars-list], [data-testid=cars-empty]", timeout=20000)
                    txt2 = win.inner_text()
                    check(f"{who}: after the switch the page says it shows every CAR", "every CAR" in txt2, txt2)
                    check(f"{who}: the switch asks the server for every CAR (older=1)", any("older=1" in u for u in asked), str(asked[-1:]))
                    n_all = total(p)
                    check(f"{who}: 'show older' lists at least the CARs of the default window ({n_all} >= {n_default})", n_all >= n_default)
                    box.uncheck()
                    p.locator("[data-testid=cars-window]", has_text="last 90 days").wait_for(timeout=20000)
                    check(f"{who}: unticking returns to the default window", "last 90 days" in win.inner_text())
                check(f"{who}: the print-for-outside switch is still there", p.locator("[data-testid=cars-external]").count() == 1)
                print_window_walk(p, who)
                check(f"{who}: no script errors", errs == [], str(errs[:2]))
                ctx.close()
            # phone-sized window: the switch is reachable and the page does not scroll sideways because of it
            ctx = b.new_context(**PHONE)
            p = ctx.new_page()
            watch_outside(p)
            mgr_sign_in(p, "rm1")
            p.wait_for_selector("[data-testid=cars-list], [data-testid=cars-empty]", timeout=20000)
            check("phone size: the 'Show older CARs' switch is visible", p.locator("[data-testid=cars-older]").is_visible())
            ctx.close()
            b.close()
    finish()


if __name__ == "__main__":
    main()
