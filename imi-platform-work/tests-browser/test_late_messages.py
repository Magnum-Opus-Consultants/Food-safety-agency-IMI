"""Decision D3 (13 Nov 2026) from the regional manager's side of the glass (1280 x 800): a message that was entered more than
24 hours before it arrived is still accepted, but the manager's page marks it: a LATE flag on the morning's row (how many,
the longest) and the mark on the very ledger line of that message. A prompt message carries no mark.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_late_messages.py"""
from harness import NX, PW, Phone, Servers, check, finish, watch_outside


def sign_in(page, login):
    page.goto(f"http://127.0.0.1:{NX}/manager")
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
        late = ph.send("entry.set", {"item_key": "pre.soap", "slot": 1, "answer": "no"}, entered_hours_ago=30)
        check("the message entered 30 hours ago is still ACCEPTED", late["outcome"] == "accepted", late)
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_context(viewport={"width": 1280, "height": 800}).new_page()
            watch_outside(page)
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            sign_in(page, "rm1")
            row = page.locator(f"[data-testid=row-{ph.rid}]")
            row.wait_for()
            flag = row.locator("[data-testid=late-flag]")
            check("the morning's row carries a LATE flag", flag.count() == 1, row.inner_text())
            check("it says how many and how long (1 message, longest 30 hours)", "LATE (1)" in flag.inner_text() and "longest 30 hours" in flag.inner_text(), flag.inner_text())
            page.click(f"[data-testid=ledger-{ph.rid}]")
            page.wait_for_selector("[data-testid=chain-check]")
            check("the chain check still passes", page.inner_text("[data-testid=chain-check]") == "Chain checked: every line fits.")
            marks = page.locator("[data-testid=ledger-late]")
            check("exactly ONE ledger line is marked late", marks.count() == 1, marks.count())
            line = page.locator("[data-testid=ledger-line]", has=page.locator("[data-testid=ledger-late]"))
            check("it is the line of that very message, with the delay in words",
                  "Soap at all hand-wash basins: No" in line.inner_text() and "LATE: entered 1 day 6 h before it arrived" in line.inner_text(), line.inner_text())
            check("the other ledger lines carry no mark", page.locator("[data-testid=ledger-line]").count() > 5 and marks.count() == 1)
            check("no script errors on the page", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
