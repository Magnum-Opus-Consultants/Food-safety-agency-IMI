"""Decision D6 (13 Nov 2026) from the manager's side of the glass: the manager page's own 30-second refresh is MARKED
(header X-IMI-Auto-Refresh: 1) on every call it makes, so the server does not count it as a person at the screen; a real
click (here: "I have seen this") is NOT marked and its follow-up refresh is not either. The server side of the rule
(the idle clock) is proved in backend/people/tests/test_review_d6_auto_refresh.py with a moved clock.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_manager_refresh.py"""
from harness import NX, PW, Phone, Servers, check, finish, watch_outside

LISTS = ("/api/v1/manager/today", "/api/v1/manager/alerts", "/api/v1/manager/conflicts", "/api/v1/manager/corrections")


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        ph = Phone()
        ph.open_and_fill()
        ph.send("decision.record", {"verdict": "not", "reasons": "Sterilizer below 82 (browser test, invented)"})
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_context(viewport={"width": 1280, "height": 800}).new_page()
            watch_outside(page)
            seen = []
            page.on("request", lambda r: seen.append((r.method, r.url.split(f":{NX}")[-1].split("?")[0], r.headers.get("x-imi-auto-refresh"))))
            page.clock.install()                       # the page's timers run on a clock the test can move
            page.goto(f"http://127.0.0.1:{NX}/manager")
            page.wait_for_selector("[data-testid=signin]")
            page.fill("[data-testid=login-name]", "rm1")
            page.fill("[data-testid=login-password]", PW)
            page.click("[data-testid=login-go]")
            page.wait_for_selector("[data-testid=who]")
            page.wait_for_selector("[data-testid=corrections]")
            item = page.locator("[data-testid^=alert-]", has_text=ph.shift).first
            item.wait_for()
            page.wait_for_timeout(800)
            first = [s for s in seen if s[1] in LISTS]
            check("the first load (a person opening the page) is NOT marked", len(first) >= 4 and all(s[2] is None for s in first), first)
            seen.clear()
            page.clock.fast_forward(31000)             # the page's own 30-second timer fires
            for _ in range(60):                        # wait for the four lists (the second pair is asked only after the first pair is answered,
                if {s[1] for s in seen if s[1] in LISTS} == set(LISTS):     # which takes longer as the shared development database grows)
                    break
                page.wait_for_timeout(250)
            page.wait_for_timeout(300)
            timer = [s for s in seen if s[1] in LISTS]
            check("the timer refresh asked for all four lists", {s[1] for s in timer} == set(LISTS), timer)
            check("every one of the timer's calls carries the mark", timer and all(s[2] == "1" for s in timer), timer)
            check("the timer made only reads", all(s[0] == "GET" for s in timer), timer)
            seen.clear()
            aid = item.get_attribute("data-testid").removeprefix("alert-")
            page.click(f"[data-testid=ack-{aid}]")
            page.wait_for_selector(f"[data-testid=alert-{aid}] [data-testid=seen-by]")
            for _ in range(60):
                if len([x for x in seen if x[1] in LISTS and x[0] == "GET"]) >= 4:
                    break
                page.wait_for_timeout(250)
            page.wait_for_timeout(300)
            click = [s for s in seen if s[1].startswith("/api/v1/manager/")]
            ack = [s for s in click if s[0] == "POST"]
            after = [s for s in click if s[0] == "GET" and s[1] in LISTS]
            check("the click (I have seen this) is not marked", len(ack) == 1 and ack[0][2] is None, click)
            check("the refresh that follows a click is not marked, for all four lists", {s[1] for s in after} == set(LISTS) and all(s[2] is None for s in after), after)
            b.close()
    finish()


if __name__ == "__main__":
    main()
