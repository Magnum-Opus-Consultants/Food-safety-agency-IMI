"""Batch A part 1, item A15, walk 1: ONE Major CAR to an abattoir, from the raise on the phone to closed, through TWO rounds.

Phone (insp1, 360 x 800): raise a Major with a due date; close the Morning; issue the CAR with a finger signature; the recipient took
note; the recipient's reply typed by the inspector ("NOT signed by the recipient"); check on site NOT effective with a new due date
(round 2); the second reply; check effective. Manager page (rm1, 1280 x 800): an "accepted" tried while the check is still missing is
refused IN PLAIN WORDS and nothing is shown as done (point 8); the office review accepts; N6 "Yes"; the CAR print (16 lines) and the
register print (for outside FSA too) (point 6). Throughout (point 10): no script error, every box labelled, the SIGNED Morning's
fingerprint unchanged by all the CAR work, the ledger chain fits.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_car_major_two_rounds.py"""
import secrets

from car_walk import (DESK, PHONE, Errors, car_of, card, check_on_phone, close_morning_on_phone, day, issue_on_phone, labelled, mgr_act,
                      mgr_print, mgr_row, mgr_sign_in, morning_fingerprint, open_cars, phone_join, phone_sign_in, raise_on_phone, reply_on_phone,
                      wait_car)
from harness import Phone, Servers, call, check, finish, watch_outside
from test_phone_page import has, tap, txt, wait_text

MARK = "entered by the inspector for the recipient (abattoir)"


def main():
    from playwright.sync_api import sync_playwright
    desc = "Walk 1: blood on the carcass rail (" + secrets.token_hex(3) + ", invented)"
    with Servers():
        api = Phone("insp2")
        api.open_and_fill()
        r = api.send("decision.record", {"verdict": "may", "reasons": "", "phone_facts_hash": api.state()["facts_hash"]})
        check("a MAY is on record for the walk's day (API phone)", r["outcome"] == "accepted", r)
        errs = Errors()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            p = errs.watch(b.new_context(**PHONE).new_page(), "phone")
            p.set_default_timeout(20000)
            watch_outside(p)
            phone_sign_in(p, "insp1")
            phone_join(p, api.rid)

            # ---- raise on the phone, then the Morning is closed and its fingerprint taken
            raise_on_phone(p, "Major", desc, imm="Rail cleaned at once (invented)", recipient="Floor manager (invented)", due=day(7))
            close_morning_on_phone(p)
            fp0 = morning_fingerprint(api)
            c = car_of(api, desc=desc)
            check("the server holds the Major with the new CAR number and the due date typed", c is not None and c["level"] == "Major" and c["due_on"] == day(7), str(c))
            num = c["car_number"]
            open_cars(p)
            check("phone: the CAR shows 'raised, not issued, 0 day(s)'", wait_car(p, f"car-{num}", "raised, not issued, 0 day(s)"), card(p, f"car-{num}"))
            labelled(p, "phone CAR list")

            # ---- issue (after the close: allowed, R-N5)
            issue_on_phone(p, num, name="Floor manager (invented)", paper="PAPER-W1 (invented)")
            check("phone: issued, no reply yet, due date kept", wait_car(p, f"car-{num}", "issued, no reply yet") and f"Due {day(7)}" in card(p, f"car-{num}"),
                  card(p, f"car-{num}"))
            c = car_of(api, num)
            check("server: the issue carries the recipient and the paper CAR number", c["issue"] and c["issue"]["recipient"] == "Floor manager (invented)"
                  and c["issue"]["paper_car_no"] == "PAPER-W1 (invented)", str(c["issue"]))

            # ---- the recipient took note
            tap(p, f"car-receipt-{num}")
            p.wait_for_selector('[data-testid="car-receipt"]')
            p.fill('[data-testid="car-receipt-by"]', "Floor manager (invented)")
            p.fill('[data-testid="car-receipt-on"]', day(0))
            tap(p, "car-receipt-yes")
            labelled(p, "the recipient took note")
            tap(p, "car-receipt-save")
            p.wait_for_selector('[data-testid="cars"]')
            wait_text(p, "waiting", "Nothing waiting")
            check("server: the receipt is stored", len((car_of(api, num) or {}).get("receipts", [])) == 1)

            # ---- round 1: the reply, typed by the inspector for the recipient, NOT signed on the paper CAR
            mark = reply_on_phone(p, num, "Rail not wiped between shifts (invented)", "Rail wiped every hour (invented)", day(0), "Floor manager (invented)", False)
            check("phone: the reply screen carries the mark 'entered by the inspector for the recipient (abattoir)'", MARK in mark, mark)
            check("phone: round 1 reply typed: awaiting the check on site", wait_car(p, f"car-{num}", "awaiting the check on site"), card(p, f"car-{num}"))
            line = p.locator(f'[data-testid="car-{num}"] [data-testid="car-reply-line"]').first.inner_text()
            check("phone: the reply line shows the mark and 'NOT signed by the recipient'", MARK in line and "NOT signed by the recipient" in line, line)

            # ---- point 8: the office review cannot accept a Major with no effective check: refused in plain words, nothing shown as done
            m = errs.watch(b.new_context(**DESK).new_page(), "manager")
            m.set_default_timeout(20000)
            watch_outside(m)
            mgr_sign_in(m, "rm1")
            note = mgr_act(m, num, "review", outcome_label="Accepted (closes the CAR)")
            check("manager: 'accepted' without an effective check on site is refused in plain words (no code, nothing shown as done)",
                  note.startswith("Not done") and "check on site" in note and "check_required" not in note and not note.startswith(f"CAR {num}"), note)
            check("server: the CAR is still awaiting the check on site", car_of(api, num)["status"] == "awaiting_check")

            # ---- check on site NOT effective: round 2 with its own due date
            check_on_phone(p, num, False, note="Rail still soiled at 10:00 (invented)", new_due=day(14))
            check("phone: round 2 started: issued, no reply yet, due on the new date", wait_car(p, f"car-{num}", f"Due {day(14)}")
                  and "issued, no reply yet" in card(p, f"car-{num}"), card(p, f"car-{num}"))
            c = car_of(api, num)
            check("server: current round 2, due on the new date", (c["round_no"], c["round_due_on"]) == (2, day(14)), str((c["round_no"], c["round_due_on"])))

            # ---- round 2: second reply (signed this time), check effective
            reply_on_phone(p, num, "Cleaning schedule missed the rail (invented)", "Rail added to the hourly schedule (invented)", day(0), "Floor manager (invented)", True)
            check("phone: round 2 reply: awaiting the check on site", wait_car(p, f"car-{num}", "awaiting the check on site"), card(p, f"car-{num}"))
            check_on_phone(p, num, True, note="Rail clean at 11:00 (invented)")
            check("phone: awaiting the office review", wait_car(p, f"car-{num}", "awaiting the office review"), card(p, f"car-{num}"))

            # ---- office review: accepted (rm1 did not raise it)
            note = mgr_act(m, num, "review", outcome_label="Accepted (closes the CAR)", reason="Fix seen effective on site (invented)")
            check("manager: the review is accepted", "accepted" in note and not note.startswith("Not done"), note)
            m.reload()
            row = mgr_row(m, num)
            check("register: N6 'Yes' and status closed", row.locator("[data-testid=car-n6]").inner_text() == "Yes"
                  and row.locator("[data-testid=car-status]").inner_text().startswith("closed"), row.inner_text())
            rt = row.inner_text()
            check("register: N7 carries the mark, N9 the effective check", MARK in rt and "effective: Yes" in rt, rt)
            check("manager: no Review, New due date button on a closed CAR", m.locator(f'[data-testid="car-review-{num}"]').count() == 0
                  and m.locator(f'[data-testid="car-due-{num}"]').count() == 0)

            # ---- point 6: the CAR print (16 lines, B005 V3) and the register print for outside FSA
            pr = mgr_print(m, num)
            check("CAR print: 16 numbered lines", all(f"CA{i}" in pr for i in range(1, 17)))
            check("CAR print: CA2 the CAR number, CA3 the recipient, CA7 Major", pr["CA2"] == num and pr["CA3"] == "abattoir: Floor manager (invented)"
                  and pr["CA7"] == "Major", str({k: pr[k] for k in ("CA2", "CA3", "CA7")}))
            check("CAR print: CA10 to CA13 from the counting round-2 reply, marked, signed on paper",
                  "Cleaning schedule missed the rail" in pr["CA10"] and MARK in pr["CA11"] and "signed on the paper CAR" in pr["CA13"], str({k: pr[k] for k in ("CA10", "CA11", "CA13")}))
            check("CAR print: CA14 Accepted, CA15 the regional manager, CA16 today", pr["CA14"].startswith("Accepted") and "Regional Manager Test North" in pr["CA15"]
                  and pr["CA16"] == day(0), str({k: pr[k] for k in ("CA14", "CA15", "CA16")}))
            check("CAR print: the paper CAR number and the D1 mark are on it", "PAPER-W1 (invented)" in pr["all"] and MARK in pr["marks"], str(pr["marks"]))
            m.click("[data-testid=car-print] >> text=Close")
            prx = mgr_print(m, num, external=True)
            check("CAR print for outside FSA: same CAR, recipient shown (an abattoir name follows the record's access)", prx["CA2"] == num and "Floor manager" in prx["CA3"])
            m.click("[data-testid=car-print] >> text=Close")
            check("register print for outside FSA lists the CAR", mgr_row(m, num).locator("[data-testid=car-n6]").inner_text() == "Yes")
            labelled(m, "manager page: the CAR register", root="[data-testid=cars-register]")
            code, body = call(f"cars/register?for=external&status=closed", tok=None)
            check("the register is never open to someone not signed in", code in (401, 403), code)

            # ---- the phone: closed; nothing more to type
            refresh_ok = wait_car(p, f"car-{num}", "Status: closed")
            check("phone: the CAR shows closed and offers no reply or check any more", refresh_ok and not has(p, f"car-reply-{num}") and not has(p, f"car-check-{num}"),
                  card(p, f"car-{num}"))

            # ---- point 10: the signed Morning is untouched; the chain fits
            check("the SIGNED Morning's fingerprint is unchanged by the whole CAR life", morning_fingerprint(api) == fp0, morning_fingerprint(api) + " vs " + fp0)
            code, rep = call(f"records/{api.rid}/morning-report", tok=api.tok)
            check("the Morning report is still current (not withheld) and carries the Follow-up box apart", code == 200 and rep["follow_up_box"]["not_part_of_signed_morning"] is True,
                  str(code))
            m.locator(f"[data-testid=ledger-{api.rid}]").wait_for()
            m.click(f"[data-testid=ledger-{api.rid}]")
            m.wait_for_selector("[data-testid=chain-check]")
            check("manager: every ledger line of the day fits (raise, issue, receipt, 2 replies, 2 checks, review)",
                  m.inner_text("[data-testid=chain-check]") == "Chain checked: every line fits.", m.inner_text("[data-testid=chain-check]"))
            check("no message was refused on the phone", not has(p, "needs"), txt(p, "needs"))
            errs.check("the phone and the manager page")
            b.close()
    finish()


if __name__ == "__main__":
    main()
