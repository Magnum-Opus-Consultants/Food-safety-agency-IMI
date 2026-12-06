"""Form v2 and the vet role base, from both sides of the glass (addendum 08; Louis's answers of 14 Nov 2026).

Phone (360 x 800, touch): v2 is published while a v1 day is still open; the regional manager sets INV-A's sterilizer readings to 3 on
the manager page; the inspector opens a NEW day: it is judged by v2 with the pinned number 3 (facility item, hints above the decision
buttons, the v2 lot fields), records a corrective action on a NOT OK sterilizer, records "may NOT commence", and signs the corrective
action off UNDER the stop with a re-check; raises a suspected disease and records the State vet notified. Then the phone joins the open
v1 day: it is judged by v1 (2 readings, no facility item). Manager page: the Form v2 column (hints; corrective action and State vet
lines gone once done), the readings-per-abattoir section; a vet signs in, sees the day of its own abattoir, has no Ledger button and no
set form. At the end INV-A's number is set back to 5 (a new line: nothing is overwritten).
NOTE: once v2 is published in a development database it stays the current form there (a published version is never unpublished).
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_form_v2_walk.py"""
import copy
import datetime
import re
import secrets
import uuid

from harness import NS, NX, PW, SA, VEC, Phone, Servers, WebSession, call, check, django, finish, use_current_form, watch_outside
from test_fix_p2_labels import UNLABELLED
from test_phone_page import PIN, has, tap, txt, type_in, wait_text

V2 = VEC["v2"]["base_day"]["values"]


def mgr_sign_in(page, login):
    page.goto(f"http://127.0.0.1:{NX}/manager")
    page.wait_for_selector("[data-testid=signin]")
    page.fill("[data-testid=login-name]", login)
    page.fill("[data-testid=login-password]", PW)
    page.click("[data-testid=login-go]")
    page.wait_for_selector("[data-testid=who]")


def main():
    from playwright.sync_api import sync_playwright
    use_current_form()                      # this walk publishes v2 and works on the CURRENT form (the other walks stay pinned to v1)
    with Servers():
        v1 = Phone("insp1")                                      # a day on v1 (still an accepted version), fully answered, still open
        code, f1 = call("forms/RM-MORNING/versions/1", tok=v1.tok)
        v1.fv = f1["form_version_id"]                             # explicitly v1, also when this database already has v2 from a run before
        v1.shift = "V1 " + secrets.token_hex(2)
        v1.rid = str(uuid.uuid5(NS, f"{v1.ab['abattoir_id']}|{v1.date}|{v1.shift}"))
        check("a v1 day is opened", v1.send("day.open", {"abattoir_id": v1.ab["abattoir_id"], "record_date": v1.date, "shift": v1.shift})["outcome"] == "accepted")
        r = django("form_load", "formdefs/data/RM-MORNING-v2.json", "--publish")
        check("form v2 is published (development)", r.returncode == 0 and "version 2" in r.stdout, r.stdout + r.stderr[-300:])
        for k, v in VEC["base_day"]["values"].items():             # answered after v2 is published: still judged by v1
            item, _, slot = k.rpartition("#")
            v1.send("entry.set", {"item_key": item, "slot": int(slot), **v})
        st1 = v1.state()
        check("the day opened before v2 stays on v1 and is complete with 2 sterilizer readings", (st1["form_version_no"], st1["complete"]) == (1, True),
              f"{st1['form_version_no']} {st1['missing'][:2]}")
        api = Phone("insp1")                                     # after v2: the current form is v2
        shift = "W2 " + datetime.datetime.now(SA).strftime("%H%M%S") + secrets.token_hex(2)
        rid = str(uuid.uuid5(NS, f"{api.ab['abattoir_id']}|{api.date}|{shift}"))
        api.shift, api.rid = shift, rid
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            # ---- the regional manager sets INV-A's sterilizer readings to 3 on the manager page ----
            mctx = b.new_context(viewport={"width": 1280, "height": 800})
            m = mctx.new_page()
            watch_outside(m)
            merrs = []
            m.on("pageerror", lambda e: merrs.append(str(e)))
            mgr_sign_in(m, "rm1")
            m.wait_for_selector("[data-testid=ss-INV-A]")
            m.fill("[data-testid='ss-n-INV-A-pre.ster']", "3")
            m.fill("[data-testid='ss-r-INV-A-pre.ster']", "Walk: only 3 sterilizers (browser test, invented)")
            m.click("[data-testid='ss-go-INV-A-pre.ster']")         # Louis, 14 Nov 2026: without the facility's own document: refused
            m.locator("[data-testid=note]", has_text="Not recorded").wait_for()
            check("a number without the facility's document reference is refused", "facility's own document" in m.inner_text("[data-testid=note]"),
                  m.inner_text("[data-testid=note]"))
            m.fill("[data-testid='ss-s-INV-A-pre.ster']", "QMS SOP-HYG-007 version 3 (browser test, invented)")
            m.click("[data-testid='ss-go-INV-A-pre.ster']")
            m.locator("[data-testid=note]", has_text=re.compile(r"^Recorded:")).wait_for()     # not the "Not recorded" note before it
            check("the regional manager sets INV-A's sterilizer readings to 3", m.inner_text("[data-testid='ss-INV-A-pre.ster']") == "3")
            m.locator("[data-testid='ss-src-INV-A-pre.ster']", has_text="SOP-HYG-007").wait_for()
            check("the manager page shows the number's source, the facility's own document",
                  "source: QMS SOP-HYG-007 version 3" in m.inner_text("[data-testid='ss-src-INV-A-pre.ster']")
                  and "source: QMS SOP-HYG-007 version 3" in m.inner_text("[data-testid=ss-hist-INV-A]"))
            # ---- the inspector's phone ----
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            watch_outside(p)
            errs = []
            p.on("pageerror", lambda e: errs.append(str(e)))
            p.goto(f"http://127.0.0.1:{NX}/phone")
            p.wait_for_selector('[data-testid="phone-signin"]')
            type_in(p, "ph-login", "insp1")
            type_in(p, "ph-password", PW)
            tap(p, "ph-login-go")
            p.wait_for_selector('[data-testid="pin-set"]')
            type_in(p, "pin1", PIN)
            type_in(p, "pin2", PIN)
            tap(p, "pin-go")
            p.wait_for_selector('[data-testid="open-day"]')
            tap(p, "ab-INV-A")
            type_in(p, "shift", shift)
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            st = api.state()
            check("the new day opened on v2 with the pinned number 3", (st["form_version_no"], st["settings_snapshot"]) == (2, {"pre.ster": 3, "pre.hw": 5}),
                  f"{st['form_version_no']} {st['settings_snapshot']}")
            vals = copy.deepcopy(V2)
            for i in (4, 5):
                vals.pop(f"pre.ster#{i}")
            vals["pre.ster#2"] = {"number": "2", "value": "80"}       # NOT OK
            vals["pre.facility#1"] = {"answer": "no"}
            for k, v in vals.items():                                  # the rest of the Morning comes from a second phone (API)
                item, _, slot = k.rpartition("#")
                assert api.send("entry.set", {"item_key": item, "slot": int(slot), **v})["outcome"] == "accepted"
            p.evaluate("window.dispatchEvent(new Event('online'))")       # the phone asks the server again and shows the other phone's answers
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(1000)
            tap(p, "part-morning")
            p.locator('[data-testid="need-pre.ster"]').wait_for()
            check("the phone asks for at least 3 sterilizer readings (the day's pinned number)", txt(p, "need-pre.ster") == "3")
            check("the facility item is on the phone", has(p, "yn-pre.facility"))
            p.locator('[data-testid="ca-pre.ster#2"]').wait_for()
            check("a corrective action box is under the NOT OK sterilizer only", has(p, "ca-pre.ster#2") and not has(p, "ca-pre.ster#1"))
            # integration (14 Nov 2026): fix-p2's two phone rules reach the boxes form v2 added (QA defects 6 and 7)
            bad = p.evaluate(UNLABELLED)
            check("v2 pre-operational with a corrective action box: every box has a visible label joined to it", bad == [], str(bad[:6]))
            p.fill('[data-testid="ca-person-pre.ster#2"]', "P" * 130)
            check("the person responsible box takes no more than the server's 120 characters and says so",
                  len(p.input_value('[data-testid="ca-person-pre.ster#2"]')) == 120 and "at most 120" in txt(p, "ca-person-pre.ster#2-cut"))
            p.fill('[data-testid="ca-action-pre.ster#2"]', "Element replaced (browser test)")
            p.fill('[data-testid="ca-person-pre.ster#2"]', "Maintenance (invented)")
            tap(p, "ca-record-pre.ster#2")
            wait_text(p, "waiting", "Nothing waiting")
            p.locator('[data-testid="ca-line-pre.ster#2"]').wait_for()
            check("the corrective action is recorded and shown", "Element replaced" in txt(p, "ca-line-pre.ster#2"))
            tap(p, "msec-am")
            check("the v2 lot fields are on the phone (species, permits, procedures, last kill)",
                  all(has(p, t) for t in ("lot-species-1", "lot-permits-1", "lot-procedures-1", "lot-lk-1")))
            bad = p.evaluate(UNLABELLED)
            check("v2 ante-mortem: every box has a visible label joined to it", bad == [], str(bad[:6]))
            p.fill('[data-testid="lot-defects-1"]', "D" * 1005)
            check("the description of defects takes no more than the server's 1000 characters and says so",
                  len(p.input_value('[data-testid="lot-defects-1"]')) == 1000 and "at most 1000" in txt(p, "lot-defects-1-cut"))
            p.fill('[data-testid="lot-defects-1"]', "")                     # left as it was (nothing saved: the box is cleared before leaving it)
            tap(p, "msec-result")
            p.locator('[data-testid="commence-hints"]').wait_for()
            check("McAuley's hint is shown above the decision buttons", "Food-contact equipment or facility not cleaned" in txt(p, "commence-hints")
                  and "The decision is yours" in txt(p, "commence-hints"))
            check("both decision buttons stay available with the hint", p.locator('[data-testid="dec-may"]').is_enabled() and p.locator('[data-testid="dec-not"]').is_enabled())
            check("no deviation note: 3 complete sterilizer readings of the day's 3 (a NOT OK reading is a complete reading)", not has(p, "deviation-note"))
            tap(p, "dec-not")
            p.fill('[data-testid="dec-text"]', "Facility not clean (browser test, invented)")
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            check("the stop is recorded", api.state()["instruction_active"] is True)
            tap(p, "msec-preop")
            p.fill('[data-testid="ca-recheck-pre.ster#2"]', "84")
            tap(p, "ca-sign-pre.ster#2")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(500)
            ca = api.state()["corrective_actions"].get("pre.ster#2") or {}
            check("the corrective action is signed off UNDER may NOT commence, with the re-check judged OK",
                  (ca.get("signed") or {}).get("recheck_result") == "ok", str(ca))
            check("the morning reading stays as it was found", api.state()["values"]["pre.ster#2"]["value"] == "80")
            tap(p, "msec-am")
            tap(p, "notif-suspected")
            tap(p, "disease-Brucellosis")
            p.locator('[data-testid="ds-state-vet-pending"]').wait_for()
            bad = p.evaluate(UNLABELLED)
            check("v2 who was told and the case numbers: every box has a visible label joined to it", bad == [], str(bad[:6]))
            check("the phone says State vet not yet notified", "State vet not yet notified" in txt(p, "ds-state-vet-pending"))
            type_in(p, "ds-sv-time", datetime.datetime.now(SA).strftime("%H:%M"))
            tap(p, "ds-sv-go")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(500)
            check("the State vet notification reaches the server", api.state()["disease_steps"]["state_vet_pending"] is False)
            # ---- the phone joins the open v1 day: judged by v1 ----
            tap(p, "back-home")
            tap(p, "other-day")
            p.locator(f'[data-testid="join-{v1.rid}"]').wait_for()
            tap(p, f"join-{v1.rid}")
            p.wait_for_selector('[data-testid="home"]')
            p.wait_for_timeout(1500)
            tap(p, "part-morning")
            p.locator('[data-testid="need-pre.ster"]').wait_for()
            check("the v1 day is judged by v1 on the phone: 2 readings, no facility item", txt(p, "need-pre.ster") == "2" and not has(p, "yn-pre.facility"),
                  txt(p, "need-pre.ster"))
            # ---- Louis, 14 Nov 2026: fewer complete readings than the abattoir's own number is a DEVIATION (alert; never a refusal) ----
            tap(p, "back-home")
            tap(p, "other-day")
            dshift = "D2 " + datetime.datetime.now(SA).strftime("%H%M%S") + secrets.token_hex(2)
            p.locator('[data-testid="ab-INV-A"]').wait_for()
            tap(p, "ab-INV-A")
            type_in(p, "shift", dshift)
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            dapi = Phone("insp1")
            dapi.shift, dapi.rid = dshift, str(uuid.uuid5(NS, f"{dapi.ab['abattoir_id']}|{dapi.date}|{dshift}"))
            dvals = copy.deepcopy(V2)
            for i in (3, 4, 5):
                dvals.pop(f"pre.ster#{i}")                                 # 2 complete sterilizer readings; INV-A's number is 3 today
            for k, v in dvals.items():
                item, _, slot = k.rpartition("#")
                assert dapi.send("entry.set", {"item_key": item, "slot": int(slot), **v})["outcome"] == "accepted"
            p.evaluate("window.dispatchEvent(new Event('online'))")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(1000)
            tap(p, "part-morning")
            tap(p, "msec-result")
            p.locator('[data-testid="deviation-note"]').wait_for()
            dn = txt(p, "deviation-note")
            check("the phone shows the DEVIATION: 2 complete sterilizer readings against the abattoir's own 3",
                  "Sterilizer: 2 complete readings, the abattoir's number is 3" in dn and "does not change the inspection frequency" in dn, dn)
            tap(p, "dec-not")
            p.fill('[data-testid="dec-text"]', "Too few sterilizer readings (browser test, invented)")
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            dst = dapi.state()
            check("the stop is recorded and the server holds the deviation",
                  dst["instruction_active"] is True and [d["items"] for d in dst["deviations"]] == [[{"item_key": "pre.ster", "required": 3, "complete": 2}]],
                  str(dst.get("deviations")))
            check("no script errors on the phone page", errs == [], str(errs[:2]))
            # ---- the manager page ----
            m.reload()
            m.wait_for_selector("[data-testid=who]")
            row = m.locator(f"[data-testid=row-{rid}]")
            row.wait_for()
            v2col = row.locator("[data-testid=v2-col]").inner_text()
            check("the manager sees McAuley's hint on the v2 day, as a hint", "McAuley" in v2col and "never a block" in v2col, v2col)
            check("no corrective action open and no State vet line once both are done", "Corrective action open" not in v2col and "State vet" not in v2col, v2col)
            check("the v1 day is marked v1", "v1" in m.locator(f"[data-testid=row-{v1.rid}] [data-testid=v2-col]").inner_text())
            check("no deviation flag on the day with all its readings", "DEVIATION" not in v2col, v2col)
            dcol = m.locator(f"[data-testid=row-{dapi.rid}] [data-testid=v2-col]").inner_text()
            check("the manager list flags the DEVIATION on the short day, and says the system changes nothing",
                  "DEVIATION from the abattoir's own number" in dcol and "Sterilizer: 2 complete readings, the abattoir's number is 3" in dcol
                  and "the system changes nothing" in dcol, dcol)
            check("the regional manager's alert list has the deviation alert",
                  "Deviation: fewer sterilizer or hand-wash readings than the abattoir's own number" in m.inner_text("[data-testid=alerts]"))
            check("no script errors on the manager page", merrs == [], str(merrs[:2]))
            m.click("[data-testid=signout]")
            m.wait_for_selector("[data-testid=signin]")
            mgr_sign_in(m, "vet1")
            check("a vet signs in on the manager page", "Vet Test 1" in m.inner_text("[data-testid=who]"))
            vrow = m.locator(f"[data-testid=row-{rid}]")
            vrow.wait_for()
            check("the vet sees the day of its own abattoir", vrow.count() == 1)
            check("the vet has no Ledger button", m.locator(f"[data-testid=ledger-{rid}]").count() == 0)
            m.wait_for_selector("[data-testid=ss-INV-A]")
            check("the vet sees the readings per abattoir but has no set form", m.locator("[data-testid='ss-go-INV-A-pre.ster']").count() == 0)
            b.close()
        ws = WebSession("rm1")                                    # leave INV-A at the default 5 again (a NEW line; nothing is overwritten)
        st_, body = ws.post("manager/site-settings/set", {"abattoir_id": api.ab["abattoir_id"], "item_key": "pre.ster", "required_readings": 5,
                                                          "reason": "Walk finished: back to the default (browser test, invented)",
                                                          "source_document": "QMS SOP-HYG-007 version 4 (browser test, invented)"})
        check("INV-A is set back to 5 by a new line", st_ == 200, str(body))
    finish()


if __name__ == "__main__":
    main()
