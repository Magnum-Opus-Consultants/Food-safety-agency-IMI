"""Codex round 2, findings A, D and E (14 Nov 2026), from the inspector's side of the glass.

A: A queues MAY while the sync POST cannot get through; B records "may NOT commence" on the server; A's next POST fails before delivery
   but the state GET returns B's NOT. A's Home must show the NOT and Production locked, and the MAY as WAITING (it used to say
   "Done: Slaughter MAY commence" and Production "Open"). When the MAY finally arrives the server refuses it (B's NOT has no resolution).
D: a stop is never refused. On an incomplete Morning "may NOT commence" can be recorded (it used to be disabled and refused); the close
   pad is not offered until everything is answered. On a closed Morning a stop can be recorded; the Morning stays closed.
E: a NEW reading with 3 decimals is not saved or sent (D7 at the capture boundary).
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_codex_r2_stop_and_waiting_may.py"""
import uuid

from harness import NS, NX, PW, Phone, Servers, check, close_day, finish, watch_outside
from test_codex_f4_server_picture import refresh, sign_in
from test_phone_page import has, tap, txt, type_in, wait_text


def on_shift(api, shift):
    """An API phone (insp2, same abattoir) pointed at another shift's record, to read what the server holds."""
    api.shift = shift
    api.rid = str(uuid.uuid5(NS, f"{api.ab['abattoir_id']}|{api.date}|{shift}"))
    return api


def open_shift(p, shift):
    if has(p, "back-home"):
        tap(p, "back-home")
    if has(p, "other-day"):
        tap(p, "other-day")
    p.wait_for_selector('[data-testid="open-day"]')
    p.fill('[data-testid="shift"]', shift)
    tap(p, "ab-INV-A")
    tap(p, "open-go")
    p.wait_for_selector('[data-testid="home"]')
    wait_text(p, "waiting", "Nothing waiting")
    p.wait_for_timeout(900)


def sign(p):
    p.locator('[data-testid="sig-pad"]').scroll_into_view_if_needed()
    box = p.locator('[data-testid="sig-pad"]').bounding_box()
    p.mouse.move(box["x"] + 20, box["y"] + 40)
    p.mouse.down()
    for i in range(1, 12):
        p.mouse.move(box["x"] + 20 + i * 20, box["y"] + 40 + (i % 3) * 25)
    p.mouse.up()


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

            # ---------------- A: a waiting MAY never hides the server's stop ----------------
            open_shift(p, two.shift)                       # A works on B's (complete) day
            tap(p, "part-morning")
            tap(p, "msec-result")
            p.wait_for_selector('[data-testid="complete"]')
            blocked = {"on": True}

            def sync_route(route):
                if blocked["on"] and route.request.method == "POST":
                    route.abort()                          # the POST never reaches the server
                else:
                    route.continue_()
            p.route("**/api/v1/sync", sync_route)
            tap(p, "dec-may")
            tap(p, "dec-record")
            wait_text(p, "waiting", "1 waiting")
            r = two.send("decision.record", {"verdict": "not", "reasons": "Sterilizer 2 below 82 (browser test r2)"})
            check("B's NOT is accepted on the server", r["outcome"] == "accepted", r)
            refresh(p)                                     # POST fails again; the state GET gets through with B's NOT
            p.wait_for_timeout(1500)
            check("A: the MAY is still waiting to be sent", "1 waiting" in txt(p, "waiting"), txt(p, "waiting"))
            tap(p, "back-home")
            check("A: Home shows B's NOT, not 'Done: Slaughter MAY commence'", "NOT commence" in txt(p, "part-morning-state") and "MAY" not in txt(p, "part-morning-state"),
                  txt(p, "part-morning-state"))
            check("A: Production is locked", txt(p, "part-production-state").startswith("Locked"), txt(p, "part-production-state"))
            check("A: the MAY is shown as WAITING, not received", "WAITING" in txt(p, "home-waiting-decision"), txt(p, "home-waiting-decision"))
            blocked["on"] = False
            refresh(p)
            p.wait_for_timeout(1500)
            st = two.state()
            check("A: once it arrives the MAY is refused (B's NOT has no resolution) and B's NOT stays", st["decision"]["verdict"] == "not", st["decision"])
            check("A: the refusal is shown and nothing is waiting", "Nothing waiting" in txt(p, "waiting") and has(p, "needs-line"), txt(p, "waiting"))
            check("A: the waiting line is gone and Production stays locked", not has(p, "home-waiting-decision") and txt(p, "part-production-state").startswith("Locked"))

            # ---------------- E: a NEW reading with 3 decimals is not saved ----------------
            shift2 = two.shift + "-r2d"
            open_shift(p, shift2)
            tap(p, "part-morning")
            tap(p, "msec-preop")
            type_in(p, "pre.ster-no-1", "1")
            wait_text(p, "waiting", "Nothing waiting")
            type_in(p, "pre.ster-t-1", "81,999")
            p.wait_for_timeout(500)
            check("E: 81,999 is refused where it is typed", "NOT saved" in txt(p, "pre.ster-t-1-err"), txt(p, "pre.ster-t-1-err"))
            check("E: nothing was put in the outbox for it", "Nothing waiting" in txt(p, "waiting"), txt(p, "waiting"))

            # ---------------- D: a stop on an INCOMPLETE Morning ----------------
            tap(p, "msec-result")
            p.wait_for_selector('[data-testid="pre-missing"]')
            check("D: MAY stays disabled while answers are missing", p.locator('[data-testid="dec-may"]').is_disabled())
            check("D: 'may NOT commence' is NOT disabled while answers are missing", p.locator('[data-testid="dec-not"]').is_enabled())
            tap(p, "dec-not")
            p.fill('[data-testid="dec-text"]', "Sterilizer 1 failed before the rest was checked (browser test r2)")
            check("D: the stop can be recorded", p.locator('[data-testid="dec-record"]').is_enabled())
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(900)
            st = on_shift(Phone("insp2"), shift2).state()
            check("D: the server recorded the stop on the incomplete Morning", st["decision"] is not None and st["decision"]["verdict"] == "not" and st["complete"] is False,
                  (st["decision"], st["complete"]))
            check("D: the phone shows the stop", "may NOT commence" in txt(p, "decision-now"), txt(p, "decision-now"))
            # 29 Nov 2026: the day is closed in End of day; with answers missing it is not offered (the app's words)
            tap(p, "back-home")
            tap(p, "part-eod")
            check("D: no close pad while answers are missing", not has(p, "close-card") and "still missing" in txt(p, "eod-blocked"), txt(p, "eod-blocked"))

            # ---------------- D: a stop on a CLOSED Morning ----------------
            other = on_shift(Phone("insp2"), two.shift + "-r2c")
            other.open_and_fill()
            open_shift(p, other.shift)
            tap(p, "part-morning")
            tap(p, "msec-result")
            p.wait_for_selector('[data-testid="complete"]')
            tap(p, "dec-may")
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(700)
            close_day(p)
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(700)
            check("D: the Morning is closed under MAY", other.state()["closed"] is True)
            check("D: the closed Morning offers 'Stop the line after the close'", has(p, "closed-stop"))
            p.fill('[data-testid="closed-stop-text"]', "Stunner failed during the shift (browser test r2)")
            tap(p, "closed-stop-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(900)
            st = other.state()
            check("D: the stop after the close is accepted; the Morning stays closed", st["closed"] is True and st["decision"]["verdict"] == "not" and st["instruction_active"] is True,
                  (st["closed"], st["decision"]))
            tap(p, "back-home")
            check("D: A's Home shows the stop and Production locked", "NOT commence" in txt(p, "part-morning-state") and txt(p, "part-production-state").startswith("Locked"),
                  txt(p, "part-morning-state") + " / " + txt(p, "part-production-state"))
            # Louis, 14 Nov 2026: "stop recorded must be resolved and action taken recorded" (form-v2 build, last item)
            tap(p, "part-morning")
            p.locator('[data-testid="closed-stop-resolve"]').wait_for()
            check("K1: the closed Morning offers to resolve the stop after the close, with an action-taken box", has(p, "closed-stop-res-text"))
            check("K1: the resolve button waits for the action taken", not p.locator('[data-testid="closed-stop-res-record"]').is_enabled())
            p.fill('[data-testid="closed-stop-res-text"]', "Stunner replaced and tested (browser test, invented)")
            tap(p, "closed-stop-res-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(900)
            refresh(p)
            st = other.state()
            stop = (st.get("stops_after_close") or [{}])[-1]
            check("K1: the server holds the stop resolved with its action taken; the Morning stays closed and its outcome is the signed MAY",
                  (stop.get("resolution") or {}).get("text", "").startswith("Stunner replaced") and st["closed"] and st["instruction_active"] is False
                  and st["morning_state"] == "decided_may", str(stop)[:300])
            p.locator('[data-testid="closed-stop-resolved"]').wait_for()
            check("K1: the phone shows the stop resolved with the action taken", "Stunner replaced" in txt(p, "closed-stop-resolved"))
            tap(p, "back-home")
            check("K1: Production is no longer locked by the resolved stop", not txt(p, "part-production-state").startswith("Locked"), txt(p, "part-production-state"))
            check("no script errors on the phone page", errs == [], str(errs[:2]))
            m = b.new_context(viewport={"width": 1280, "height": 800}).new_page()
            m.goto(f"http://127.0.0.1:{NX}/manager")
            m.wait_for_selector("[data-testid=signin]")
            m.fill("[data-testid=login-name]", "rm1")
            m.fill("[data-testid=login-password]", PW)
            m.click("[data-testid=login-go]")
            m.wait_for_selector("[data-testid=who]")
            m.locator(f"[data-testid=row-{other.rid}] [data-testid=stop-after-close-resolved]").wait_for()
            check("K1: the manager's list shows the stop after the close and its action taken",
                  "Stunner replaced" in m.inner_text(f"[data-testid=row-{other.rid}] [data-testid=stops-after-close]"))
            m.click(f"[data-testid=ledger-{other.rid}]")
            m.wait_for_selector("[data-testid=chain-check]")
            lines = m.locator("[data-testid=ledger-line]").all_inner_texts()
            check("K1: the ledger (history) shows who resolved it and the action taken; the chain fits",
                  any("action taken: Stunner replaced" in x for x in lines) and "every line fits" in m.inner_text("[data-testid=chain-check]"), str(lines[-2:]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
