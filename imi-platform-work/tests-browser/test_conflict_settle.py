"""Item 13 from the regional manager's side of the glass: two inspectors change the same answer; the second is HELD;
the regional manager settles one conflict each way on the manager page; the assistant RM sees no settle buttons.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'"""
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
        one = Phone("insp1")
        one.open_and_fill()
        two = Phone("insp2").join(one)
        seen = two.state()["last_chain_seq"]
        one.send("entry.set", {"item_key": "pre.floor", "slot": 1, "answer": "no"})             # arrives first
        r1 = two.send("entry.set", {"item_key": "pre.floor", "slot": 1, "answer": "yes"}, base=seen)
        one.send("entry.set", {"item_key": "pre.soap", "slot": 1, "answer": "no"})
        r2 = two.send("entry.set", {"item_key": "pre.soap", "slot": 1, "answer": "yes"}, base=seen)
        check("the second inspector's changes are HELD, not lost", r1["outcome"] == "held" and r2["outcome"] == "held", (r1["outcome"], r2["outcome"]))
        check("first change wins until the regional manager settles",
              one.state()["values"]["pre.floor#1"] == {"answer": "no"} and one.state()["held_count"] == 2)
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_page(viewport={"width": 1280, "height": 800})
            watch_outside(page)
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            sign_in(page, "arm1")
            page.wait_for_selector("[data-testid=today], [data-testid=today-empty]")
            check("the assistant regional manager has no settle section", page.locator("[data-testid=conflicts]").count() == 0)
            page.click("[data-testid=signout]")
            sign_in(page, "rm1")
            c1 = page.locator(f"[data-testid=conflict-{r1['case_id']}]")
            c1.wait_for()
            # 28 Nov 2026 (Louis, section 2A): the question and both values in the inspector's words (current first, then held)
            check("the RM sees both values with who and when", c1.locator(".imi-x-val b").all_inner_texts() == ["No", "Yes"]
                  and "Slaughter floor, all equipment clean" in c1.inner_text() and "pre.floor" not in c1.inner_text()
                  and "Inspector Test 2" in c1.inner_text(), c1.inner_text())
            page.fill(f"[data-testid=settle-note-{r1['case_id']}]", "Phoned both inspectors (invented)")
            page.click(f"[data-testid=settle-apply-{r1['case_id']}]")
            page.locator("[data-testid=note]", has_text="applied").wait_for()
            page.click(f"[data-testid=settle-keep-{r2['case_id']}]")
            page.locator("[data-testid=note]", has_text="kept").wait_for()
            page.locator("[data-testid=conflicts-empty]").wait_for()
            check("both conflicts settled; nothing left to settle", page.locator("[data-testid=conflicts-empty]").count() == 1)
            st = one.state()
            check("apply: the held answer is now the current value", st["values"]["pre.floor#1"] == {"answer": "yes"}, st["values"].get("pre.floor#1"))
            check("keep: the first answer stays", st["values"]["pre.soap#1"] == {"answer": "no"}, st["values"].get("pre.soap#1"))
            check("no held changes remain", st["held_count"] == 0)
            page.click(f"[data-testid=ledger-{one.rid}]")
            page.wait_for_selector("[data-testid=chain-check]")
            check("the ledger's chain still fits after the settlements", page.inner_text("[data-testid=chain-check]") == "Chain checked: every line fits.")
            check("no script errors", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
