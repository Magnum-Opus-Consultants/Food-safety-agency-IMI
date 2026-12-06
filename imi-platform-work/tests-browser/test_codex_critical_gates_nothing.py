"""Louis, 13 Nov 2026 (D9, then "a Critical gates nothing"), from the inspector's side of the glass (360 x 800, touch).

"If there's a critical finding ... there's no absolute hold on any of the production when there is a critical. The line can be stopped by
the inspector and the veterinarian, but it is up to them. Our system will have to go on recording irrespective of the finding."

Another inspector raises a Critical. It is RECORDED and alerts, but it gates nothing: this phone still opens Production and the server
takes the count; this phone can record MAY; after the inspector's own "may NOT commence" it can resolve, and it is offered the
finger-signature close at once (a day with no slaughter); and the one more decision after an approved correction may end in NOT and
is signed again at once. Only the inspector's own "may NOT commence" locks Production.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_codex_critical_gates_nothing.py"""
from harness import NX, PW, Phone, Servers, WebSession, check, close_day, django, finish, watch_outside
from test_one_more_decision import sign
from test_phone_page import PIN, has, tap, txt, type_in, wait_text


def sign_in_and_join(p, shift):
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
    p.fill('[data-testid="shift"]', shift)
    tap(p, "ab-INV-A")
    tap(p, "open-go")
    p.wait_for_selector('[data-testid="home"]')
    wait_text(p, "waiting", "Nothing waiting")
    p.wait_for_timeout(900)


def refresh(p):
    p.evaluate("window.dispatchEvent(new Event('online'))")
    p.wait_for_timeout(1500)


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        two = Phone("insp2")
        two.open_and_fill()
        rm = WebSession("rm1")
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            watch_outside(p)
            errs = []
            p.on("pageerror", lambda e: errs.append(str(e)))
            sign_in_and_join(p, two.shift)

            # ---- D9: B raises a Critical; Production stays open
            nc = two.send("nc.raise", {"area": "Slaughter floor", "category": "Hygiene", "level": "Critical", "description": "Stopper broken (browser test)", "immediate_action": "Reported (test)"})
            check("B's Critical is accepted", nc["outcome"] == "accepted", nc)
            refresh(p)
            check("D9: A's Home shows the Critical and does not say the line is stopped", has(p, "line-stopped") and "LINE STOPPED" not in txt(p, "line-stopped") and "locks nothing" in txt(p, "line-stopped"), txt(p, "line-stopped"))
            check("D9: Production is NOT locked by the Critical", not txt(p, "part-production-state").startswith("Locked"), txt(p, "part-production-state"))
            tap(p, "part-production")
            # Production (build spec 29 Nov 2026): the real Counts screen; a head count is saved on leaving its box (INV-A Line 1: Cattle, Sheep)
            p.fill('[data-testid="head-Cattle"]', "12")
            p.press('[data-testid="head-Cattle"]', "Tab")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(700)
            r = django("shell", "-c", f"from ledger.models import Entry; print('N=' + str(Entry.objects.filter(record_id='{two.rid}', part='production').count()))")
            st = two.state()
            check("D9: the server took the Production count during the Critical hold (hold open, no instruction)", "N=1" in r.stdout and len(st["open_holds"]) == 1 and not st["instruction_active"], r.stdout + str(st["open_holds"]))
            tap(p, "back-home") if has(p, "back-home") else None

            # ---- the Critical gates no decision: A records MAY on the complete Morning with B's Critical still open
            tap(p, "back-home") if has(p, "back-home") else None
            tap(p, "part-morning")
            tap(p, "msec-result")
            p.wait_for_selector('[data-testid="complete"]')
            check("a Critical gates nothing: the phone offers MAY with the Critical open", p.locator('[data-testid="dec-may"]').is_enabled() and not has(p, "dec-linestop"))
            tap(p, "dec-may")
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(800)
            st = two.state()
            check("the server took A's MAY with the Critical open", st["decision"]["verdict"] == "may" and len(st["open_holds"]) == 1, (st["decision"], st["open_holds"]))

            # ---- B stops the line (the inspector's own call) while the Critical is open: the close is still offered
            two.send("decision.record", {"verdict": "not", "reasons": "Inspector and vet stopped the line (browser test)"})
            refresh(p)
            tap(p, "back-home") if has(p, "back-home") else None
            tap(p, "part-morning")
            tap(p, "msec-result")
            tap(p, "back-home")
            tap(p, "part-eod")       # 29 Nov 2026: the day is closed in End of day
            check("with 'may NOT commence' and an open Critical the phone still offers the close", has(p, "sig-pad") and not has(p, "eod-blocked"))
            close_day(p)
            wait_text(p, "waiting", "Nothing waiting")
            st = two.state()
            check("the server closed the Morning as a day with no slaughter, the Critical still recorded as open", st["closed"] and st["morning_state"] == "decided_not" and len(st["open_holds"]) == 1,
                  (st["closed"], st["morning_state"], st["open_holds"]))
            b.close()

        # ---- second path: a closed MAY day, a Critical raised after the close, a correction, the ONE more decision ends in NOT
        three = Phone("insp2")
        three.open_and_fill()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            watch_outside(p)
            sign_in_and_join(p, three.shift)
            tap(p, "part-morning")
            tap(p, "msec-result")
            p.wait_for_selector('[data-testid="complete"]')
            tap(p, "dec-may")
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            close_day(p)
            wait_text(p, "waiting", "Nothing waiting")
            three.send("nc.raise", {"area": "Slaughter floor", "category": "Hygiene", "level": "Critical", "description": "Raised after the close (browser test)", "immediate_action": "Reported (test)"})
            req = three.send("correction.request", {"item_key": "pre.ster", "slot": 2, "proposed": {"number": "2", "value": "80"}, "reason": "Typed it wrong (browser test)"})
            check("the correction request is accepted", req["outcome"] == "accepted", req)
            code, body = rm.post(f"manager/corrections/{req['request_id']}/approve", {"note": "ok (browser test)"})
            check("the regional manager approved it", code == 200, (code, body))
            refresh(p)
            check("the phone offers the ONE more decision", has(p, "redec-card"))
            tap(p, "redec-not")
            type_in(p, "redec-text", "Sterilizer 2 below 82 (browser test)")
            tap(p, "redec-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(1000)
            # CHANGED ON PURPOSE (14 Nov 2026, form-v2 build, last item; Louis "stop recorded must be resolved and action taken recorded";
            # Fable r3 P2-4): a NOT after the close is a stop after the close: no signature is due for it, it is resolved with the action
            # taken, and the ONE more MAY is still there. Was: the NOT was the one more decision and was signed again at once.
            check("a stop after the correction with a Critical open: no signature is due for it; the resolve step is offered",
                  not has(p, "sig-pad") and has(p, "closed-stop-resolve"))
            p.fill('[data-testid="closed-stop-res-text"]', "Sterilizer 2 repaired (browser test)")
            tap(p, "closed-stop-res-record")
            wait_text(p, "waiting", "Nothing waiting")
            refresh(p)
            p.locator('[data-testid="redec-card"]').wait_for()
            tap(p, "redec-may")
            type_in(p, "redec-text", "Sterilizer 2 repaired and re-tested (browser test)")
            tap(p, "redec-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(1000)
            check("the ONE more MAY, with the Critical still open: the second signature is offered", has(p, "sig-pad") and not has(p, "resign-blocked"))
            sign(p)
            tap(p, "resign-go")
            p.wait_for_selector('[data-testid="resigned-line"]')
            wait_text(p, "waiting", "Nothing waiting")
            st = three.state()
            check("the day ended with no dead end: closed, stop resolved, signed again on the one more MAY; the Critical is still recorded as open",
                  st["closed"] and st["resigned_at"] and st["morning_state"] == "decided_may" and not st["stop_after_close_open"] and len(st["open_holds"]) == 1,
                  (st["closed"], st["resigned_at"], st["morning_state"], st["open_holds"]))
            check("no script errors on the phone page", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
