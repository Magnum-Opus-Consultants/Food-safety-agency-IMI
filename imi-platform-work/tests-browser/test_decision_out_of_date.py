"""Decision D2 (13 Nov 2026) from the inspector's side of the glass (360 x 800, touch): the phone shows facts the server
no longer holds (another inspector changed an answer), and the inspector records a decision.

1. MAY on stale facts: the server REFUSES it (decision_out_of_date). The phone must say so plainly (the decision was NOT
   recorded, with the refused sentence), must NOT show "Done: Slaughter MAY commence", and must take the server's answers
   so the inspector sees the failed item and can decide again (and then the server accepts it).
2. NOT on stale facts (Louis, 13 Nov 2026: a stop is NEVER refused for an old picture): the server RECORDS it, the regional
   manager is told (no red NOT SENT line stays), and the phone, told its picture differed, takes the server's answers.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_decision_out_of_date.py"""
from harness import NX, PW, Phone, Servers, check, finish, watch_outside
from test_phone_page import PIN, has, tap, txt, type_in, wait_text

RED = "NOT SENT: phone the regional manager now."


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        two = Phone("insp2")
        two.open_and_fill()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            watch_outside(p)
            errs = []
            p.on("pageerror", lambda e: errs.append(str(e)))
            p.goto(f"http://127.0.0.1:{NX}/phone")
            p.wait_for_selector('[data-testid="phone-signin"]')
            type_in(p, "ph-login", "insp1")
            type_in(p, "ph-password", PW)
            tap(p, "ph-login-go")
            p.wait_for_selector('[data-testid="pin-set"]')
            type_in(p, "pin1", PIN)
            type_in(p, "pin2", PIN)
            tap(p, "pin-go")
            p.wait_for_selector('[data-testid="open-day"]')
            p.fill('[data-testid="shift"]', two.shift)                 # joins the day inspector 2 filled in
            tap(p, "ab-INV-A")
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(800)                                     # the phone takes the day's answers from the server
            tap(p, "part-morning")
            tap(p, "msec-result")
            p.wait_for_selector('[data-testid="complete"]')
            check("the phone shows the morning complete and nothing failed", not has(p, "pre-fails"))

            # ---- 1. another inspector fails an item; this phone has not heard of it; MAY is refused
            seen = two.state()["last_chain_seq"]
            r = two.send("entry.set", {"item_key": "pre.floor", "slot": 1, "answer": "no"}, base=seen)
            check("inspector 2 changed an answer on the server (a failed item)", r["outcome"] == "accepted", r)
            tap(p, "dec-may")
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_selector('[data-testid="needs"]')
            sentence = txt(p, "needs")
            check("the refusal is on the phone in plain words: nothing was recorded, the server holds other answers",
                  "NOT recorded" in sentence and "other answers" in sentence, sentence)
            check("the server holds NO decision", two.state()["decision"] is None)
            p.wait_for_timeout(800)
            check("the phone took the server's answers: the failed item is now on its Result screen", "equipment clean" in txt(p, "pre-fails"), txt(p, "result")[:300])
            check("the phone does not show the refused MAY as recorded", not has(p, "decision-now"))
            tap(p, "back-home")
            check("Home does not say 'Done: Slaughter MAY commence'", "MAY commence" not in txt(p, "part-morning-state"), txt(p, "part-morning-state"))
            check("Production is not shown as open", txt(p, "part-production-state").startswith("No decision yet"), txt(p, "part-production-state"))
            tap(p, "part-morning")
            tap(p, "msec-result")
            tap(p, "dec-may")
            type_in(p, "dec-text", "Floor cleaned again before the start (browser test)")
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(800)
            st = two.state()
            check("after looking at the server's answers the same decision is accepted", st["decision"] and st["decision"]["verdict"] == "may" and not st["out_of_date"], st["decision"])

            # ---- 2. a NOT on stale facts is RECORDED: a stop is never refused for an old picture (Louis, 13 Nov 2026)
            seen = two.state()["last_chain_seq"]
            two.send("entry.set", {"item_key": "pre.floor", "slot": 1, "answer": "yes"}, base=seen)        # the floor is fine again: the MAY is out of date
            check("the red line is not showing before the NOT", not has(p, "not-sent"))
            refused_before = p.locator('[data-testid="needs-line"]').count()
            tap(p, "dec-not")
            type_in(p, "dec-text", "Sterilizer below 82 (browser test)")
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(1200)
            check("the server holds the NOT at once (not refused because the phone's picture was old)", two.state()["decision"]["verdict"] == "not", two.state()["decision"])
            check("nothing new was set aside as 'Not accepted'", p.locator('[data-testid="needs-line"]').count() == refused_before)
            check("the red NOT SENT line is gone: the stop was received", not has(p, "not-sent"), txt(p, "status")[:200])
            check("the phone, told its picture differed, took the server's answers (the floor is fine again)", "equipment clean" not in txt(p, "pre-fails"), txt(p, "result")[:300])
            check("no script errors on the phone page", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
