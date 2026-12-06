"""Batch A part 1, item A15, walk 5: a CAR against an FSA STAFF member (design addendum 11 section 2.3.1; Louis, second sheet answers 1 and 4).

CAR A, against inspector insp2 (an app user), raised by insp1 on his PHONE, picking insp2 from the abattoir's list of FSA people (batch A
part 2, PICKLIST, Louis 17 Nov 2026: "yes"; the list never offers insp1 himself; labels and 44 px touch size at 360 x 800), issued on insp1's PHONE: the phone shows the type "FSA staff" only and "Internal: directed at FSA staff"; the recipient gets an
in-app line; a reply typed by the recipient HIMSELF is stored, flagged and does not count; insp1 types the reply for him (mark "for the
recipient (FSA staff)") and checks it on site. Who sees the NAME: the regional manager in scope and the IMI manager; NOT the assistant
regional manager, head office, a vet, the phone, nor any print for outside FSA. Who may sign it off: only the regional manager or the
IMI manager (the ARM's review and head office's close without reply are refused in plain words); rm1 accepts.
CAR B, against the regional manager rm1 himself (a manager is never on the phone's list, so it is raised by an API phone; the server stores
it and flags "not on the list", never refuses): rm1 cannot close it (refused: it is directed at him); the IMI manager closes it
without reply. Throughout: no script error, every box labelled, the signed Morning's fingerprint unchanged, the chain fits.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_car_fsa_staff.py"""
import secrets

from car_walk import (DESK, PHONE, Errors, car_of, card, check_on_phone, close_morning_on_phone, day, issue_on_phone, labelled, mgr_act,
                      mgr_print, mgr_row, mgr_sign_in, mgr_sign_out, morning_fingerprint, open_cars, phone_join, phone_sign_in, reply_on_phone,
                      tiny_png, wait_car)
from harness import Phone, Servers, call, check, django, finish, watch_outside
from test_phone_page import has, tap, txt
from staff_pick import detail_of, open_staff_raise, pick_options, save_raise, size_checks

NAME2 = "Inspector Test 2 (invented)"
NAME_RM = "Regional Manager Test North (invented)"


NAME1 = "Inspector Test 1 (invented)"


def person_id(login):
    r = django("shell", "-c", f"from people.models import Person; print('PID=' + str(Person.objects.get(login_name='{login}').pk))")
    return next(x[4:] for x in r.stdout.split() if x.startswith("PID="))


def recipient_row_text(m, num):
    return mgr_row(m, num).inner_text()


def main():
    from playwright.sync_api import sync_playwright
    tag = secrets.token_hex(3)
    desc = f"Walk 5: inspector left the line unattended ({tag}, invented)"
    desc_b = f"Walk 5: regional manager did not send the rota ({tag}, invented)"
    with Servers():
        api2 = Phone("insp2")
        api2.open_and_fill()
        r = api2.send("decision.record", {"verdict": "may", "reasons": "", "phone_facts_hash": api2.state()["facts_hash"]})
        check("a MAY is on record for the walk's day (API phone)", r["outcome"] == "accepted", r)
        errs = Errors()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            p = errs.watch(b.new_context(**PHONE).new_page(), "phone")
            p.set_default_timeout(20000)
            watch_outside(p)
            phone_sign_in(p, "insp1")
            phone_join(p, api2.rid)
            close_morning_on_phone(p)
            fp0 = morning_fingerprint(api2)

            # ---- CAR A against insp2 (a user), raised by insp1 on the PHONE, picking him from the abattoir's list of FSA people (PICKLIST)
            api1 = Phone("insp1").join(api2)
            open_staff_raise(p, "Major", desc, imm="Second inspector called to the line (invented)")
            names = pick_options(p)
            check("phone: the pick list offers the abattoir's other inspector, with his role", f"{NAME2} (inspector)" in names, str(names))
            check("phone: the pick list never offers the raiser himself", not any(NAME1 in x for x in names), str(names))
            check("phone: the pick list offers no regional manager", not any("Regional Manager" in x for x in names), str(names))
            check("phone: the typed fallback is offered and says 'not linked to a person'", has(p, "nc-recipient")
                  and "not linked to a person" in p.inner_text('[data-testid="nc-staff"]'), p.inner_text('[data-testid="nc-staff"]'))
            p.select_option('[data-testid="nc-staff-pick"]', label=f"{NAME2} (inspector)")
            check("phone: picking the person says the CAR is linked to him, and the typed box goes", NAME2 in txt(p, "nc-staff-linked")
                  and not has(p, "nc-recipient"), txt(p, "nc-staff"))
            size_checks(p, "Raise screen, FSA staff picked (360 x 800)")
            save_raise(p, due=day(4))
            det = detail_of(desc)
            check("the raise picked on the phone is linked to insp2 (recipient_person), no flag, no name typed", det["person"] == "insp2"
                  and det["flags"] == [] and det["recipient"] == "", str(det))
            num = car_of(api2, desc=desc)["car_number"]
            open_cars(p)
            wait_car(p, f"car-{num}", "raised, not issued")
            check("phone: the CAR shows the type 'FSA staff' only, never the name", "To the FSA staff." in card(p, f"car-{num}") and NAME2 not in card(p, f"car-{num}"),
                  card(p, f"car-{num}"))
            tap(p, f"car-issue-{num}")
            p.wait_for_selector('[data-testid="car-issue"]')
            check("phone issue screen: 'Internal: directed at FSA staff'", "Internal: directed at FSA staff" in txt(p, "car-internal"), txt(p, "car-issue"))
            # CHANGED ON PURPOSE (19 Nov 2026, fix batch 4 item 4): the CAR is linked to the person picked at the raise, so the issue screen
            # asks for no name (it used to show an empty name box and require a typed name); the person's name is still never shown
            check("phone issue screen: linked to the person picked at the raise, no name box, no name shown", has(p, "car-issue-linked")
                  and not has(p, "car-issue-name") and NAME2 not in txt(p, "car-issue"), txt(p, "car-issue"))
            tap(p, "car-issue-back")
            p.wait_for_selector('[data-testid="cars"]')
            issue_on_phone(p, num)
            check("phone: the staff CAR is issued", wait_car(p, f"car-{num}", "issued, no reply yet"), card(p, f"car-{num}"))
            code, notes = call("me/notifications", tok=api2.tok)
            check("the recipient (insp2) has an in-app line about the CAR issued to him (no e-mail)", code == 200 and num in str(notes), str(notes)[:300])

            # ---- the recipient types his own reply: stored, flagged, does not count
            nc_id = car_of(api2, num)["nc_id"]
            r = api2.send("nc.reply", {"nc_id": nc_id, "root_cause": "I was called away (invented)", "corrective_action": "Will not happen again (invented)",
                                       "signed_on_paper": True, "round_no": 1})
            c = car_of(api2, num)
            own = [x for x in c["replies"] if "typed by the recipient: does not count" in x["flag_texts"]]
            check("the recipient's OWN reply is stored, flagged 'typed by the recipient', does not count; the CAR is still 'issued'",
                  r["outcome"] == "accepted" and len(own) == 1 and not own[0]["counts"] and c["status"] == "issued", str((r, c["status"], [x["flags"] for x in c["replies"]])))

            # ---- insp1 types the reply FOR the recipient, then checks on site
            mark = reply_on_phone(p, num, "Relief roster had a gap (invented)", "Roster fixed; relief named daily (invented)", day(0), "Line inspector (invented)", True)
            check("phone: the reply is marked 'entered by the inspector for the recipient (FSA staff)'", "for the recipient (FSA staff)" in mark, mark)
            wait_car(p, f"car-{num}", "awaiting the check on site")
            check_on_phone(p, num, True, note="Line attended at re-check (invented)")
            check("phone: awaiting the office review", wait_car(p, f"car-{num}", "awaiting the office review"), card(p, f"car-{num}"))
            check("phone: the name of the staff member is nowhere on the phone's CAR list", NAME2 not in p.inner_text('[data-testid="cars"]'))

            # ---- who sees the name, who may sign off
            m = errs.watch(b.new_context(**DESK).new_page(), "manager")
            m.set_default_timeout(20000)
            watch_outside(m)
            for login in ("arm1", "ho1"):
                mgr_sign_in(m, login)
                rt = recipient_row_text(m, num)
                check(f"register ({login}): 'FSA staff' only, never the name", "FSA staff" in rt and NAME2 not in rt, rt)
                pr = mgr_print(m, num)
                check(f"CAR print ({login}): 'Internal: directed at FSA staff', no name", "Internal: directed at FSA staff" in pr["internal"] and NAME2 not in pr["all"], pr["CA3"])
                m.click("[data-testid=car-print] >> text=Close")
                if login == "arm1":
                    note = mgr_act(m, num, "review", outcome_label="Accepted (closes the CAR)", reason="ARM tries (walk 5)")
                else:
                    note = mgr_act(m, num, "review", outcome_label="Closed without the recipient's reply", reason="HO tries (walk 5)")
                check(f"manager ({login}): signing off a CAR to FSA staff is refused in plain words", note.startswith("Not done:") and "_" not in note
                      and "regional manager or the IMI manager" in note, note)
                mgr_sign_out(m)
            mgr_sign_in(m, "vet1")
            reg = m.locator("[data-testid=cars-register]")
            check("vet: the staff member's name is not on the vet's page", NAME2 not in m.inner_text("main"),
                  "register shown" if reg.count() else "no register for a vet")
            mgr_sign_out(m)
            mgr_sign_in(m, "imi1")
            check("register (IMI manager): the staff member's NAME is shown", NAME2 in recipient_row_text(m, num), recipient_row_text(m, num))
            mgr_sign_out(m)
            mgr_sign_in(m, "rm1")
            check("register (his regional manager): the NAME is shown", NAME2 in recipient_row_text(m, num), recipient_row_text(m, num))
            prx = mgr_print(m, num, external=True)
            check("CAR print for outside FSA (regional manager): the name is hidden, 'FSA staff' only", NAME2 not in prx["all"] and prx["CA3"] == "FSA staff: FSA staff",
                  prx["CA3"])
            check("register print for outside FSA (regional manager): the name is hidden", NAME2 not in recipient_row_text(m, num), recipient_row_text(m, num))
            m.click("[data-testid=car-print] >> text=Close")
            m.locator("[data-testid=cars-external]").click()
            note = mgr_act(m, num, "review", outcome_label="Accepted (closes the CAR)", reason="Seen effective (walk 5, invented)")
            check("manager (regional manager): the staff CAR is accepted", note == f"CAR {num}: accepted.", note)
            check("server: CAR A closed", car_of(api2, num)["status"] == "closed")

            # ---- CAR B against the regional manager himself: he may not close it; the IMI manager does
            rb = api1.send("nc.raise", {"level": "Minor", "area": "Other", "category": "Records", "description": desc_b, "recipient_type": "fsa_staff",
                                        "recipient": "Regional manager (invented)", "recipient_person_id": person_id("rm1"), "due_on": day(2)})
            check("CAR B against the regional manager is accepted", rb["outcome"] == "accepted", rb)
            check("CAR B: a manager is not on the phone's list: stored with the person and flagged, never refused",
                  detail_of(desc_b)["person"] == "rm1" and "recipient_not_on_list" in detail_of(desc_b)["flags"], str(detail_of(desc_b)))
            cb = car_of(api2, desc=desc_b)
            ib = api1.send("nc.issue", {"nc_id": cb["nc_id"], "recipient_type": "fsa_staff", "recipient": "Regional manager (invented)",
                                        "signature_png": tiny_png(), "car_hash": cb["car_hash"]})
            check("CAR B is issued", ib["outcome"] == "accepted", ib)
            num_b = cb["car_number"]
            note = mgr_act(m, num_b, "review", outcome_label="Closed without the recipient's reply", reason="I close my own (walk 5)")
            check("manager (rm1): closing a CAR directed at himself is refused in plain words", note.startswith("Not done:") and "directed at you" in note, note)
            mgr_sign_out(m)
            mgr_sign_in(m, "imi1")
            note = mgr_act(m, num_b, "review", outcome_label="Closed without the recipient's reply", reason="Rota received by mail (walk 5, invented)")
            check("manager (IMI manager): CAR B closed without reply", note == f"CAR {num_b}: closed no reply.", note)

            check("the SIGNED Morning's fingerprint is unchanged by the CAR work", morning_fingerprint(api2) == fp0)
            mgr_sign_out(m)
            mgr_sign_in(m, "rm1")
            m.locator(f"[data-testid=ledger-{api2.rid}]").wait_for()
            m.click(f"[data-testid=ledger-{api2.rid}]")
            m.wait_for_selector("[data-testid=chain-check]")
            check("manager: every ledger line of the day fits", m.inner_text("[data-testid=chain-check]") == "Chain checked: every line fits.")
            labelled(m, "manager page: the CAR register", root="[data-testid=cars-register]")
            check("no message was refused on the phone", not has(p, "needs"), txt(p, "needs"))
            errs.check("the phone and the manager page")
            b.close()
    finish()


if __name__ == "__main__":
    main()
