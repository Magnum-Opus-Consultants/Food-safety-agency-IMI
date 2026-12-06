"""Item 15: ONE full walk of the red meat Morning, phone and manager page together (design suites 6, 7 and 8 in one run).

Phone (360 x 800, touch): sign in, PIN, open the day, the whole Morning from scratch with a failed sterilizer, every
screen checked for 44 px targets and no sideways scroll; no signal: "may NOT commence" and the red NOT SENT line;
signal back. Manager (1280 x 800): sees the instruction and the alert, "I have seen this". Phone: Production locked,
Critical non-conformance, release, resolution, MAY, close with a signature. Manager: the Morning is closed; the ledger
fits. The mail helper sends the alerts to the development test inbox ONLY (files on this Mac, .invalid addresses).
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'"""
import datetime
import glob
import os
import re
import secrets

from harness import NX, PW, SA, Phone, Servers, check, django, finish, mails_mentioning, sign_pad, watch_outside
from test_phone_page import has, no_sideways, small_targets, tap, txt, type_in, wait_text

PIN = "8642"
SCREENS_CHECKED = []


def screen_ok(p, name):
    small = small_targets(p)
    SCREENS_CHECKED.append(name)
    check(f"[{name}] touch targets at least 44 px", small == [], str(small[:4]))
    check(f"[{name}] no sideways scroll", no_sideways(p))


def main():
    from playwright.sync_api import sync_playwright
    catcher = os.path.expanduser("~/imi-dev/mail-catcher")
    before_mail = set(glob.glob(f"{catcher}/*"))
    with Servers():
        api = Phone()
        shift = "E2E " + datetime.datetime.now(SA).strftime("%H%M%S") + secrets.token_hex(2)
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            pctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = pctx.new_page()
            p.set_default_timeout(20000)
            m = b.new_context(viewport={"width": 1280, "height": 800}).new_page()
            for page in (p, m):
                watch_outside(page)
            errs = []
            p.on("pageerror", lambda e: errs.append("phone: " + str(e)))
            m.on("pageerror", lambda e: errs.append("manager: " + str(e)))

            # ---- phone: sign in, PIN, open the day
            p.goto(f"http://127.0.0.1:{NX}/phone")
            p.wait_for_selector('[data-testid="phone-signin"]')
            screen_ok(p, "sign-in")
            type_in(p, "ph-login", "insp1"); type_in(p, "ph-password", PW); tap(p, "ph-login-go")
            p.wait_for_selector('[data-testid="pin-set"]')
            screen_ok(p, "PIN")
            type_in(p, "pin1", PIN); type_in(p, "pin2", PIN); tap(p, "pin-go")
            p.wait_for_selector('[data-testid="open-day"]')
            screen_ok(p, "open the day")
            p.fill('[data-testid="shift"]', shift); tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            p.locator('[data-testid="received"]').wait_for()
            p.evaluate("navigator.serviceWorker.ready.then(() => true)")
            screen_ok(p, "home")
            rid = api.rid = __import__("uuid").uuid5(__import__("uuid").UUID("6f1d3a0e-5b7c-5e7a-9c43-1e2f0a9b8c7d"),
                                                      f"{api.ab['abattoir_id']}|{datetime.datetime.now(SA).date().isoformat()}|{shift}")
            api.rid = str(rid)

            # ---- the whole Morning from scratch, with a failed sterilizer
            tap(p, "part-morning")
            for n in (1, 2):
                tap(p, f"ch-clean-{n}-yes"); tap(p, f"ch-empty-{n}-yes")
            tap(p, "ch-prod-1-Fresh"); type_in(p, "ch-temp-1", "5,5")
            for key, rows in (("pre.ster", (("1", "82"), ("2", "79,5"))), ("pre.hw", (("1", "40"), ("2", "41")))):
                for i, (no, t) in enumerate(rows, start=1):
                    type_in(p, f"{key}-no-{i}", no); type_in(p, f"{key}-t-{i}", t)
            for k in ("pre.floor", "pre.soap", "pre.stun_eq", "pre.stun_area"):
                tap(p, f"yn-{k}-yes")
            screen_ok(p, "pre-operational")
            tap(p, "msec-am")
            for k, v in (("am.declaration", "yes"), ("am.dead", "no"), ("am.welfare", "no"), ("am.water", "yes")):
                tap(p, f"am-{k}-{v}")
            for f, v in (("insp", "30"), ("doa", "0"), ("dip", "1"), ("em", "0"), ("fit", "29")):
                type_in(p, f"lot-{f}-1", v)
            tap(p, "notif-none")
            screen_ok(p, "ante-mortem")
            tap(p, "msec-result")
            check("the failed sterilizer is listed (79,5 below 82)", "Sterilizer 2: 79.5 °C is below 82 °C" in txt(p, "pre-fails"), txt(p, "pre-fails"))
            screen_ok(p, "result")
            wait_text(p, "waiting", "Nothing waiting")

            # ---- no signal: may NOT commence
            pctx.set_offline(True)
            tap(p, "dec-not"); tap(p, "dec-fill"); tap(p, "dec-record")
            p.wait_for_selector('[data-testid="not-sent"]')
            check("offline: NOT SENT: phone the regional manager now.", txt(p, "not-sent") == "NOT SENT: phone the regional manager now.")
            pctx.set_offline(False)
            p.evaluate("window.dispatchEvent(new Event('online'))")
            wait_text(p, "waiting", "Nothing waiting")
            check("signal back: received by FSA", not has(p, "not-sent") and re.search(r"Received by FSA at \d\d:\d\d", txt(p, "received")) is not None)

            # ---- manager: sees the instruction and the alert
            m.goto(f"http://127.0.0.1:{NX}/manager")
            m.fill("[data-testid=login-name]", "rm1"); m.fill("[data-testid=login-password]", PW); m.click("[data-testid=login-go]")
            row = m.locator(f"[data-testid=row-{api.rid}]")
            row.wait_for()
            check("manager: the morning reads 'Slaughter may NOT commence'", "may NOT commence" in row.inner_text())
            al = m.locator("[data-testid^=alert-]", has_text=shift).first
            al.wait_for()
            aid = al.get_attribute("data-testid").removeprefix("alert-")
            m.click(f"[data-testid=ack-{aid}]")
            m.locator(f"[data-testid=alert-{aid}] [data-testid=seen-by]").wait_for()
            check("manager: 'I have seen this' recorded with name and time", "Regional Manager Test North" in m.inner_text(f"[data-testid=alert-{aid}]"))

            # ---- phone: Production locked; Critical; release; resolution; MAY; close
            tap(p, "back-home"); tap(p, "part-production")
            check("Production locked by the instruction", has(p, "prod-instruction") and p.locator('[data-testid="head-Cattle"]').is_disabled() and p.locator('[data-testid="prod-done"]').is_disabled())
            screen_ok(p, "production (locked)")
            tap(p, "raise-nc")
            screen_ok(p, "raise non-conformance")
            tap(p, "sev-Critical"); tap(p, "area-Slaughter floor"); tap(p, "cat-Equipment")
            p.fill('[data-testid="nc-desc"]', "Sterilizer 2 not reaching 82 (end-to-end, invented)")
            p.fill('[data-testid="nc-imm"]', "Line held (invented)")
            tap(p, "nc-save")
            tap(p, "back-home"); tap(p, "part-morning"); tap(p, "msec-result")
            hold = p.locator('[data-testid^="rel-text-"]').first.get_attribute("data-testid")
            p.fill(f'[data-testid="{hold}"]', "Element replaced (invented)"); tap(p, hold.replace("rel-text-", "rel-go-"))
            p.fill('[data-testid="res-text"]', "Sterilizer 2 element replaced, re-read at 84 (invented)"); tap(p, "res-record")
            tap(p, "msec-preop"); type_in(p, "pre.ster-t-2", "84"); tap(p, "msec-result")
            tap(p, "dec-may"); p.fill('[data-testid="dec-text"]', "Sterilizer repaired and re-read (invented)"); tap(p, "dec-record")
            check("MAY recorded after release and resolution", "Slaughter MAY commence" in txt(p, "decision-now"))
            wait_text(p, "waiting", "Nothing waiting")
            # 29 Nov 2026: the Morning ends with the decision; the day is signed and closed in END OF DAY (the same signed morning.close)
            tap(p, "back-home"); tap(p, "part-eod")
            p.wait_for_selector('[data-testid="eod-summary"]')
            sign_pad(p)
            screen_ok(p, "end of day with the signature pad")
            tap(p, "close-go")
            tap(p, "eod-confirm")
            p.locator('[data-testid="eod-submitted"]').wait_for()
            wait_text(p, "waiting", "Nothing waiting")
            screen_ok(p, "end of day, submitted")
            tap(p, "back-home"); tap(p, "part-morning")
            p.locator('[data-testid="closed-line"]').wait_for()
            screen_ok(p, "closed Morning")
            check("no message was refused on the whole walk", not has(p, "needs"))

            # ---- manager: closed, current, the ledger fits
            m.reload()
            row = m.locator(f"[data-testid=row-{api.rid}]")
            row.wait_for()
            check("manager: 'Closed. Slaughter MAY commence'", "Closed." in row.inner_text() and "MAY commence" in row.inner_text(), row.inner_text())
            m.click(f"[data-testid=ledger-{api.rid}]")
            m.wait_for_selector("[data-testid=chain-check]")
            check("manager: every ledger line fits", m.inner_text("[data-testid=chain-check]") == "Chain checked: every line fits.")
            st = api.state()
            check("server: closed, decided MAY, not out of date, no line held",
                  (st["closed"], st["morning_state"], st["out_of_date"], st["open_holds"]) == (True, "decided_may", False, []))
            check("no script errors on either page", errs == [], str(errs[:2]))
            b.close()
        # CHANGED ON PURPOSE (17 Nov 2026, A15 walks): one mail-helper pass sends at most 50 Morning report mails, oldest first, and the
        # walks that close a Morning leave their report mails queued in the shared development database (no walk but this one runs the
        # helper). With more than 50 waiting, this walk's report was not reached in ONE pass ("0 report mails"). The helper is now run
        # pass after pass (at most 20) until this walk's three mails are in; the counts below are unchanged, so a missing or extra mail
        # still fails.
        for _ in range(20):
            r = django("run_mailer", "--once", env={"IMI_ENV": "development"})
            if len(mails_mentioning(catcher, shift)) >= 3:
                break
        new = [f for f in set(glob.glob(f"{catcher}/*")) - before_mail]
        mine = mails_mentioning(catcher, shift)          # mails, not files (several mails can share one file)
        # CHANGED ON PURPOSE (17 Nov 2026, batch A walk fix): batch A item A13 sends the Morning report e-mail when the Morning closes, to
        # its OWN recipient list (development: only morning-report@imi-dev.invalid), so this walk now makes THREE mails: the two alerts (to
        # the alert rules' address) and one "closed" report. Was: exactly 2 mails. Each mail is named, so a missing or extra one still fails.
        alerts = [t for t in mine if re.search(r"^To: alerts@imi-dev\.invalid$", t, re.M)]
        reports = [t for t in mine if re.search(r"^To: morning-report@imi-dev\.invalid$", t, re.M)]
        check("mail helper: the may-NOT and the Critical alert reached the development test inbox",
              len(alerts) == 2 and any("Alert type: may_not_commence" in t for t in alerts) and any("Alert type: critical_nc" in t for t in alerts),
              f"{len(alerts)} alert mails; {len(new)} new files")
        check("mail helper: ONE Morning report (A13) went to its own development test address, none to the alert address",
              len(reports) == 1 and "IMI Morning report:" in reports[0] and len(mine) == 3, f"{len(reports)} report mails of {len(mine)}")
        check("...addressed only to .invalid addresses", all(re.search(r"^To: \S+@\S+\.invalid$", t, re.M) for t in mine))
        check(f"phone screens checked for size and sideways scroll: {len(SCREENS_CHECKED)}", len(SCREENS_CHECKED) >= 11)
    finish()


if __name__ == "__main__":
    main()
