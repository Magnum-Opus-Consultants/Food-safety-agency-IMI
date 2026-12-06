"""Decision D4 (13 Nov 2026) from the regional manager's side of the glass (1280 x 800): an answer that another inspector's phone
sent with NO ledger number (it had not seen the day) replaces the earlier answer ("first change wins" could not be applied),
and the ledger view says so on that very line: "changed without seeing the earlier answer". An answer that did name the ledger
number it saw carries no such words. Display only.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_unseen_change.py"""
from harness import NX, PW, Phone, Servers, check, finish, watch_outside
from test_late_messages import sign_in

TEXT = "changed without seeing the earlier answer"


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        one = Phone("insp1")
        one.open_and_fill()
        two = Phone("insp2").join(one)
        blind = two.send("entry.set", {"item_key": "pre.floor", "slot": 1, "answer": "no"})                       # no ledger number
        check("the change from the phone that had not seen the day is ACCEPTED (the latest answer)", blind["outcome"] == "accepted", blind)
        seen = two.state()["last_chain_seq"]
        sighted = two.send("entry.set", {"item_key": "pre.soap", "slot": 1, "answer": "no"}, base=seen)           # names the number it saw
        check("a change that names the ledger number is accepted too", sighted["outcome"] == "accepted", sighted)
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_context(viewport={"width": 1280, "height": 800}).new_page()
            watch_outside(page)
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            sign_in(page, "rm1")
            page.locator(f"[data-testid=row-{one.rid}]").wait_for()
            page.click(f"[data-testid=ledger-{one.rid}]")
            page.wait_for_selector("[data-testid=chain-check]")
            check("the chain check still passes", page.inner_text("[data-testid=chain-check]") == "Chain checked: every line fits.")
            marks = page.locator("[data-testid=ledger-unseen]")
            check("exactly ONE ledger line says it was changed without seeing the earlier answer", marks.count() == 1, marks.count())
            line = page.locator("[data-testid=ledger-line]", has=page.locator("[data-testid=ledger-unseen]"))
            # 28 Nov 2026 (Louis, section 2A): the ledger shows each answer in the inspector's words, never its computer key
            check("it is the line of that very answer", "Slaughter floor, all equipment clean: No" in line.inner_text() and TEXT in line.inner_text()
                  and "pre.floor" not in line.inner_text(), line.inner_text())
            soap = page.locator("[data-testid=ledger-line]", has_text="Soap at all hand-wash basins: No")
            check("the answer that named the ledger number it saw has no such words", soap.count() == 1 and TEXT not in soap.inner_text(), soap.all_inner_texts())
            check("no script errors on the page", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
