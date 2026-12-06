"""QA report of fix-codex-r2 (14 Nov 2026), the cheap P3 items:
- P3 17: a chosen Yes/No is shown by colour only. Now a tick in the text and aria-pressed for a screen reader.
- P3 8: the "Not accepted" box grew without end and could not be cleared. Now a line goes by itself when the same answer is later
  accepted, and "I have read these" clears the other lines; a red NOT SENT stop is NEVER cleared by it (it goes only when the stop is
  received).
- P3 16: the manager page was not usable on a phone (556 px wide at 360 px, buttons 21 px high). Now no sideways page scroll at 360 px
  (the table scrolls inside its own box) and buttons and boxes are at least 44 px high.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_fix_p2_small_items.py"""
import json

from harness import NX, Phone, Servers, check, finish, watch_outside
from test_codex_f2_manager_stale import sign_in as manager_sign_in
from test_codex_f4_server_picture import sign_in
from test_phone_page import has, tap, txt, type_in, wait_text


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        api = Phone("insp1")
        api.open_and_fill()                              # a day on record, so the manager page has a row at 360 px
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            watch_outside(p)
            errs = []
            p.on("pageerror", lambda e: errs.append(str(e)))
            sign_in(p, "insp1")
            p.fill('[data-testid="shift"]', api.shift + "b")
            tap(p, "ab-INV-A")
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            tap(p, "part-morning")
            tap(p, "yn-pre.floor-yes")
            yes = p.locator('[data-testid="yn-pre.floor-yes"]').first
            no = p.locator('[data-testid="yn-pre.floor-no"]').first
            check("P3 17: a chosen answer says so in text (a tick), not by colour only", "✓" in yes.inner_text() and "✓" not in no.inner_text(), yes.inner_text())
            check("P3 17: and to a screen reader (aria-pressed)", yes.get_attribute("aria-pressed") == "true" and no.get_attribute("aria-pressed") == "false")

            # P3 8: a refused answer's line goes when the same answer is accepted; "I have read these" never clears a NOT SENT stop
            def spoil(route):
                req = route.request
                if req.method == "POST" and req.post_data:
                    body = json.loads(req.post_data)
                    for m in body.get("messages", []):
                        pl = m.get("payload") or {}
                        if m.get("type") == "entry.set" and pl.get("item_key") == "pre.ster" and pl.get("slot") == 1:
                            pl["number"] = "N" * 25
                        if m.get("type") == "decision.record":
                            pl["reasons"] = "R" * 4001
                    route.continue_(post_data=json.dumps(body))
                else:
                    route.continue_()
            p.route("**/api/v1/sync", spoil)
            type_in(p, "pre.ster-no-1", "1")
            type_in(p, "pre.ster-t-1", "84")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(600)
            check("the refused answer has a 'Not accepted' line", p.locator('[data-testid="needs-line"]').count() == 1, txt(p, "needs"))
            p.unroute("**/api/v1/sync")
            type_in(p, "pre.ster-no-1", "11")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(800)
            check("P3 8: the line goes by itself once the same answer is accepted", not has(p, "needs"), txt(p, "needs"))
            p.route("**/api/v1/sync", spoil)
            type_in(p, "pre.ster-no-1", "12")
            tap(p, "msec-result")
            tap(p, "dec-not")
            p.fill('[data-testid="dec-text"]', "Sterilizer 1 cold (browser test p2)")
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(800)
            p.unroute("**/api/v1/sync")
            check("two 'Not accepted' lines, and the red NOT SENT line for the stop", p.locator('[data-testid="needs-line"]').count() == 2 and has(p, "not-sent"), txt(p, "status")[:300])
            tap(p, "needs-clear")
            p.wait_for_timeout(500)
            check("P3 8: 'I have read these' clears the answer's line", p.locator('[data-testid="needs-line"]').count() == 1, txt(p, "needs"))
            check("P3 8: but NOT the stop that was not sent: its line and the red NOT SENT line stay", has(p, "not-sent") and "decision" in txt(p, "needs").lower(), txt(p, "status")[:300])

            # P3 16: the manager page at 360 px
            m = ctx.new_page()
            watch_outside(m)
            m.goto(f"http://127.0.0.1:{NX}/manager")
            manager_sign_in(m, "rm1")
            m.wait_for_selector("[data-testid=today]")
            m.wait_for_timeout(800)
            wide = m.evaluate("() => document.documentElement.scrollWidth")
            check("P3 16: the manager page has no sideways scroll at 360 px", wide <= 360, wide)
            small = m.evaluate("""() => { const out = []; document.querySelectorAll('main button, main input').forEach(el => {
                const r = el.getBoundingClientRect(); if (r.width === 0 && r.height === 0) return; if (r.height < 44) out.push((el.getAttribute('data-testid') || el.innerText) + ':' + Math.round(r.height)); }); return out; }""")
            check("P3 16: every manager button and box is at least 44 px high", small == [], str(small[:5]))
            check("no page errors", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
