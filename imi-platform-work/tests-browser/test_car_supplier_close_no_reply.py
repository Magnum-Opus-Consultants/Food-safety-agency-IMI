"""Batch A part 1, item A15, walk 3: ONE CAR to a SUPPLIER, closed WITHOUT a reply (Louis, second sheet answer 2: the regional manager,
head office or the IMI manager, with a written reason; never the person who raised it).

Phone (insp1): raise a Major to a supplier, close the Morning, issue the CAR (the supplier's name is required at issue). Manager page:
the assistant regional manager is NOT offered 'close without reply'; the raiser cannot do it (refused by the server); head office must
type a reason (the Confirm button stays off without one), then closes it without reply. Register N6 "Yes (closed without reply)" with
the reason in N7; the CAR print says so; the phone shows it closed. Throughout: no script error, every box labelled, the signed Morning's
fingerprint unchanged by the CAR work, the chain fits.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_car_supplier_close_no_reply.py"""
import secrets

from car_walk import (DESK, PHONE, Errors, car_of, card, close_morning_on_phone, day, issue_on_phone, labelled, mgr_act, mgr_print, mgr_row,
                      mgr_sign_in, mgr_sign_out, morning_fingerprint, open_cars, phone_join, phone_sign_in, raise_on_phone, sign_canvas, wait_car)
from harness import Phone, Servers, WebSession, check, finish, watch_outside
from test_phone_page import has, txt

SUPPLIER = "Invented Hides CC, collection supervisor (invented)"
REASON = "Supplier closed its depot; no reply will come (walk 3, invented)"


def main():
    from playwright.sync_api import sync_playwright
    desc = "Walk 3: hides collected late, lairage smell (" + secrets.token_hex(3) + ", invented)"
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
            raise_on_phone(p, "Major", desc, imm="Hides moved out of the lairage (invented)", rtype="supplier", recipient=SUPPLIER, due=day(3), area="Lairage")
            close_morning_on_phone(p)
            fp0 = morning_fingerprint(api)
            c = car_of(api, desc=desc)
            check("server: the CAR is to a supplier, named", c is not None and c["recipient_type"] == "supplier" and c["recipient"] == SUPPLIER, str(c and (c["recipient_type"], c["recipient"])))
            num = c["car_number"]
            open_cars(p)
            wait_car(p, f"car-{num}", "raised, not issued")
            check("phone: the CAR line says 'To the supplier (name)'", f"To the supplier ({SUPPLIER})" in card(p, f"car-{num}"), card(p, f"car-{num}"))
            issue_on_phone(p, num)                              # the name typed at raise is filled in on the issue screen
            check("phone: the supplier's CAR is issued", wait_car(p, f"car-{num}", "issued, no reply yet"), card(p, f"car-{num}"))

            m = errs.watch(b.new_context(**DESK).new_page(), "manager")
            m.set_default_timeout(20000)
            watch_outside(m)
            # ---- the assistant regional manager may review, but is not offered 'close without reply'
            mgr_sign_in(m, "arm1")
            row = mgr_row(m, num)
            check("register (ARM): the supplier and its name are shown (a supplier's name follows the record's access)",
                  row.locator("[data-testid=car-recipient]").inner_text() == f"supplier: {SUPPLIER}", row.locator("[data-testid=car-recipient]").inner_text())
            m.click(f'[data-testid="car-review-{num}"]')
            m.wait_for_selector("[data-testid=car-review-form]")
            check("manager (ARM): 'Closed without the recipient's reply' is NOT offered", m.locator("[data-testid=car-review-form] label", has_text="Closed without").count() == 0)
            m.locator("[data-testid=car-act] button", has_text="Cancel").click()
            mgr_sign_out(m)

            # ---- the raiser (an inspector) cannot close it without reply: refused by the server
            ws = WebSession("insp1")
            code, body = ws.post(f"records/{api.rid}/cars/{c['nc_id']}/review", {"outcome": "closed_no_reply", "text": "I give up (walk 3)", "signature_png": ""})
            check("the raiser's own 'close without reply' is refused", code in (403, 409), (code, body))
            check("server: still issued, not closed", car_of(api, num)["status"] == "issued")

            # ---- head office: the reason is required, then closed without reply
            mgr_sign_in(m, "ho1")
            mgr_row(m, num)
            m.click(f'[data-testid="car-review-{num}"]')
            m.wait_for_selector("[data-testid=car-review-form]")
            m.locator("[data-testid=car-review-form] label", has_text="Closed without the recipient's reply").click()
            sign_canvas(m, "car-review-sig")
            check("manager (head office): Confirm stays off without a written reason", m.locator("[data-testid=car-act-go]").is_disabled())
            labelled(m, "manager: close-without-reply form", root="[data-testid=car-act]")
            m.locator("[data-testid=car-act] button", has_text="Cancel").click()
            note = mgr_act(m, num, "review", outcome_label="Closed without the recipient's reply", reason=REASON)
            check("manager (head office): closed without reply", note == f"CAR {num}: closed no reply.", note)
            m.reload()
            row = mgr_row(m, num)
            check("register: N6 'Yes (closed without reply)', the reason in N7, status closed",
                  row.locator("[data-testid=car-n6]").inner_text() == "Yes (closed without reply)" and f"Closed without reply: {REASON}" in row.inner_text()
                  and row.locator("[data-testid=car-status]").inner_text().startswith("closed"), row.inner_text())
            pr = mgr_print(m, num)
            check("CAR print: CA14 'Closed without the recipient's reply' with the reason, the mark, CA10 to CA13 empty",
                  pr["CA14"].startswith("Closed without the recipient's reply") and REASON in pr["CA14"] and "closed without reply" in pr["marks"]
                  and all(pr[k] == "" for k in ("CA10", "CA11", "CA12", "CA13")), str({k: pr[k] for k in ("CA10", "CA14")}) + str(pr["marks"]))
            check("CAR print: CA3 the supplier and its name", pr["CA3"] == f"supplier: {SUPPLIER}", pr["CA3"])
            check("phone: the CAR shows closed; no reply offered any more", wait_car(p, f"car-{num}", "Status: closed") and not has(p, f"car-reply-{num}"), card(p, f"car-{num}"))

            check("the SIGNED Morning's fingerprint is unchanged by the CAR work", morning_fingerprint(api) == fp0)
            mgr_sign_out(m)
            mgr_sign_in(m, "rm1")
            m.locator(f"[data-testid=ledger-{api.rid}]").wait_for()
            m.click(f"[data-testid=ledger-{api.rid}]")
            m.wait_for_selector("[data-testid=chain-check]")
            check("manager: every ledger line of the day fits", m.inner_text("[data-testid=chain-check]") == "Chain checked: every line fits.")
            check("no message was refused on the phone", not has(p, "needs"), txt(p, "needs"))
            errs.check("the phone and the manager page")
            b.close()
    finish()


if __name__ == "__main__":
    main()
