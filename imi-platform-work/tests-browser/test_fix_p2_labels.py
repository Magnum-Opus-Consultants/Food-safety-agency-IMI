"""QA report of fix-codex-r2 (14 Nov 2026), defect 7: the reading boxes had no visible label (each sterilizer and hand-wash reading was two
empty boxes, one for its number and one for the temperature; the names existed only for a screen reader); the sign-in and PIN boxes were
the same. Now every box on the phone page has a VISIBLE label joined to it (a <label> the browser links to the box), on every screen of
the walk.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_fix_p2_labels.py"""
from harness import NX, PW, Phone, Servers, check, close_day, finish, watch_outside
from test_codex_r2_stop_and_waiting_may import sign
from test_phone_page import PIN, has, tap, type_in, wait_text

UNLABELLED = """() => { const out = []; document.querySelectorAll('main input, main textarea, main select').forEach(el => {
  const b = el.getBoundingClientRect(); if (b.width === 0 && b.height === 0) return;
  const ls = Array.from(el.labels || []).filter(l => { const r = l.getBoundingClientRect(); return r.width > 0 && r.height > 0 && l.innerText.trim().length > 1; });
  if (!ls.length) out.push(el.getAttribute('data-testid') || el.outerHTML.slice(0, 60)); }); return out; }"""


def labelled(p, where):
    bad = p.evaluate(UNLABELLED)
    check(f"{where}: every box has a visible label joined to it", bad == [], str(bad[:6]))


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        api = Phone("insp1")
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
            labelled(p, "sign-in")
            type_in(p, "ph-login", "insp1")
            type_in(p, "ph-password", PW)
            tap(p, "ph-login-go")
            p.wait_for_selector('[data-testid="pin-set"]')
            labelled(p, "choose a PIN")
            type_in(p, "pin1", PIN)
            type_in(p, "pin2", PIN)
            tap(p, "pin-go")
            p.wait_for_selector('[data-testid="open-day"]')
            labelled(p, "open the day")
            p.fill('[data-testid="shift"]', api.shift)
            tap(p, "ab-INV-A")
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            tap(p, "part-morning")
            labelled(p, "pre-operational")
            tap(p, "msec-am")
            labelled(p, "ante-mortem")
            tap(p, "notif-suspected")
            labelled(p, "ante-mortem with a suspected disease")
            tap(p, "msec-result")
            labelled(p, "result")
            tap(p, "back-home")
            tap(p, "part-production")
            labelled(p, "production")
            tap(p, "raise-nc")
            p.wait_for_selector('[data-testid="nc"]')
            labelled(p, "raise non-conformance")
            # a closed Morning: the correction form
            two = Phone("insp1")
            two.open_and_fill()
            r = two.send("decision.record", {"verdict": "may", "reasons": "", "phone_facts_hash": two.state()["facts_hash"]})
            check("an API phone records MAY on a complete day", r["outcome"] == "accepted", r)
            p.reload()
            p.wait_for_selector('[data-testid="pin-check"]')
            labelled(p, "enter the PIN")
            type_in(p, "pin1", PIN)
            tap(p, "pin-go")
            p.wait_for_selector('[data-testid="home"]')
            tap(p, "other-day")
            p.wait_for_selector('[data-testid="open-day"]')
            tap(p, f"join-{two.rid}")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            tap(p, "part-eod")
            p.wait_for_selector('[data-testid="close-card"]')
            labelled(p, "End of day")
            close_day(p)             # 29 Nov 2026: the day is signed and closed in End of day; then the (closed) Morning opens
            p.select_option('[data-testid="corr-item"]', "pre.ster#2")
            labelled(p, "the correction form of a closed Morning")
            check("no page errors", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
