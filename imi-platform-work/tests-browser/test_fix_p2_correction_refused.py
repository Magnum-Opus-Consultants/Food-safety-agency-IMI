"""QA report of fix-codex-r2 (14 Nov 2026), defect 3: a correction request the server refused (a reading with 3 decimals) was shown as
"Sent" and "Asked at ...", also after reopening; the server held no request.
Now (1) the correction box refuses 3 decimals where it is typed, in plain words, and sends nothing; (2) a request the server does refuse is
shown as NOT ACCEPTED with the reason, also after reopening, never as sent. For (2) the walk changes the reading on its way to the server
(as an older phone without the box check would send it), so the refusal is the server's own.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_fix_p2_correction_refused.py"""
import json

from harness import Phone, Servers, check, close_day, finish, watch_outside
from test_codex_f4_server_picture import sign_in
from test_codex_r2_stop_and_waiting_may import sign
from test_phone_page import PIN, has, tap, txt, type_in, wait_text


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        two = Phone("insp1")
        two.open_and_fill()
        fh = two.state()["facts_hash"]
        r = two.send("decision.record", {"verdict": "may", "reasons": "", "phone_facts_hash": fh})
        check("the API phone records MAY on a complete day", r["outcome"] == "accepted", r)
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            watch_outside(p)
            errs = []
            p.on("pageerror", lambda e: errs.append(str(e)))
            sign_in(p, "insp1")
            tap(p, f"join-{two.rid}")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            close_day(p)             # 29 Nov 2026: the day is signed and closed in End of day; then the (closed) Morning opens
            wait_text(p, "waiting", "Nothing waiting")
            check("the Morning is closed on the server", two.state()["closed"] is True)

            # (1) the box refuses 3 decimals: nothing is sent
            p.select_option('[data-testid="corr-item"]', "pre.ster#2")
            p.fill('[data-testid="corr-number"]', "2")
            p.fill('[data-testid="corr-value"]', "79,123")
            p.fill('[data-testid="corr-reason"]', "Typed wrongly (browser test p2, invented)")
            check("the box says at most 2 decimals, in plain words", "At most 2 decimals" in txt(p, "corr-value-err"), txt(p, "corr-value-err"))
            check("the Send button stays off", p.locator('[data-testid="corr-send"]').is_disabled())

            # (2) a request the server refuses is shown as NOT ACCEPTED
            def change_on_the_way(route):
                req = route.request
                if req.method == "POST" and req.post_data:
                    body = json.loads(req.post_data)
                    for m in body.get("messages", []):
                        if m.get("type") == "correction.request":
                            m["payload"]["proposed"]["value"] = "79.123"
                    route.continue_(post_data=json.dumps(body))
                else:
                    route.continue_()
            p.route("**/api/v1/sync", change_on_the_way)
            p.fill('[data-testid="corr-value"]', "79,12")
            tap(p, "corr-send")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(800)
            check("the server holds no correction request", two.state()["corrections_open"] == 0)
            check("the phone shows the request as NOT ACCEPTED with the reason", has(p, "corr-refused") and "decimals" in txt(p, "corr-refused"), txt(p, "corr-refused"))
            check("the phone does NOT say 'Received by FSA' or 'Asked at' for it", not has(p, "corr-asked") and "Asked at" not in txt(p, "morning"))
            check("the phone does not say 'Sent.'", "Sent. You will see" not in txt(p, "morning"))
            p.unroute("**/api/v1/sync")
            p.reload()
            p.wait_for_selector('[data-testid="pin-check"]')
            type_in(p, "pin1", PIN)
            tap(p, "pin-go")
            p.wait_for_selector('[data-testid="home"]')
            tap(p, "part-morning")
            check("after reopening: still NOT ACCEPTED", has(p, "corr-refused") and not has(p, "corr-asked"), txt(p, "morning")[:300])

            # a good request after it is received by FSA
            p.select_option('[data-testid="corr-item"]', "pre.ster#2")
            p.fill('[data-testid="corr-number"]', "2")
            p.fill('[data-testid="corr-value"]', "84")
            p.fill('[data-testid="corr-reason"]', "Thermometer showed 84 (browser test p2, invented)")
            tap(p, "corr-send")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(800)
            check("a good request reaches the server", two.state()["corrections_open"] == 1)
            check("and is shown as received by FSA", "Received by FSA" in txt(p, "corr-asked"), txt(p, "corr-asked"))
            check("no page errors", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
