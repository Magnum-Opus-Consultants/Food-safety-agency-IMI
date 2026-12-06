"""Item 11 from the inspector's side of the glass: an Android-shaped phone (360 x 800, touch, South African time).
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_phone_page.py"""
import datetime
import re
import secrets
import uuid

from harness import NS, NX, PW, SA, Phone, Servers, call, check, finish, watch_outside

PIN = "2468"


def tap(p, tid):
    p.locator(f'[data-testid="{tid}"]').first.click()
    p.wait_for_timeout(40)


def type_in(p, tid, v):
    loc = p.locator(f'[data-testid="{tid}"]')
    loc.fill(v)
    loc.press("Tab")
    p.wait_for_timeout(40)


def txt(p, tid):
    loc = p.locator(f'[data-testid="{tid}"]')
    return loc.first.inner_text() if loc.count() else ""


def has(p, tid):
    return p.locator(f'[data-testid="{tid}"]').count() > 0


def wait_text(p, tid, needle, ms=20000):
    p.locator(f'[data-testid="{tid}"]', has_text=needle).first.wait_for(timeout=ms)


def small_targets(p):
    return p.evaluate("""() => { const out = []; document.querySelectorAll('main button, main input, main textarea').forEach(el => {
        const b = el.getBoundingClientRect(); if (b.width === 0 && b.height === 0) return;
        if (b.height < 43.5 || b.width < 43.5) out.push((el.dataset.testid || el.tagName) + ' ' + Math.round(b.width) + 'x' + Math.round(b.height)); });
        return out; }""")


def no_sideways(p):
    return p.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        api = Phone()                  # the harness's API phone, used only to read what the SERVER holds at the end
        shift = "PH " + datetime.datetime.now(SA).strftime("%H%M%S") + secrets.token_hex(2)
        date = datetime.datetime.now(SA).date().isoformat()
        rid = str(uuid.uuid5(NS, f"{api.ab['abattoir_id']}|{date}|{shift}"))
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True,
                                timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(15000)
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
            check("sign-in, then a PIN that stays on the phone", True)
            stored = p.evaluate("""() => new Promise(r => { const q = indexedDB.open('imi-phone'); q.onsuccess = () => {
                const t = q.result.transaction('kv').objectStore('kv').get('pin'); t.onsuccess = () => r(JSON.stringify(t.result)); }; })""")
            check("the PIN is kept only as a salted hash", PIN not in stored and '"hash"' in stored, stored[:60])
            p.fill('[data-testid="shift"]', shift)
            tap(p, "ab-INV-A")
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            check("the day is opened: three big buttons", all(has(p, t) for t in ("part-morning", "part-production", "part-eod")))
            wait_text(p, "waiting", "Nothing waiting")
            check("the day reached FSA", has(p, "received") and re.search(r"Received by FSA at \d\d:\d\d", txt(p, "received")) is not None)
            p.evaluate("navigator.serviceWorker.ready.then(() => true)")

            # ---- MORNING: pre-operational with a failed sterilizer
            tap(p, "part-morning")
            for n in (1, 2):
                tap(p, f"ch-clean-{n}-yes")
                tap(p, f"ch-empty-{n}-yes")
            tap(p, "ch-prod-1-Fresh")
            type_in(p, "ch-temp-1", "7,1")
            check("fresh 7,1 °C is over the limit (shared rules on the phone)", "OVER THE LIMIT" in txt(p, "ch-res-1"))
            type_in(p, "ch-temp-1", "7")
            check("fresh 7 °C is OK (exactly on the limit)", txt(p, "ch-res-1").startswith("OK: 7"))
            type_in(p, "ch-temp-1", "6")
            for key, rows in (("pre.ster", (("1", "82"), ("2", "80"))), ("pre.hw", (("1", "40"), ("2", "41")))):
                for i, (no, t) in enumerate(rows, start=1):
                    type_in(p, f"{key}-no-{i}", no)
                    type_in(p, f"{key}-t-{i}", t)
            check("sterilizer 80 °C is NOT OK", "NOT OK" in txt(p, "pre.ster-res-2"))
            for k in ("pre.floor", "pre.soap", "pre.stun_eq", "pre.stun_area"):
                tap(p, f"yn-{k}-yes")
            tap(p, "msec-am")
            for k, v in (("am.declaration", "yes"), ("am.dead", "no"), ("am.welfare", "no"), ("am.water", "yes")):
                tap(p, f"am-{k}-{v}")
            for f, v in (("insp", "12"), ("doa", "0"), ("dip", "0"), ("em", "0"), ("fit", "13")):
                type_in(p, f"lot-{f}-1", v)
            check("fit above inspected is refused on the phone", "more than the number inspected" in txt(p, "lot-msg-1"))
            type_in(p, "lot-fit-1", "12")
            tap(p, "notif-none")
            tap(p, "msec-result")
            check("the failed sterilizer is listed", "Sterilizer 2: 80 °C is below 82 °C" in txt(p, "pre-fails"), txt(p, "result")[:600])
            check("nothing is missing", has(p, "complete"))
            tap(p, "dec-may")
            check("MAY with a failed item needs a reason", p.locator('[data-testid="dec-record"]').is_disabled())
            wait_text(p, "waiting", "Nothing waiting")
            check("every touch so far reached FSA", "Nothing waiting" in txt(p, "waiting"))

            # ---- no signal: record NOT; the red line shows; the page opens again with NO signal
            ctx.set_offline(True)
            tap(p, "dec-not")
            tap(p, "dec-fill")
            tap(p, "dec-record")
            p.wait_for_selector('[data-testid="not-sent"]')
            check("NOT SENT: phone the regional manager now (urgent, unconfirmed)", txt(p, "not-sent") == "NOT SENT: phone the regional manager now.")
            check("'1 waiting to send' while offline", txt(p, "waiting").startswith("1 waiting to send."))
            check("the decision shows on the phone at once", "may NOT commence" in txt(p, "decision-now"))
            p.reload()
            p.wait_for_selector('[data-testid="pin-check"]')
            check("with NO signal the page still opens (the service worker) and asks for the PIN", True)
            type_in(p, "pin1", PIN)
            tap(p, "pin-go")
            p.wait_for_selector('[data-testid="home"]')
            check("after the reload nothing is lost: still 1 waiting and the red line", has(p, "not-sent") and txt(p, "waiting").startswith("1 waiting"))
            tap(p, "part-production")
            check("Production shows the INSTRUCTION, word for word",
                  txt(p, "prod-instr-text") == "Slaughter may NOT commence. This is an instruction, not a warning. Resolve the problem first.")
            check("Production capture is locked on the phone", p.locator('[data-testid="prod-done"]').is_disabled() and p.locator('[data-testid="head-Cattle"]').is_disabled())
            ctx.set_offline(False)
            p.evaluate("window.dispatchEvent(new Event('online'))")
            wait_text(p, "waiting", "Nothing waiting")
            check("signal back: the red line goes and 'Received by FSA at hh:mm' shows",
                  not has(p, "not-sent") and re.search(r"Received by FSA at \d\d:\d\d", txt(p, "received")) is not None)

            # ---- Critical non-conformance, release, resolution, MAY
            tap(p, "raise-nc")
            tap(p, "sev-Critical")
            tap(p, "area-Slaughter floor")
            tap(p, "cat-Hygiene")
            p.fill('[data-testid="nc-desc"]', "Sterilizer 2 cold (browser test, invented)")
            check("a Critical needs the immediate action", p.locator('[data-testid="nc-save"]').is_disabled())
            p.fill('[data-testid="nc-imm"]', "Line stopped (invented)")
            tap(p, "nc-save")
            tap(p, "back-home")
            check("home shows the open Critical and does NOT say the line is stopped (D9, Louis 13 Nov 2026)",
                  has(p, "line-stopped") and "LINE STOPPED" not in txt(p, "line-stopped") and "locks nothing" in txt(p, "line-stopped"), txt(p, "line-stopped"))
            tap(p, "part-morning")
            tap(p, "msec-result")
            p.fill('[data-testid="res-text"]', "Sterilizer 2 replaced and re-read at 83 (invented)")
            check("the resolution is NOT held up by the open Critical, and nothing on the screen says it is (Louis, 13 Nov 2026)",
                  not has(p, "res-linestop") and p.locator('[data-testid="res-record"]').is_enabled())
            hold_tid = p.locator('[data-testid^="rel-text-"]').first.get_attribute("data-testid")
            p.fill(f'[data-testid="{hold_tid}"]', "Sterilizer 2 replaced (invented)")       # recording what was done is optional
            tap(p, hold_tid.replace("rel-text-", "rel-go-"))
            tap(p, "res-record")
            check("the resolution shows with its time", re.search(r"Resolved at \d\d:\d\d", txt(p, "res-done")) is not None)
            tap(p, "msec-preop")
            type_in(p, "pre.ster-t-2", "83")
            tap(p, "msec-result")
            tap(p, "dec-may")
            p.fill('[data-testid="dec-text"]', "Sterilizer replaced and re-read (invented)")
            tap(p, "dec-record")
            check("'Slaughter MAY commence' is recorded", "Slaughter MAY commence" in txt(p, "decision-now"))
            check("the earlier NOT stays in the history with its resolution", "may NOT" in txt(p, "dec-history") and "resolved" in txt(p, "dec-history"))
            wait_text(p, "waiting", "Nothing waiting")
            tap(p, "back-home")
            tap(p, "part-production")
            check("Production is open again", not has(p, "prod-instruction") and not p.locator('[data-testid="head-Cattle"]').is_disabled())
            type_in(p, "head-Cattle", "12")          # Production (29 Nov 2026): saved on leaving the box (type_in presses Tab)
            wait_text(p, "waiting", "Nothing waiting")
            check("touch targets are at least 44 px on this screen", small_targets(p) == [], str(small_targets(p)[:4]))
            check("no sideways scroll on the phone", no_sideways(p))

            # ---- what the SERVER holds
            st, state = call(f"records/{rid}/state", tok=api.tok)
            check("the server holds the day", st == 200, st)
            check("server: Morning decided MAY, current, line not held", (state.get("morning_state"), state.get("out_of_date"), state.get("open_holds")) == ("decided_may", False, []),
                  str((state.get("morning_state"), state.get("out_of_date"), state.get("open_holds"))))
            check("server: the phone's facts and the server's facts agree (no 'out of date')", state.get("decision", {}).get("verdict") == "may")
            check("server: no message was refused", not has(p, "needs"))

            # ---- five wrong PINs: back to sign-in; the outbox is kept
            p.reload()
            p.wait_for_selector('[data-testid="pin-check"]')
            for _ in range(5):
                type_in(p, "pin1", "0000")
                tap(p, "pin-go")
            p.wait_for_selector('[data-testid="phone-signin"]')
            check("five wrong PINs: the phone asks to sign in again", has(p, "phone-signin"))
            kept = p.evaluate("""() => new Promise(r => { const q = indexedDB.open('imi-phone'); q.onsuccess = () => {
                const t = q.result.transaction('kv').objectStore('kv').get('outbox'); t.onsuccess = () => r(t.result !== undefined); }; })""")
            check("...and the outbox is kept", kept)
            keys = p.evaluate("""() => new Promise(r => { const q = indexedDB.open('imi-phone'); q.onsuccess = () => {
                const t = q.result.transaction('kv').objectStore('kv').getAllKeys(); t.onsuccess = () => r(t.result); }; })""")
            check("the phone keeps only the listed things", set(keys) <= {"auth", "pin", "setup", "form", "forms", "days", "daysBy", "outbox", "pinFails", "prodDefs"}, str(keys))
            check("no script errors on the phone page", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
