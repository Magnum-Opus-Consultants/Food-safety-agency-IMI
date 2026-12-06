"""Batch A part 2, item A14 (design addendum 11 v2.6, 2.3 step 5; D3, P2-1, N3): the vet's check on site, on the vet's page. Also A3b's
C015 print on the manager page (one look: V-002 and the blank contact lines).

API phone (insp2): a Major CAR raised, issued and replied to. Vet page (vet1, phone 360 x 800): the CAR is on the vet's list; "not
effective" cannot be saved without a new due date (the button stays off and the page says why); with the date the check is saved and a
new round starts (server: round 2, status issued). The inspector's round-2 reply (API); the vet marks round 2 effective: awaiting the
office review. The inspector's own "not effective" of round 2 arrives afterwards: stored, does NOT count (the vet's check of the round
counts). The regional manager accepts it (the database agrees); the CAR leaves the vet's list. A vet of another abattoir (vet4) does not
see it and is refused. Throughout: no script error, every box labelled, no sideways scroll on the vet's phone, the chain fits.
Fable part 2 fixes (18 Nov 2026): P2-1, a Major issued with NO reply shows no "Check on site" button (a plain line instead) and a vet check
sent anyway is stored, flagged and starts no round; P1-1, a Major against FSA staff member vet1 (picked from the list): vet1 checks his
own CAR (does not count), and another vet of the abattoir (vet2) reads "FSA staff" on the line, never vet1's name.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_car_vet_check.py"""
import secrets

from car_walk import DESK, PHONE, Errors, car_of, day, labelled, mgr_sign_in, mgr_sign_out, tiny_png
from harness import Phone, Servers, WebSession, check, finish, watch_outside
from test_phone_page import no_sideways


def note_after(m, before):
    for _ in range(40):
        now = m.inner_text("[data-testid=note]")
        if now and now != before:
            return now
        m.wait_for_timeout(250)
    return m.inner_text("[data-testid=note]")


def main():
    from playwright.sync_api import sync_playwright
    desc = "Vet walk: hooks not sterilised (" + secrets.token_hex(3) + ", invented)"
    with Servers():
        api = Phone("insp2")
        api.open_and_fill()
        r = api.send("decision.record", {"verdict": "may", "reasons": "", "phone_facts_hash": api.state()["facts_hash"]})
        check("a MAY is on record for the walk's day (API phone)", r["outcome"] == "accepted", r)
        r = api.send("nc.raise", {"area": "Slaughter floor", "category": "Hygiene", "level": "Major", "description": desc,
                                  "immediate_action": "Hooks taken out of use (invented)", "due_on": day(5)})
        check("a Major CAR is raised (API phone)", r["outcome"] == "accepted", r)
        c = car_of(api, desc=desc)
        num = c["car_number"]
        r = api.send("nc.issue", {"nc_id": c["nc_id"], "recipient_type": "abattoir", "signature_png": tiny_png(), "car_hash": c["car_hash"]})
        check("the CAR is issued (API phone)", r["outcome"] == "accepted", r)
        reply = {"nc_id": c["nc_id"], "root_cause": "Steriliser off (invented)", "corrective_action": "Steriliser repaired (invented)",
                 "corrected_on": day(0), "corrected_by": "maintenance (invented)", "signed_on_paper": True}
        check("the recipient's reply is entered (API phone)", api.send("nc.reply", {**reply, "round_no": 1})["counts"])
        check("server: awaiting the check on site", car_of(api, num)["status"] == "awaiting_check")

        # Fable part 2 P2-1: a Major issued, no reply
        desc_nr = "Vet walk: no reply yet (" + secrets.token_hex(3) + ", invented)"
        r = api.send("nc.raise", {"area": "Slaughter floor", "category": "Hygiene", "level": "Major", "description": desc_nr,
                                  "immediate_action": "Area closed (invented)", "due_on": day(5)})
        c_nr = car_of(api, desc=desc_nr)
        num_nr = c_nr["car_number"]
        r = api.send("nc.issue", {"nc_id": c_nr["nc_id"], "recipient_type": "abattoir", "signature_png": tiny_png(), "car_hash": c_nr["car_hash"]})
        check("P2-1: a second Major is issued, no reply (API phone)", r["outcome"] == "accepted" and car_of(api, num_nr)["status"] == "issued", r)
        # Fable part 2 P1-1: a Major against FSA staff member vet1, picked from the list, issued and replied
        from harness import call
        _, people = call("phone/fsa-people", tok=api.tok)
        vet1 = next(x for x in people["abattoirs"][api.ab["abattoir_id"]] if x["display_name"] == "Vet Test 1 (invented)")
        desc_st = "Vet walk: against FSA staff (" + secrets.token_hex(3) + ", invented)"
        r = api.send("nc.raise", {"area": "Slaughter floor", "category": "Hygiene", "level": "Major", "description": desc_st,
                                  "immediate_action": "Reported to the regional manager (invented)", "due_on": day(5),
                                  "recipient_type": "fsa_staff", "recipient_person_id": vet1["person_id"]})
        c_st = car_of(api, desc=desc_st)
        num_st = c_st["car_number"]
        r = api.send("nc.issue", {"nc_id": c_st["nc_id"], "recipient_type": "fsa_staff", "recipient": "vet (invented)",
                                  "recipient_person_id": vet1["person_id"], "signature_png": tiny_png(), "car_hash": c_st["car_hash"]})
        check("P1-1: a Major against FSA staff (vet1, picked) is issued (API phone)", r["outcome"] == "accepted", r)
        check("P1-1: its reply is entered by the inspector (API phone)", api.send("nc.reply", {**reply, "nc_id": c_st["nc_id"], "round_no": 1})["counts"])

        errs = Errors()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            v = errs.watch(b.new_context(**PHONE).new_page(), "vet page")
            v.set_default_timeout(20000)
            watch_outside(v)
            mgr_sign_in(v, "vet1")
            v.wait_for_selector("[data-testid=vet-cars]")
            row = v.locator(f'[data-testid="vet-car-{num}"]')
            row.wait_for()
            check("vet page: the CAR is on the vet's list, round 1, with its status", "Round 1" in row.inner_text() and "awaiting the check on site" in row.inner_text(), row.inner_text())
            check("vet page: no manager lists for a vet (no 'Could not load')", v.locator("text=Could not load").count() == 0)
            row_nr = v.locator(f'[data-testid="vet-car-{num_nr}"]')
            check("P2-1 vet page: a CAR with no reply has NO 'Check on site' button", v.locator(f'[data-testid="vet-check-{num_nr}"]').count() == 0)
            check("P2-1 vet page: it says the check comes after the reply", "check on site comes after the reply" in row_nr.inner_text(), row_nr.inner_text())
            code, body = WebSession("vet1").post(f"vet/records/{api.rid}/cars/{c_nr['nc_id']}/check",
                                                 {"effective": False, "new_due_on": day(2), "round_no": 1, "note": "hand-made call (walk)"})
            check("P2-1 server: a vet check sent anyway is stored but does NOT count", code == 200 and body.get("counts") is False
                  and "check_before_reply" in body.get("flags", []), (code, body))
            s = car_of(api, num_nr)
            check("P2-1 server: no new round, the due date unchanged", (s["round_no"], s["round_due_on"], s["status"]) == (1, day(5), "issued"),
                  str((s["round_no"], s["round_due_on"], s["status"])))
            v.click(f'[data-testid="vet-check-{num_st}"]')
            v.wait_for_selector("[data-testid=vet-check-form]")
            v.locator("[data-testid=vet-check-form] label", has_text="Effective").first.click()
            before = v.inner_text("[data-testid=note]")
            v.click("[data-testid=vet-check-save]")
            n0 = note_after(v, before)
            check("P1-1 vet page: vet1's check of his own CAR is recorded but does NOT count", "does NOT count" in n0 and "typed by the recipient" in n0, n0)
            v.reload()
            row.wait_for()
            v.click(f'[data-testid="vet-check-{num}"]')
            v.wait_for_selector("[data-testid=vet-check-form]")
            check("vet page: Save stays off until effective / not effective is chosen", v.locator("[data-testid=vet-check-save]").is_disabled())
            v.locator("[data-testid=vet-check-form] label", has_text="Not effective").click()
            check("vet page: 'not effective' cannot be saved without a new due date (button off)", v.locator("[data-testid=vet-check-save]").is_disabled())
            check("vet page: the page says why", v.locator("[data-testid=vet-check-need-due]").count() == 1)
            v.fill("[data-testid=vet-check-due]", day(4))
            v.fill("[data-testid=vet-check-note]", "Hooks still dirty at 10:00 (invented)")
            labelled(v, "vet page: the check form", root="[data-testid=vet-cars]")
            check("vet page (360 wide): no sideways scroll", no_sideways(v))
            before = v.inner_text("[data-testid=note]")
            v.click("[data-testid=vet-check-save]")
            n1 = note_after(v, before)
            check("vet page: 'not effective' recorded, a new round starts", n1 == f"CAR {num}: your check on site is recorded (not effective: a new round starts).", n1)
            s = car_of(api, num)
            check("server: round 2 with the vet's due date, status issued", (s["round_no"], s["round_due_on"], s["status"]) == (2, day(4), "issued"), str((s["round_no"], s["round_due_on"], s["status"])))
            check("server: the vet's line carries the mark", [x["mark"] for x in s["vet_checks"]] == ["the vet's own check"], str(s["vet_checks"]))

            check("round-2 reply (API phone) counts", api.send("nc.reply", {**reply, "round_no": 2})["counts"])
            v.reload()
            v.locator(f'[data-testid="vet-car-{num}"]', has_text="Round 2").wait_for()
            v.click(f'[data-testid="vet-check-{num}"]')
            v.locator("[data-testid=vet-check-form] label", has_text="Effective").first.click()
            before = v.inner_text("[data-testid=note]")
            v.click("[data-testid=vet-check-save]")
            n2 = note_after(v, before)
            check("vet page: round 2 marked effective", n2 == f"CAR {num}: your check on site is recorded (effective).", n2)
            check("server: awaiting the office review", car_of(api, num)["status"] == "awaiting_review")

            r = api.send("nc.check", {"nc_id": c["nc_id"], "effective": False, "new_due_on": day(9), "round_no": 2})
            check("the inspector's later 'not effective' of round 2 is stored but does NOT count (the vet's check counts)",
                  r["outcome"] == "accepted" and r["counts"] is False and "vet_check_counts" in r["flags"], r)
            s = car_of(api, num)
            check("server: still round 2, awaiting the office review", (s["round_no"], s["status"]) == (2, "awaiting_review"))

            rm = WebSession("rm1")
            code, body = rm.post(f"records/{api.rid}/cars/{c['nc_id']}/review", {"outcome": "accepted", "text": "Vet's check seen (walk)", "signature_png": tiny_png()})
            check("the regional manager accepts it (program and database agree)", code == 200 and body.get("status") == "closed", (code, body))
            v.reload()
            v.wait_for_selector("[data-testid=vet-cars]")
            v.wait_for_timeout(800)
            check("vet page: the closed CAR has left the vet's list", v.locator(f'[data-testid="vet-car-{num}"]').count() == 0)
            mgr_sign_out(v)

            mgr_sign_in(v, "vet2")                         # another vet of the same abattoir
            v.wait_for_selector("[data-testid=vet-cars]")
            row_st = v.locator(f'[data-testid="vet-car-{num_st}"]')
            row_st.wait_for()
            line = row_st.locator("[data-testid=vet-car-line]").first.inner_text()
            check("P1-1 vet2's page: the recipient's own line says 'FSA staff'", "(FSA staff," in line and "typed by the recipient" in line, line)
            check("P1-1 vet2's page: vet1's name is nowhere on that CAR", "Vet Test 1" not in row_st.inner_text(), row_st.inner_text())
            check("P1-1 server: the record state carries no name beside the flag", "Vet Test 1" not in str(car_of(api, num_st)))
            mgr_sign_out(v)

            mgr_sign_in(v, "vet4")
            v.wait_for_selector("[data-testid=vet-cars]")
            v.wait_for_timeout(800)
            check("vet of another abattoir: the CAR is not on the list", v.locator(f'[data-testid="vet-car-{num}"]').count() == 0)
            code, _ = WebSession("vet4").post(f"vet/records/{api.rid}/cars/{c['nc_id']}/check", {"effective": True, "round_no": 2})
            check("vet of another abattoir: refused by the server", code == 403, code)
            mgr_sign_out(v)

            # ---- A3b: the C015 print on the manager page (a second invented day with a suspected notifiable disease)
            d2 = Phone("insp2")
            d2.open_and_fill({"am.notifiable#1": {"status": "suspected", "disease": "Lumpy Skin Disease"}})
            m = errs.watch(b.new_context(**DESK).new_page(), "manager")
            m.set_default_timeout(20000)
            watch_outside(m)
            mgr_sign_in(m, "rm1")
            # the shared development database holds every walk's days of today: the manager's day list can take more than 20 s (see the A14 report)
            m.locator(f"[data-testid=c015-open-{d2.rid}]").wait_for(timeout=180000)
            m.click(f"[data-testid=c015-open-{d2.rid}]")
            m.wait_for_selector("[data-testid=c015]")
            check("C015 print: revision V-002", m.inner_text("[data-testid=c015-rev]") == "V-002", m.inner_text("[data-testid=c015-rev]"))
            blanks = [m.inner_text(f"[data-testid=c015-reporter-{i}-value]").strip() for i in range(4)] + \
                     [m.inner_text(f"[data-testid=c015-owner-{i}-value]").strip() for i in range(8)]
            check("C015 print: the 12 contact lines are blank", blanks == [""] * 12, str(blanks))
            check("C015 print: the disease is filled in", "Lumpy Skin Disease (suspected)" in m.inner_text("[data-testid=c015]"))
            m.locator(f"[data-testid=ledger-{api.rid}]").wait_for(timeout=180000)
            m.click(f"[data-testid=ledger-{api.rid}]")
            m.wait_for_selector("[data-testid=chain-check]")
            check("manager: every ledger line of the vet walk's day fits", m.inner_text("[data-testid=chain-check]") == "Chain checked: every line fits.")
            check("manager ledger: the vet's check is a line of its own", m.locator("[data-testid=ledger-line]", has_text="check on site by the vet").count() == 4)
            st_line = m.locator("[data-testid=ledger-line]", has_text=f"CAR {num_st}: check on site by the vet").inner_text()
            check("P1-1 manager ledger: the regional manager in scope still sees who typed it", "Vet Test 1 (invented)" in st_line, st_line)
            errs.check("the vet page and the manager page")
            b.close()
    finish()


if __name__ == "__main__":
    main()
