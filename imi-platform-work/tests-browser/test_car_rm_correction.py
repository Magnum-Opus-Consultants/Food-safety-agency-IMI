"""Batch A part 2, item A9: the regional manager's correction (72 hours since Louis, 19 Nov 2026; it was 24) of a CAR, wording AND level (design addendum 11 v2.6, 2.3 step 8,
2.5, N2; D4, D5; Louis Q2: "No correction of a CAR after the RM's 24 hours (withdraw and re-raise instead)").

Phone (insp1): raise a Major (CAR 1) and a Minor (CAR 2), close the Morning, issue CAR 1. Manager page (rm1, 1280 x 800):
1. CAR 1, inside the correction window (72 hours): the wording is corrected on a labelled form; the CAR print shows the NEW wording, "Revision 1 ... by the
   regional manager. Issued and signed by the inspector on ...", and never the old wording (also the print for outside FSA and the register).
2. CAR 2: level up Minor -> Critical (Confirm stays off until the immediate action is typed), register "level changed by the regional
   manager on ..." and "Critical open"; down to Minor: "Critical open" gone; up again: still ONE Critical alert for the day.
3. CAR 3 (raised by the API phone; its arrival set (window + 1) hours back while the correction form is open: TEST ONLY, invented data, see
   age_arrival): the correction is refused in plain words, and the screen offers "Withdraw and raise a new CAR"; that withdraws it "to be replaced" and the phone offers the replacement.
4. The ARM sees no Correct button. The phone shows "Corrected by the regional manager" with the new wording on CAR 1.
Throughout: no script error, every box labelled, the signed Morning's fingerprint unchanged by the corrections, every ledger line fits.
Bite proof: A9_BITE=1 makes the print check expect the OLD wording, so the walk must FAIL (run once that way on purpose).
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_car_rm_correction.py"""
import os
import secrets

from car_walk import correction_window_hours  # noqa: E402  (Louis 19 Nov 2026: the window is read from the server)
from car_walk import (DESK, PHONE, Errors, car_of, card, close_morning_on_phone, day, issue_on_phone, labelled, mgr_print, mgr_row,
                      mgr_sign_in, mgr_sign_out, morning_fingerprint, named, open_cars, phone_join, phone_sign_in, raise_on_phone, wait_car)
from harness import Phone, Servers, WebSession, check, django, finish, watch_outside
from test_phone_page import has, tap

BITE = os.environ.get("A9_BITE") == "1"

AGE_SQL = """
from django.db import connection, transaction
with transaction.atomic(), connection.cursor() as c:
    c.execute("ALTER TABLE ledger_messagereceipt DISABLE TRIGGER no_change")
    c.execute("UPDATE ledger_messagereceipt SET received_at = received_at - make_interval(hours => [HOURS]) WHERE message_id = "
              "(SELECT message_id FROM ledger_nonconformance WHERE car_number = %s)", [NUM])
    print("aged", c.rowcount)
    c.execute("ALTER TABLE ledger_messagereceipt ENABLE TRIGGER no_change")
"""


def age_arrival(num):
    """TEST ONLY, invented data in the development database: the CAR's raise is made to have reached the server (window + 1) hours ago (the walk
    cannot wait a day). The receipt is not on the chain, so the chain check is unaffected; nothing in the program does this."""
    r = django("shell", "-c", AGE_SQL.replace("[NUM]", repr([num])).replace("[HOURS]", str(correction_window_hours() + 1)))
    return "aged 1" in r.stdout


def open_correct(m, num):
    m.reload()
    m.wait_for_selector("[data-testid=who]")
    mgr_row(m, num)
    m.click(f'[data-testid="car-correct-{num}"]')
    m.wait_for_selector("[data-testid=car-act]")


def confirm(m):
    before = m.inner_text("[data-testid=note]")
    m.click("[data-testid=car-act-go]")
    for _ in range(40):
        now = m.inner_text("[data-testid=note]")
        if now and now != before:
            return now
        m.wait_for_timeout(250)
    return m.inner_text("[data-testid=note]")


def critical_alerts(rm, rid):
    code, body = rm.get("manager/alerts")
    return len([a for a in body.get("alerts", []) if a["alert_type"] == "critical_nc" and a["record_id"] == rid]) if code == 200 else -1


def main():
    from playwright.sync_api import sync_playwright
    tag = secrets.token_hex(3)
    d1 = f"Walk A9: knife steriliser cold at the cut-up line ({tag}, invented)"
    d1new = f"Walk A9: knife steriliser at 79 C at the slaughter floor, corrected ({tag}, invented)"
    d2 = f"Walk A9: hand-wash basin without soap ({tag}, invented)"
    d3 = f"Walk A9: lairage water trough empty ({tag}, invented)"
    with Servers():
        api = Phone("insp2")
        api.open_and_fill()
        r = api.send("decision.record", {"verdict": "may", "reasons": "", "phone_facts_hash": api.state()["facts_hash"]})
        check("a MAY is on record for the walk's day (API phone)", r["outcome"] == "accepted", r)
        rm = WebSession("rm1")
        errs = Errors()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            p = errs.watch(b.new_context(**PHONE).new_page(), "phone")
            p.set_default_timeout(20000)
            watch_outside(p)
            phone_sign_in(p, "insp1")
            phone_join(p, api.rid)
            raise_on_phone(p, "Major", d1, imm="Knives replaced (invented)", due=day(5), area="Cut-up", cat="Equipment")
            raise_on_phone(p, "Minor", d2, due=day(5), area="Slaughter floor", cat="Hygiene")
            close_morning_on_phone(p)
            fp0 = morning_fingerprint(api)
            n1 = car_of(api, desc=d1)["car_number"]
            n2 = car_of(api, desc=d2)["car_number"]
            open_cars(p)
            wait_car(p, f"car-{n1}", "raised, not issued")
            issue_on_phone(p, n1, name="")
            check("phone: CAR 1 issued", wait_car(p, f"car-{n1}", "issued, no reply yet"), card(p, f"car-{n1}"))
            r = api.send("nc.raise", {"area": "Lairage", "category": "Animal welfare", "level": "Minor", "description": d3, "due_on": day(5)})
            check("API phone: CAR 3 raised", r["outcome"] == "accepted", r)
            n3 = r["car_number"]

            m = errs.watch(b.new_context(**DESK).new_page(), "manager")
            m.set_default_timeout(20000)
            watch_outside(m)

            # ---- the ARM is not offered a correction (only the regional manager corrects)
            mgr_sign_in(m, "arm1")
            mgr_row(m, n1)
            check("manager (ARM): no Correct button", m.locator(f'[data-testid="car-correct-{n1}"]').count() == 0)
            mgr_sign_out(m)

            # ---- 1. wording correction of the ISSUED CAR 1, inside the correction window
            mgr_sign_in(m, "rm1")
            open_correct(m, n1)
            check("correction form: starts from the current wording", m.input_value("[data-testid=car-correct-desc]") == d1, m.input_value("[data-testid=car-correct-desc]"))
            m.fill("[data-testid=car-correct-desc]", d1new)
            m.select_option("[data-testid=car-correct-area]", "Slaughter floor")
            check("correction form: Confirm stays off without a reason", m.locator("[data-testid=car-act-go]").is_disabled())
            m.fill("[data-testid=car-act-reason]", "Wrong area and temperature typed (walk A9, invented)")
            labelled(m, f"manager: correction form of CAR {n1}", root="[data-testid=car-act]")
            named(m, "manager page with the correction form open")
            note = confirm(m)
            check("manager: CAR 1 corrected, Revision 1 said in plain words", note.startswith(f"CAR {n1} corrected by the regional manager") and "Revision 1" in note, note)
            pr = mgr_print(m, n1)
            want = d1 if BITE else d1new                           # A9_BITE=1: a deliberately wrong expectation (the walk must fail)
            check("CAR 1 print: the NEW wording on line CA8 and the corrected area on CA4", pr["CA8"] == want and pr["CA4"] == "Slaughter floor", pr["CA8"] + " | " + pr["CA4"])
            check("CAR 1 print: 'Revision 1. Revised on ..., by the regional manager. Issued and signed by the inspector on ...'",
                  bool(pr["marks"]) and pr["marks"][0].startswith("Revision 1. Revised on ") and "by the regional manager. Issued and signed by the inspector on" in pr["marks"][0], str(pr["marks"]))
            check("CAR 1 print: the old wording is nowhere on it", d1 not in pr["all"] and "Cut-up" not in pr["CA4"])
            m.click("[data-testid=car-print] >> text=Close")
            pre = mgr_print(m, n1, external=True)
            check("CAR 1 print for outside FSA: new wording, never the old", pre["CA8"] == d1new and d1 not in pre["all"], pre["CA8"])
            m.click("[data-testid=car-print] >> text=Close")
            m.locator("[data-testid=cars-external]").click()
            m.wait_for_timeout(300)
            row = mgr_row(m, n1)
            check("register: CAR 1 shows the corrected area and never the old wording", "Slaughter floor" in row.inner_text() and d1 not in m.inner_text("[data-testid=cars-register]"), row.inner_text())
            check("phone: CAR 1 shows 'Corrected by the regional manager' with the new wording",
                  wait_car(p, f"car-{n1}", "Corrected by the regional manager") and d1new in card(p, f"car-{n1}") and d1 not in card(p, f"car-{n1}"), card(p, f"car-{n1}"))

            # ---- 2. level up and down on CAR 2: Minor -> Critical -> Minor -> Critical; ONE Critical alert in all
            a0 = critical_alerts(rm, api.rid)
            open_correct(m, n2)
            m.click("[data-testid=car-correct-level-Critical]")
            m.fill("[data-testid=car-act-reason]", "It is a Critical (walk A9, invented)")
            check("correction form: Confirm stays off for a Critical without the immediate action", m.locator("[data-testid=car-act-go]").is_disabled())
            m.fill("[data-testid=car-correct-imm]", "Basin closed, soap brought (invented)")
            labelled(m, f"manager: level correction of CAR {n2}", root="[data-testid=car-act]")
            note = confirm(m)
            check("manager: CAR 2 raised to Critical", note.startswith(f"CAR {n2} corrected") and "level now Critical" in note, note)
            m.reload()
            row = mgr_row(m, n2)
            check("register: CAR 2 Critical, 'level changed by the regional manager on ...', 'Critical open'",
                  row.locator("[data-testid=car-n5]").inner_text().startswith("Critical") and "level changed by the regional manager on " in row.inner_text()
                  and row.locator("[data-testid=car-critical-open]").count() == 1, row.inner_text())
            check("one Critical alert made by the level change", critical_alerts(rm, api.rid) == a0 + 1, (a0, critical_alerts(rm, api.rid)))
            open_correct(m, n2)
            m.click("[data-testid=car-correct-level-Minor]")
            m.fill("[data-testid=car-act-reason]", "Not a Critical after all (walk A9, invented)")
            note = confirm(m)
            check("manager: CAR 2 lowered to Minor", "level now Minor" in note, note)
            m.reload()
            row = mgr_row(m, n2)
            check("register: CAR 2 Minor, 'Critical open' gone", row.locator("[data-testid=car-n5]").inner_text().startswith("Minor")
                  and row.locator("[data-testid=car-critical-open]").count() == 0, row.inner_text())
            open_correct(m, n2)
            m.click("[data-testid=car-correct-level-Critical]")
            m.fill("[data-testid=car-act-reason]", "Critical after all (walk A9, invented)")
            note = confirm(m)
            m.reload()
            row = mgr_row(m, n2)
            check("register: CAR 2 Critical open again", "level now Critical" in note and row.locator("[data-testid=car-critical-open]").count() == 1, note)
            check("still ONE Critical alert for the day after up, down and up again (D4)", critical_alerts(rm, api.rid) == a0 + 1, (a0, critical_alerts(rm, api.rid)))
            pr2 = mgr_print(m, n2)
            check("CAR 2 print (not issued): level Critical, no revision line", pr2["CA7"] == "Critical" and not any(x.startswith("Revision") for x in pr2["marks"]), str(pr2["marks"]))
            m.click("[data-testid=car-print] >> text=Close")

            # ---- 3. after the correction window: refused in words, and the screen offers withdraw-and-raise-new.
            # P3 register C (CHANGED ON PURPOSE): "Correct (72 hours)" is shown only while the window runs, so the form is opened while they
            # still runs and it passes while the form is open (the arrival is set window + 1 hours back THEN): the server refuses, as before.
            open_correct(m, n3)
            m.fill("[data-testid=car-correct-desc]", d3 + " (too late)")
            m.fill("[data-testid=car-act-reason]", "Late correction (walk A9, invented)")
            check("CAR 3's arrival set (window + 1) hours back while the form is open (test only)", age_arrival(n3))
            note = confirm(m)
            check("manager: the late correction is refused in plain words (no code)",
                  note.startswith(f"Not corrected: the {correction_window_hours()} hours for a correction are over") and "correction_window_closed" not in note, note)
            check("manager: the screen offers 'Withdraw and raise a new CAR'", m.locator("[data-testid=car-correct-offer-withdraw]").count() == 1)
            m.click("[data-testid=car-correct-offer-withdraw]")
            m.wait_for_selector("[data-testid=car-act-reason]")
            check("the offer opens the withdrawal 'to be replaced'", "Withdraw CAR " + n3 in m.inner_text("[data-testid=car-act]")
                  and m.locator("[data-testid=car-act] input[type=radio]").first.is_checked())
            m.fill("[data-testid=car-act-reason]", "Wrong wording found after the correction window (walk A9, invented)")
            labelled(m, f"manager: withdrawal of CAR {n3} from the offer", root="[data-testid=car-act]")
            note = confirm(m)
            check("manager: CAR 3 withdrawn to be replaced", note == f"CAR {n3} withdrawn. Its text and history stay as evidence.", note)
            check("phone: CAR 3 offers the replacement", wait_car(p, f"car-{n3}", "awaiting replacement") and has(p, f"car-replace-{n3}"), card(p, f"car-{n3}"))

            # ---- the signed Morning and the chain
            check("the SIGNED Morning's fingerprint is unchanged by the corrections", morning_fingerprint(api) == fp0)
            m.locator(f"[data-testid=ledger-{api.rid}]").wait_for()
            m.click(f"[data-testid=ledger-{api.rid}]")
            m.wait_for_selector("[data-testid=chain-check]")
            check("manager: every ledger line of the day fits", m.inner_text("[data-testid=chain-check]") == "Chain checked: every line fits.")
            check("manager ledger view: the old wording is in the history there (managers only)", d1 in m.inner_text("main"))
            check("no message was refused on the phone", not has(p, "needs"))
            errs.check("the phone and the manager page")
            b.close()
    finish()


if __name__ == "__main__":
    main()
