"""Codex round 1, finding 4 (13 Nov 2026), from the inspector's side of the glass: the phone shows what the SERVER holds.

Inspector A records MAY on a complete Morning. Inspector B (another phone) then records "may NOT commence" and raises a Critical. After
A's next refresh the phone used to go on showing "Done: Slaughter MAY commence" and Production open, with none of the stop's controls
(it built what it showed only from its own local record). Now A's phone shows the NOT, the lock, the open Critical and the controls to
release and resolve it; A can release B's Critical, record the resolution and MAY, and the server agrees. A phone that joins the day
later shows the same from the start.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_codex_f4_server_picture.py"""
from harness import NX, PW, Phone, Servers, check, finish, watch_outside
from test_phone_page import PIN, has, tap, txt, type_in, wait_text


def sign_in(p, login):
    p.goto(f"http://127.0.0.1:{NX}/phone")
    p.wait_for_selector('[data-testid="phone-signin"]')
    type_in(p, "ph-login", login)
    type_in(p, "ph-password", PW)
    tap(p, "ph-login-go")
    p.wait_for_selector('[data-testid="pin-set"]')
    type_in(p, "pin1", PIN)
    type_in(p, "pin2", PIN)
    tap(p, "pin-go")
    p.wait_for_selector('[data-testid="open-day"]')


def refresh(p):
    p.evaluate("window.dispatchEvent(new Event('online'))")
    p.wait_for_timeout(1500)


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
            sign_in(p, "insp1")
            p.fill('[data-testid="shift"]', two.shift)
            tap(p, "ab-INV-A")
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(900)
            tap(p, "part-morning")
            tap(p, "msec-result")
            p.wait_for_selector('[data-testid="complete"]')
            tap(p, "dec-may")
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(700)
            tap(p, "back-home")
            check("A recorded MAY and the phone shows it", "MAY commence" in txt(p, "part-morning-state"), txt(p, "part-morning-state"))
            check("the server holds A's MAY", two.state()["decision"]["verdict"] == "may")

            # ---- B stops the line and raises a Critical
            r1 = two.send("decision.record", {"verdict": "not", "reasons": "Sterilizer 2 below 82 (browser test)"})
            r2 = two.send("nc.raise", {"area": "Slaughter floor", "category": "Hygiene", "level": "Critical", "description": "Stopper broken (browser test)", "immediate_action": "Line stopped (test)"})
            check("B's NOT and Critical are accepted on the server", r1["outcome"] == "accepted" and r2["outcome"] == "accepted", (r1, r2))
            refresh(p)
            check("F4: after the refresh A's Home no longer says MAY commence", "MAY commence" not in txt(p, "part-morning-state") and "NOT commence" in txt(p, "part-morning-state"), txt(p, "part-morning-state"))
            check("F4: Production is locked on A's phone", txt(p, "part-production-state").startswith("Locked"), txt(p, "part-production-state"))
            check("F4: A's Home shows the open Critical", has(p, "line-stopped"))
            tap(p, "part-production")
            check("F4: A cannot record a count while the instruction stands", p.locator('[data-testid="head-Cattle"]').is_disabled() and p.locator('[data-testid="prod-done"]').is_disabled())
            tap(p, "back-home") if has(p, "back-home") else None
            tap(p, "part-morning")
            tap(p, "msec-result")
            check("F4: the decision shown is B's NOT", "may NOT commence" in txt(p, "decision-now"), txt(p, "decision-now"))
            check("F4: A has the controls to release B's Critical and to resolve", p.locator('[data-testid^="rel-text-"]').count() == 1 and has(p, "resolve-card"))
            p.fill('[data-testid="res-text"]', "Sterilizer refilled and re-tested (browser test)")
            check("a Critical gates nothing (Louis, 13 Nov 2026): the resolution is open to A while B's Critical is still open", p.locator('[data-testid="res-record"]').is_enabled())

            # ---- A records the resolution and MAY with B's Critical still open; then (optionally) records what was done about it
            tap(p, "res-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(700)
            check("A's resolution is recorded on the server", two.state()["decision"]["resolution"] is not None)
            tap(p, "dec-may")
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(800)
            st = two.state()
            check("A's new MAY is accepted by the server although B's Critical is still open", st["decision"]["verdict"] == "may" and st["decision"]["decision_seq"] == 3 and len(st["open_holds"]) == 1, (st["decision"], st["open_holds"]))
            hold_tid = p.locator('[data-testid^="rel-text-"]').first.get_attribute("data-testid")
            p.fill(f'[data-testid="{hold_tid}"]', "Stopper replaced (browser test)")
            tap(p, hold_tid.replace("rel-text-", "rel-go-"))
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(900)
            check("F4: A can record what was done about B's Critical (the identifier comes from the server's picture)", two.state()["open_holds"] == [], two.state()["open_holds"])
            tap(p, "back-home")
            check("and A's phone shows MAY with Production open", "MAY commence" in txt(p, "part-morning-state") and not txt(p, "part-production-state").startswith("Locked"), txt(p, "part-production-state"))

            # ---- a phone that joins the day later: B stops again; C (a new phone for insp2) joins and shows it at once
            two.send("decision.record", {"verdict": "not", "reasons": "Second stop (browser test)"})
            ctx2 = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            c = ctx2.new_page()
            c.set_default_timeout(20000)
            watch_outside(c)
            sign_in(c, "insp2")
            c.wait_for_selector('[data-testid="open-days"]')
            tap(c, f"join-{two.rid}")
            c.wait_for_selector('[data-testid="home"]')
            c.wait_for_timeout(1500)
            check("F4: a phone that joins later shows the NOT from the start", "NOT commence" in txt(c, "part-morning-state") and txt(c, "part-production-state").startswith("Locked"),
                  txt(c, "part-morning-state") + " / " + txt(c, "part-production-state"))
            check("no script errors on the phone page", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
