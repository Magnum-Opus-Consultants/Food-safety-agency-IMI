"""Batch A part 1, item A15, walk 2: ONE Critical CAR raised and closed, and a Critical still GATES NOTHING (Louis, 13 Nov 2026: a
Critical is recorded and alerted; it never blocks the Morning, MAY, the close or the second signature; R-N1).

Phone (insp1): raise a Critical on the Raise screen (the due date is PROPOSED as the record date); Production is not locked; MAY is
recorded with the Critical open; the Morning is closed with the Critical open. API phone (insp2) and the regional manager: a correction
is approved, the ONE more decision and the SECOND SIGNATURE are accepted with the Critical still open. The manager sees the Critical
alert. Then the CAR's whole life (issue, reply, check effective) on the phone under the open Critical, and the office review by the
IMI manager on the manager page closes it. Throughout: no script error, every box labelled, the signed Morning's fingerprint unchanged
by the CAR work, the chain fits.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_car_critical_gates_nothing.py"""
import secrets

from car_walk import (DESK, PHONE, Errors, card, car_of, check_on_phone, close_morning_on_phone, day, issue_on_phone, labelled, mgr_act,
                      mgr_print, mgr_row, mgr_sign_in, mgr_sign_out, morning_fingerprint, open_cars, phone_join, phone_sign_in, refresh,
                      reply_on_phone, tiny_png, wait_car)
from harness import Phone, Servers, WebSession, check, finish, watch_outside
from test_phone_page import has, tap, txt, wait_text


def main():
    from playwright.sync_api import sync_playwright
    desc = "Walk 2: carcass contaminated with ingesta (" + secrets.token_hex(3) + ", invented)"
    with Servers():
        api = Phone("insp2")
        api.open_and_fill()                                    # a complete Morning, no decision yet
        rm = WebSession("rm1")
        errs = Errors()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            p = errs.watch(b.new_context(**PHONE).new_page(), "phone")
            p.set_default_timeout(20000)
            watch_outside(p)
            phone_sign_in(p, "insp1")
            phone_join(p, api.rid)

            # ---- raise the Critical on the phone: the due date is proposed as the record date (Louis, 29 Oct)
            tap(p, "raise-nc-home")
            p.wait_for_selector('[data-testid="nc"]')
            tap(p, "sev-Critical")
            check("raise screen: a Critical proposes the record date as the due date", p.input_value('[data-testid="nc-due"]') == day(0),
                  p.input_value('[data-testid="nc-due"]'))
            check("raise screen: the Critical is said to stop nothing by itself", "does not stop the line by itself" in p.inner_text('[data-testid="nc"]'))
            tap(p, "area-Evisceration")
            tap(p, "cat-Hygiene")
            p.fill('[data-testid="nc-desc"]', desc)
            p.fill('[data-testid="nc-imm"]', "Carcass trimmed and retained (invented)")
            labelled(p, "raise a Critical")
            tap(p, "nc-save")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            c = car_of(api, desc=desc)
            check("server: the Critical is held as raised, due on the record date", c is not None and c["level"] == "Critical" and c["due_on"] == day(0), str(c))
            num = c["car_number"]
            st = api.state()
            check("server: the Critical made its one 'Critical open' line", len(st["open_holds"]) == 1, str(st["open_holds"]))

            # ---- it gates nothing: Production open, MAY recorded, Morning closed, all with the Critical open
            refresh(p)
            check("phone: Production is NOT locked by the Critical", not txt(p, "part-production-state").startswith("Locked"), txt(p, "part-production-state"))
            tap(p, "part-morning")
            tap(p, "msec-result")
            p.wait_for_selector('[data-testid="complete"]')
            check("phone: MAY is offered with the Critical open", p.locator('[data-testid="dec-may"]').is_enabled())
            tap(p, "dec-may")
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(600)
            st = api.state()
            check("server: MAY accepted with the Critical open", st["decision"]["verdict"] == "may" and len(st["open_holds"]) == 1, str(st["decision"]))
            tap(p, "back-home") if has(p, "back-home") else None
            close_morning_on_phone(p)
            st = api.state()
            check("server: the Morning closed with the Critical still open", st["closed"] is True and len(st["open_holds"]) == 1)

            # ---- the second signature is not gated either (correction approved, ONE more decision, signed again)
            req = api.send("correction.request", {"item_key": "pre.ster", "slot": 2, "proposed": {"number": "2", "value": "90"},
                                                  "reason": "Read the wrong thermometer (walk 2, invented)"})
            check("a correction request is accepted with the Critical open", req["outcome"] == "accepted", req)
            code, body = rm.post(f"manager/corrections/{req['request_id']}/approve", {"note": "ok (walk 2, invented)"})
            check("the regional manager approves it", code == 200, (code, body))
            r = api.send("decision.record", {"verdict": "may", "reasons": "", "phone_facts_hash": api.state()["facts_hash"]})
            check("the ONE more decision (MAY) is accepted with the Critical open", r["outcome"] == "accepted", r)
            r = api.send("morning.resign", {"signature_png": tiny_png(), "facts_hash": api.state()["facts_hash"]})
            check("the SECOND SIGNATURE is accepted with the Critical open", r["outcome"] == "accepted", r)
            st = api.state()
            check("server: signed again, not out of date, Critical still open", st["resigned_at"] is not None and not st["out_of_date"] and len(st["open_holds"]) == 1)
            fp0 = morning_fingerprint(api)

            # ---- recorded and alerted: the manager sees the Critical alert
            m = errs.watch(b.new_context(**DESK).new_page(), "manager")
            m.set_default_timeout(20000)
            watch_outside(m)
            mgr_sign_in(m, "rm1")
            m.wait_for_selector("[data-testid=alerts]")
            al = m.locator("[data-testid^=alert-]", has_text=api.shift)
            check("manager: the Critical alert of this day is on the regional manager's list", al.count() >= 1 and "ritical" in " ".join(al.all_inner_texts()),
                  " | ".join(al.all_inner_texts())[:300])
            row = mgr_row(m, num)
            check("register: the Critical is listed, raised, not issued", "Critical" in row.inner_text() and "raised, not issued" in row.inner_text(), row.inner_text())

            # ---- the CAR's life under the open Critical
            open_cars(p)
            issue_on_phone(p, num, name="")
            check("phone: the Critical CAR is issued (due date fixed at raise, the record date)", wait_car(p, f"car-{num}", "issued, no reply yet")
                  and f"Due {day(0)}" in card(p, f"car-{num}"), card(p, f"car-{num}"))
            check("phone: not overdue on its due date (overdue only from the next South African day)", "OVERDUE" not in card(p, f"car-{num}"), card(p, f"car-{num}"))
            reply_on_phone(p, num, "Gut nicked during evisceration (invented)", "Knife sterilised, operator retrained (invented)", day(0), "Line supervisor (invented)", True)
            check("phone: awaiting the check on site", wait_car(p, f"car-{num}", "awaiting the check on site"), card(p, f"car-{num}"))
            check_on_phone(p, num, True, note="Carcasses clean at re-check (invented)")
            check("phone: awaiting the office review", wait_car(p, f"car-{num}", "awaiting the office review"), card(p, f"car-{num}"))
            check("server: the Critical line is still open, and nothing was refused", len(api.state()["open_holds"]) == 1 and not has(p, "needs"), txt(p, "needs"))

            # ---- the IMI manager accepts (Q1: the IMI manager may review; he did not raise it)
            mgr_sign_out(m)
            mgr_sign_in(m, "imi1")
            note = mgr_act(m, num, "review", outcome_label="Accepted (closes the CAR)", reason="Seen effective (walk 2, invented)")
            check("manager (IMI manager): the Critical CAR is accepted and closed", note == f"CAR {num}: accepted.", note)
            pr = mgr_print(m, num)
            check("CAR print: Priority Critical, accepted by the IMI manager", pr["CA7"] == "Critical" and "IMI Manager Test" in pr["CA15"], str((pr["CA7"], pr["CA15"])))
            check("phone: the CAR shows closed", wait_car(p, f"car-{num}", "Status: closed"), card(p, f"car-{num}"))

            # ---- point 10
            check("the SIGNED Morning's fingerprint (after the second signature) is unchanged by the CAR work", morning_fingerprint(api) == fp0)
            mgr_sign_out(m)
            mgr_sign_in(m, "rm1")
            m.locator(f"[data-testid=ledger-{api.rid}]").wait_for()
            m.click(f"[data-testid=ledger-{api.rid}]")
            m.wait_for_selector("[data-testid=chain-check]")
            check("manager: every ledger line of the day fits", m.inner_text("[data-testid=chain-check]") == "Chain checked: every line fits.")
            errs.check("the phone and the manager page")
            b.close()
    finish()


if __name__ == "__main__":
    main()
