"""Decision D8 (13 Nov 2026) from the second inspector's side of the glass (360 x 800, touch): inspector 1 opened a NIGHT shift
yesterday evening; the second inspector comes in after midnight. His phone must offer "Join the open day" from the server's
list BEFORE making a new record, and joining must work on the shift's record (yesterday's date), not make a second record for
today. A day closed or older than yesterday is not offered; with no open day the old form is all there is.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_join_open_day.py"""
import datetime
import secrets
import uuid

from harness import NS, NX, PW, SA, Phone, Servers, check, django, finish, watch_outside
from test_phone_page import PIN, has, tap, txt, type_in, wait_text


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        one = Phone("insp1")
        yesterday = (datetime.datetime.now(SA) - datetime.timedelta(days=1)).date().isoformat()
        one.shift = "Night " + secrets.token_hex(2)
        one.date = yesterday
        one.rid = str(uuid.uuid5(NS, f"{one.ab['abattoir_id']}|{yesterday}|{one.shift}"))
        r = one.send("day.open", {"abattoir_id": one.ab["abattoir_id"], "record_date": yesterday, "shift": one.shift}, entered_hours_ago=24)
        check("the night shift was opened yesterday evening by inspector 1", r["outcome"] == "accepted", r)
        r = one.send("entry.set", {"item_key": "pre.floor", "slot": 1, "answer": "yes"})
        check("inspector 1 answered a question on it", r["outcome"] == "accepted", r)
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
            type_in(p, "ph-login", "insp2")
            type_in(p, "ph-password", PW)
            tap(p, "ph-login-go")
            p.wait_for_selector('[data-testid="pin-set"]')
            type_in(p, "pin1", PIN)
            type_in(p, "pin2", PIN)
            tap(p, "pin-go")
            p.wait_for_selector('[data-testid="open-day"]')
            join = p.locator(f'[data-testid="join-{one.rid}"]')
            join.wait_for()
            check("the open-day screen offers to join the open night shift", join.count() == 1, txt(p, "open-day")[:300])
            check("it names the abattoir, the date, the shift and who opened it",
                  all(w in join.inner_text() for w in ("INV-A", yesterday, one.shift, "Inspector Test 1")), join.inner_text())
            tap(p, f"join-{one.rid}")
            p.wait_for_selector('[data-testid="home"]')
            check("the home screen is the night shift's day (yesterday's date)", yesterday in txt(p, "day-line") and one.shift in txt(p, "day-line"), txt(p, "day-line"))
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(800)                                      # the phone takes the shift's answers from the server
            tap(p, "part-morning")
            p.locator('[data-testid="yn-pre.soap-yes"]').first.wait_for()
            tap(p, "yn-pre.soap-yes")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(500)
            st = one.state()
            check("the second inspector's answer went onto the SHIFT's record", st["values"].get("pre.soap#1") == {"answer": "yes"}, st["values"].get("pre.soap#1"))
            check("and the first inspector's answer is still there on it", st["values"].get("pre.floor#1") == {"answer": "yes"})
            r = django("shell", "-c", f"from ledger.models import DailyRecord; print('N=' + str(DailyRecord.objects.filter(shift='{one.shift}').count()))")
            check("there is ONE record for that shift, not a second one for today", "N=1" in r.stdout, r.stdout + r.stderr[-200:])
            check("no script errors on the phone page", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
