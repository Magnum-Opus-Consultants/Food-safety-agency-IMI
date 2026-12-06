"""Item 10 from the regional manager's side of the glass (1280 x 800): sign in, today's mornings, the alert, "I have seen
this" (who and when), the ledger with its chain check; the assistant RM has no acknowledge button; another province sees
nothing of it. Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_manager_page.py"""
import re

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
        ph.send("decision.record", {"verdict": "not", "reasons": "Sterilizer below 82 (browser test, invented)"})
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 1280, "height": 800})
            page = ctx.new_page()
            watch_outside(page)
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            sign_in(page, "rm1")
            check("the regional manager is signed in", "Regional Manager Test North" in page.inner_text("[data-testid=who]"))
            check("the page says it is development with invented data", "invented data only" in page.inner_text("[data-testid=dev-banner]"))
            row = page.locator(f"[data-testid=row-{ph.rid}]")
            row.wait_for()
            check("today's table shows the morning", row.count() == 1)
            check("its state reads 'Slaughter may NOT commence' and no resolution yet",
                  "may NOT commence" in row.locator("[data-testid=state]").inner_text() and "no resolution" in row.inner_text(), row.inner_text())
            check("who decided and at what time", re.search(r"Inspector Test 1 \(invented\), \d\d:\d\d", row.inner_text()) is not None, row.inner_text())
            item = page.locator("[data-testid^=alert-]", has_text=ph.shift).first
            check("the may-NOT alert is listed", item.count() == 1 and "may NOT commence" in item.inner_text())
            aid = item.get_attribute("data-testid").removeprefix("alert-")
            page.click(f"[data-testid=ack-{aid}]")
            page.wait_for_selector(f"[data-testid=alert-{aid}] [data-testid=seen-by]")
            seen = page.inner_text(f"[data-testid=alert-{aid}] [data-testid=seen-by]")
            check("'I have seen this' records who and when", re.search(r"Seen by Regional Manager Test North \(invented\) at \d\d:\d\d", seen) is not None, seen)
            check("the button is gone once seen", page.locator(f"[data-testid=ack-{aid}]").count() == 0)
            page.click(f"[data-testid=ledger-{ph.rid}]")
            page.wait_for_selector("[data-testid=chain-check]")
            check("the ledger's chain check passes", page.inner_text("[data-testid=chain-check]") == "Chain checked: every line fits.")
            lines = page.locator("[data-testid=ledger-line]").all_inner_texts()
            check("the ledger shows every line, the decision last", len(lines) == 21 and "may NOT commence" in lines[-1], f"{len(lines)} {lines[-1:]}")
            page.click("[data-testid=signout]")
            page.wait_for_selector("[data-testid=signin]")
            check("sign out returns to the sign-in form", page.locator("[data-testid=signin]").count() == 1)
            # a wrong password is refused on the page
            page.fill("[data-testid=login-name]", "nobody-at-all")      # not rm1: repeated runs must never slow rm1 down
            page.fill("[data-testid=login-password]", "not-the-password")
            page.click("[data-testid=login-go]")
            page.locator("[data-testid=login-msg]", has_text="refused").wait_for()
            check("a wrong password is refused", "refused" in page.inner_text("[data-testid=login-msg]"))
            # the assistant regional manager reads but cannot acknowledge
            sign_in(page, "arm1")
            page.locator(f"[data-testid=alert-{aid}]").wait_for()
            check("the assistant regional manager sees the alert but has no 'I have seen this' button",
                  page.locator(f"[data-testid=ack-{aid}]").count() == 0)
            page.click("[data-testid=signout]")
            page.wait_for_selector("[data-testid=signin]")
            # another province sees nothing of it
            sign_in(page, "rm2")
            page.wait_for_selector("[data-testid=today], [data-testid=today-empty]")
            check("the other province's manager does not see the morning", page.locator(f"[data-testid=row-{ph.rid}]").count() == 0)
            check("nor the alert", page.locator(f"[data-testid=alert-{aid}]").count() == 0)
            # no sideways scroll at 1280
            check("no sideways scroll", page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"))
            check("no script errors on the page", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
