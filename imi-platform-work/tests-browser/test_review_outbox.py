"""The debugging review (13 Nov 2026), from the inspector's side of the glass. Three walks on one phone.

1. SLOW signal (a guard, not a defect: it passed before any change). The inspector taps three answers a third of a
   second apart while every sync call takes 1,5 seconds. Every answer the phone shows must reach the server. It holds
   today only because every copy of the outbox shares ONE list; this walk fails if a later change makes real copies.
2. F-P4: inspector 1 enters an answer with no signal, then the PIN is typed wrong five times and inspector 2 signs in
   on the same phone. Inspector 1's unsent answer must NOT reach the server under inspector 2's name; it waits, and
   goes under inspector 1's name when inspector 1 signs in again.
3. F-P5: another inspector records "may NOT commence"; this phone has not heard of it YET and records "MAY
   commence". The server refuses it. The phone must NOT go on showing "Done: Slaughter MAY commence".
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_review_outbox.py"""
import datetime
import secrets
import uuid

from harness import NS, NX, PW, SA, Phone, Servers, call, check, django, finish, watch_outside
from test_phone_page import PIN, has, tap, txt, type_in, wait_text

SLOW_SYNC = """(() => { const real = window.fetch.bind(window); window.__slow = 0;
  window.fetch = (url, opts) => (String(url).includes('/api/v1/sync') && window.__slow)
    ? new Promise((res) => setTimeout(res, window.__slow)).then(() => real(url, opts)) : real(url, opts); })()"""


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        api = Phone()
        shift = "RV " + datetime.datetime.now(SA).strftime("%H%M%S") + secrets.token_hex(2)
        date = datetime.datetime.now(SA).date().isoformat()
        rid = str(uuid.uuid5(NS, f"{api.ab['abattoir_id']}|{date}|{shift}"))
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True,
                                timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            p.add_init_script(SLOW_SYNC)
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
            p.fill('[data-testid="shift"]', shift)
            tap(p, "ab-INV-A")
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            tap(p, "part-morning")

            # ---- slow signal: three taps, 300 ms apart, while each sync call takes 1,5 s
            p.evaluate("window.__slow = 1500")
            for tid in ("ch-clean-1-yes", "ch-empty-1-yes", "yn-pre.floor-yes"):
                tap(p, tid)
                p.wait_for_timeout(300)
            check("the phone shows all three answers", all(p.locator(f'[data-testid="{t}"]').get_attribute("style").find("rgb(11, 83, 148)") >= 0
                                                        for t in ("ch-clean-1-yes", "ch-empty-1-yes", "yn-pre.floor-yes")))
            wait_text(p, "waiting", "Nothing waiting", ms=30000)
            p.evaluate("window.__slow = 0")
            p.wait_for_timeout(500)
            st, state = call(f"records/{rid}/state", tok=api.tok)
            got = sorted(k for k in state.get("values", {}) if k in ("pre.chiller.clean#1", "pre.chiller.empty#1", "pre.floor#1"))
            check("slow signal: every answer the phone shows reached the server (none left the outbox unsent)",
                  got == ["pre.chiller.clean#1", "pre.chiller.empty#1", "pre.floor#1"], f"server has {got}")
            check("'Nothing waiting to send' is true", "Nothing waiting" in txt(p, "waiting") and not has(p, "needs"))

            # ---- 2. F-P4: inspector 1's unsent answer, then inspector 2 signs in on the same phone
            # No signal for the sync call: it is cut before it leaves the phone (as test_dropped_connection does). The
            # browser's own "offline" switch is NOT used here: with a reload right after the tap it let the call through.
            p.route("**/api/v1/sync", lambda route: route.abort())
            tap(p, "yn-pre.soap-no")
            wait_text(p, "waiting", "1 waiting")
            p.reload()
            p.wait_for_selector('[data-testid="pin-check"]')
            for _ in range(5):
                type_in(p, "pin1", "0000")
                tap(p, "pin-go")
            p.wait_for_selector('[data-testid="phone-signin"]')
            p.unroute("**/api/v1/sync")

            def sign_in(login):
                type_in(p, "ph-login", login)
                type_in(p, "ph-password", PW)
                tap(p, "ph-login-go")
                p.wait_for_selector('[data-testid="pin-set"]')
                type_in(p, "pin1", PIN)
                type_in(p, "pin2", PIN)
                tap(p, "pin-go")
                p.wait_for_selector('[data-testid="status"]')
                p.wait_for_timeout(1500)

            def soap_authors():
                r = django("shell", "-c", "from ledger.models import Entry; print('AUTHORS=' + ','.join(sorted(Entry.objects.filter(record_id='%s', "
                           "item_key='pre.soap', answer='no').values_list('author__login_name', flat=True))))" % rid)
                return r.stdout.split("AUTHORS=")[-1].strip()

            sign_in("insp2")
            check("F-P4: inspector 1's unsent answer did not go under inspector 2's name", soap_authors() == "", soap_authors())
            # fix batch 7 (P2-1): by display name, never by login name (a login name may be an ID number)
            check("F-P4: the phone says whose work is waiting", "Inspector Test 1 (invented)" in txt(p, "others") and "insp1" not in txt(p, "others"),
                  txt(p, "status")[:300])
            p.reload()
            p.wait_for_selector('[data-testid="pin-check"]')
            for _ in range(5):
                type_in(p, "pin1", "0000")
                tap(p, "pin-go")
            p.wait_for_selector('[data-testid="phone-signin"]')
            sign_in("insp1")
            wait_text(p, "waiting", "Nothing waiting")
            check("F-P4: it goes under inspector 1's own name when inspector 1 signs in again", soap_authors() == "insp1", soap_authors())
            # ---- 3. F-P5: the server refuses this phone's MAY (another inspector's stop has no resolution yet)
            two = Phone("insp2")
            two.open_and_fill()
            p.wait_for_selector('[data-testid="home"]')
            tap(p, "other-day")
            p.fill('[data-testid="shift"]', two.shift)
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(800)                       # the phone takes the day's answers from the server
            tap(p, "part-morning")
            tap(p, "msec-result")
            p.wait_for_selector('[data-testid="complete"]')
            # Another inspector records "may NOT commence" AFTER this phone last asked the server (finding 4 of Codex round 1: a phone that already
            # knows of it does not offer MAY; the refusal is for the case where the phone does not know yet). A Critical would NOT refuse the MAY any
            # more (Louis, 13 Nov 2026: a Critical gates nothing); the refusal here is R10, the inspector's own NOT needing its resolution first.
            nt = two.send("decision.record", {"verdict": "not", "reasons": "Sterilizer below 82 (review walk, test)"})
            check("inspector 2's 'may NOT commence' is on the server", nt["outcome"] == "accepted", nt)
            tap(p, "dec-may")
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_selector('[data-testid="needs"]')
            check("the refusal is shown with its sentence", "resolved" in txt(p, "needs"), txt(p, "needs"))
            check("the server holds only inspector 2's NOT (this phone's MAY was refused)", two.state()["decision"]["verdict"] == "not" and two.state()["decision"]["decision_seq"] == 1)
            p.wait_for_timeout(800)
            tap(p, "back-home")
            check("F-P5: the phone does not show a refused MAY as done", "MAY commence" not in txt(p, "part-morning-state"), txt(p, "part-morning-state"))
            check("F-P5: it shows what the server holds: the stop, and Production locked", "NOT commence" in txt(p, "part-morning-state") and txt(p, "part-production-state").startswith("Locked"), txt(p, "part-production-state"))

            check("no script errors on the phone page", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
