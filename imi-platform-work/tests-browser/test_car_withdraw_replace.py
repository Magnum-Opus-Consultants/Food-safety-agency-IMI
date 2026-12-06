"""Batch A part 1, item A15, walk 4: ONE CAR withdrawn AFTER its close and replaced (Louis, Q2 and Q3 confirmed; second sheet answer 3:
"it can end up in a legal environment": the withdrawn CAR and its whole history stay, marked "WITHDRAWN, replaced by CAR ...").

Phone (insp1): raise a Minor (with a fault in it), close the Morning, issue, reply; manager (rm1) accepts: closed. Then: the raiser
cannot withdraw it (server), the assistant regional manager is not offered Withdraw, the regional manager withdraws it "to be replaced"
with a reason: register and print show "WITHDRAWN, awaiting replacement"; the phone shows it withdrawn and offers the replacement (and
no reply any more). The inspector raises the replacement FROM the withdrawn CAR: the Raise screen names the old CAR and proposes its due
date. Afterwards the old CAR keeps its whole history (reply, review) and reads "WITHDRAWN, replaced by CAR <new>"; the new one reads
"Replaces CAR <old>" on the register and the print. Throughout: no script error, every box labelled, the signed Morning's fingerprint
unchanged, the chain fits.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_car_withdraw_replace.py"""
import secrets

from car_walk import (DESK, PHONE, Errors, car_of, card, close_morning_on_phone, day, issue_on_phone, labelled, mgr_act, mgr_print, mgr_row,
                      mgr_sign_in, mgr_sign_out, morning_fingerprint, open_cars, phone_join, phone_sign_in, raise_on_phone, reply_on_phone, wait_car)
from harness import Phone, Servers, WebSession, check, finish, watch_outside
from test_phone_page import has, tap, txt, wait_text

REASON = "Wrong area and wrong wording on the CAR; legal risk (walk 4, invented)"


def main():
    from playwright.sync_api import sync_playwright
    tag = secrets.token_hex(3)
    desc = f"Walk 4: knife steriliser cold at the cut-up line ({tag}, invented)"
    desc2 = f"Walk 4: knife steriliser below 82 at the slaughter floor ({tag}, invented, the replacement)"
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
            raise_on_phone(p, "Minor", desc, rtype="abattoir", due=day(5), area="Cut-up", cat="Equipment")
            close_morning_on_phone(p)
            fp0 = morning_fingerprint(api)
            old = car_of(api, desc=desc)
            num = old["car_number"]
            open_cars(p)
            wait_car(p, f"car-{num}", "raised, not issued")
            issue_on_phone(p, num, name="")
            wait_car(p, f"car-{num}", "issued, no reply yet")
            reply_on_phone(p, num, "Element failed (invented)", "Element replaced (invented)", day(0), "Maintenance (invented)", True)
            check("phone: the Minor is awaiting the office review (no check needed for a Minor)", wait_car(p, f"car-{num}", "awaiting the office review"), card(p, f"car-{num}"))

            m = errs.watch(b.new_context(**DESK).new_page(), "manager")
            m.set_default_timeout(20000)
            watch_outside(m)
            mgr_sign_in(m, "rm1")
            note = mgr_act(m, num, "review", outcome_label="Accepted (closes the CAR)")
            check("manager: the CAR is accepted and closed", note == f"CAR {num}: accepted.", note)

            # ---- who may withdraw: never the raiser, not the ARM
            code, body = WebSession("insp1").post(f"records/{api.rid}/cars/{old['nc_id']}/withdraw", {"kind": "to_be_replaced", "reason": "mine (walk 4)"})
            check("the raiser's own withdrawal is refused", code in (403, 409), (code, body))
            mgr_sign_out(m)
            mgr_sign_in(m, "arm1")
            mgr_row(m, num)
            check("manager (ARM): no Withdraw button", m.locator(f'[data-testid="car-withdraw-{num}"]').count() == 0)
            mgr_sign_out(m)

            # ---- the regional manager withdraws the CLOSED CAR "to be replaced"
            mgr_sign_in(m, "rm1")
            mgr_row(m, num)
            m.click(f'[data-testid="car-withdraw-{num}"]')
            m.wait_for_selector("[data-testid=car-act]")
            check("manager: Confirm stays off without a reason", m.locator("[data-testid=car-act-go]").is_disabled())
            m.locator("[data-testid=car-act] button", has_text="Cancel").click()
            note = mgr_act(m, num, "withdraw", wkind_label="To be replaced", reason=REASON)
            check("manager: withdrawn; text and history stay", note == f"CAR {num} withdrawn. Its text and history stay as evidence.", note)
            m.reload()
            row = mgr_row(m, num)
            check("register: N6 'Withdrawn', N7 'WITHDRAWN, awaiting replacement' with who and why",
                  row.locator("[data-testid=car-n6]").inner_text() == "Withdrawn" and "WITHDRAWN, awaiting replacement (to be replaced; by Regional Manager Test North" in row.inner_text()
                  and REASON in row.inner_text(), row.inner_text())
            check("manager: no Withdraw button on a withdrawn CAR", m.locator(f'[data-testid="car-withdraw-{num}"]').count() == 0)

            # ---- the phone: withdrawn, awaiting replacement; the replacement is raised FROM it
            check("phone: the CAR shows withdrawn, awaiting replacement", wait_car(p, f"car-{num}", "awaiting replacement")
                  and "Status: withdrawn" in card(p, f"car-{num}"), card(p, f"car-{num}"))
            check("phone: no reply offered on a withdrawn CAR", not has(p, f"car-reply-{num}") and not has(p, f"car-receipt-{num}"))
            check("phone: the replacement is offered on the withdrawn CAR", has(p, f"car-replace-{num}"))
            tap(p, f"car-replace-{num}")
            p.wait_for_selector('[data-testid="nc"]')
            check("raise screen: names the CAR it replaces", f"Replaces CAR {num}" in txt(p, "nc-replaces"), txt(p, "nc-replaces"))
            check("raise screen: proposes the old CAR's due date (R5-D2b)", p.input_value('[data-testid="nc-due"]') == day(5), p.input_value('[data-testid="nc-due"]'))
            tap(p, "sev-Minor")
            check("raise screen: picking the level keeps the proposed due date", p.input_value('[data-testid="nc-due"]') == day(5))
            tap(p, "area-Slaughter floor")
            tap(p, "cat-Equipment")
            p.fill('[data-testid="nc-desc"]', desc2)
            labelled(p, "raise the replacement")
            tap(p, "nc-save")
            p.wait_for_selector('[data-testid="cars"], [data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            new = car_of(api, desc=desc2)
            check("server: the replacement names the withdrawn CAR, no flag", new is not None and (new.get("replaces_car_ref") or _detail_ref(api, new)) == num
                  and not [f for f in new["raise_flags"] if "replace" in f], str(new and new["raise_flags"]))
            num2 = new["car_number"]

            # ---- both CARs, linked both ways; the old one keeps its whole history
            m.reload()
            row = mgr_row(m, num)
            check("register: the old CAR reads 'WITHDRAWN, replaced by CAR <new>'", f"WITHDRAWN, replaced by CAR {num2}" in row.inner_text(), row.inner_text())
            row2 = mgr_row(m, num2)
            check("register: the new CAR reads 'Replaces CAR <old>'", f"Replaces CAR {num}" in row2.inner_text(), row2.inner_text())
            pr = mgr_print(m, num)
            check("old CAR print: marked WITHDRAWN, replaced by the new CAR, history kept (reply and the accepted review still printed)",
                  pr["marks"] and pr["marks"][0].startswith(f"WITHDRAWN, replaced by CAR {num2}") and "Element failed" in pr["CA10"] and pr["CA14"].startswith("Accepted"),
                  str(pr["marks"]) + " | " + pr["CA10"] + " | " + pr["CA14"])
            m.click("[data-testid=car-print] >> text=Close")
            pr2 = mgr_print(m, num2)
            check("new CAR print: 'Replaces CAR <old>'", f"Replaces CAR {num}" in pr2["marks"], str(pr2["marks"]))
            check("phone: the old CAR shows replaced and offers no second replacement; the new CAR is listed",
                  wait_car(p, f"car-{num2}", "raised, not issued") and not has(p, f"car-replace-{num}"), card(p, f"car-{num}"))

            check("the SIGNED Morning's fingerprint is unchanged (withdrawal and replacement are not Morning answers)", morning_fingerprint(api) == fp0)
            m.locator(f"[data-testid=ledger-{api.rid}]").wait_for()
            m.click(f"[data-testid=ledger-{api.rid}]")
            m.wait_for_selector("[data-testid=chain-check]")
            check("manager: every ledger line of the day fits", m.inner_text("[data-testid=chain-check]") == "Chain checked: every line fits.")
            check("no message was refused on the phone", not has(p, "needs"), txt(p, "needs"))
            errs.check("the phone and the manager page")
            b.close()
    finish()


def _detail_ref(api, c):
    """The replacement link as the server holds it (nc_detail.replaces_car_ref), read from the register."""
    code, body = WebSession("rm1").get("cars/register")
    return next((r.get("replaces") for r in body.get("rows", []) if r["N2"] == c["car_number"]), None) if code == 200 else None


if __name__ == "__main__":
    main()
