"""Fix batch 4 (19 Nov 2026), item 5c (Fable 17 Nov 2026, P3-8): a reply whose root cause and corrective action are both near their
4 000-character limit is more than one message may carry (8 000); the server refused it as a whole and the phone set it aside, so it never
arrived. Now the reply screen (walked here) and the raise screen (Node test) say in plain words how much to shorten, and Save stays off, until the message fits.
Phone 360 x 800. Invented text only.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_fix4_long_text.py"""
import secrets

from car_walk import (PHONE, Errors, car_of, day, issue_on_phone, open_cars, phone_join, phone_sign_in, raise_on_phone, wait_car)
from harness import Phone, Servers, check, finish, watch_outside
from test_phone_page import has, tap, txt


def main():
    from playwright.sync_api import sync_playwright
    desc = "Fix 4 long text (" + secrets.token_hex(3) + ", invented)"
    with Servers():
        api = Phone("insp2")
        api.open_and_fill()
        errs = Errors()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            p = errs.watch(b.new_context(**PHONE).new_page(), "phone")
            p.set_default_timeout(20000)
            watch_outside(p)
            phone_sign_in(p, "insp1")
            phone_join(p, api.rid)
            raise_on_phone(p, "Major", desc, imm="Rail cleaned at once (invented)", recipient="Floor manager (invented)", due=day(7))
            num = car_of(api, desc=desc)["car_number"]
            open_cars(p)
            wait_car(p, f"car-{num}", "raised, not issued")
            issue_on_phone(p, num, name="Floor manager (invented)")
            wait_car(p, f"car-{num}", "issued, no reply yet")
            tap(p, f"car-reply-{num}")
            p.wait_for_selector('[data-testid="car-reply"]')
            p.fill('[data-testid="car-reply-rc"]', "r" * 4000)
            p.fill('[data-testid="car-reply-ca"]', "c" * 4000)
            tap(p, "car-reply-signed-yes")
            check("reply: both boxes full -> the phone says to shorten them, in plain words", has(p, "car-reply-too-big")
                  and "shorten them by at least" in txt(p, "car-reply-too-big"), txt(p, "car-reply") [:200])
            check("reply: Save stays off while the message is too big", p.is_disabled('[data-testid="car-reply-save"]'))
            p.fill('[data-testid="car-reply-ca"]', "c" * 3000)
            check("reply: shortened -> no warning and Save is on", not has(p, "car-reply-too-big") and not p.is_disabled('[data-testid="car-reply-save"]'))
            tap(p, "car-reply-save")
            p.wait_for_selector('[data-testid="cars"]')
            ok = wait_car(p, f"car-{num}", "awaiting the check on site")
            c = car_of(api, num)
            check("reply: the shortened reply reached the server and counts", ok and any(len(r["root_cause"]) == 4000 and r["counts"] for r in c["replies"]),
                  str([(len(r["root_cause"]), r["counts"]) for r in c["replies"]]))
        errs.check()
    finish()


if __name__ == "__main__":
    main()
