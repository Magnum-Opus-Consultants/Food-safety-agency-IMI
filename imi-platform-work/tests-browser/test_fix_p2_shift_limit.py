"""QA report of fix-codex-r2 (14 Nov 2026), defect 1: a shift name longer than 32 characters made a day the server never accepts: the phone
opened the day and took every answer, the server refused the day.open as "malformed" and then everything on it, so a stop recorded on
that day never reached FSA. Now the shift box takes at most 32 characters and says so in plain words; the day opens on the server and a
stop on it is received.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_fix_p2_shift_limit.py"""
from harness import Phone, Servers, check, finish, watch_outside
from test_codex_f4_server_picture import sign_in
from test_codex_r2_stop_and_waiting_may import on_shift
from test_phone_page import has, tap, txt, wait_text

LONG = "Night shift pigs line one extra long name 1a2b"          # 46 characters, as in the QA report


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
            sign_in(p, "insp1")
            p.fill('[data-testid="shift"]', LONG + api.shift[-4:])
            got = p.input_value('[data-testid="shift"]')
            opened = got.strip()                                   # the page opens the day with the name trimmed of spaces
            check("the shift box keeps at most 32 characters", len(got) <= 32, f"{len(got)}: {got!r}")
            check("the shift box says, in plain words, that it was cut", has(p, "shift-msg") and "at most 32 characters" in txt(p, "shift-msg"), txt(p, "shift-msg"))
            tap(p, "ab-INV-A")
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            check("the day line shows the shift as it was opened", opened in txt(p, "day-line"), txt(p, "day-line"))
            tap(p, "part-morning")
            tap(p, "msec-result")
            tap(p, "dec-not")
            p.fill('[data-testid="dec-text"]', "Sterilizer 1 cold, the rest not checked yet (browser test p2)")
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(800)
            check("no 'Not accepted' line", not has(p, "needs"), txt(p, "needs"))
            check("no red NOT SENT line", not has(p, "not-sent"), txt(p, "not-sent"))
            on_shift(api, opened)
            st = api.state()
            check("the server holds the day with the 32-character shift", st.get("shift") == opened, str(st.get("shift")))
            check("the server holds the stop (may NOT commence)", (st.get("decision") or {}).get("verdict") == "not", str(st.get("decision")))
            check("no page errors", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
