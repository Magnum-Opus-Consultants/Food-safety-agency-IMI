"""Codex round 3 (19 Nov 2026), P1 in the CAR print: a regional manager opens a CAR against FSA staff and, with "Print for outside FSA"
UNticked, clicks "Print CAR"; while that request is still on its way he ticks "Print for outside FSA"; the earlier INSIDE-FSA print then
arrives. Before the fix the page showed it anyway (setPrint without a check), so the staff member's NAME (CA3) stood on a print shown under
the outside-FSA tick, and its Print button printed it.
This walk holds the inside print's answer back (the browser's own request routing), ticks the box, then lets the answer through, at 1280
(the open CAR beside the list) and at 390 (the open CAR full screen; the tick is on the list screen, so: Print, Back, tick, answer, open
the CAR again). The stale print must never be shown; the outside print asked for afterwards hides the name.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_p3_print_audience.py"""
import secrets

from car_walk import DESK, PHONE, Errors, car_of, day, mgr_row, mgr_sign_in, tiny_png
from harness import Phone, Servers, WebSession, check, django, finish, watch_outside
from test_car_follow_up_offline import earlier_day

NAME1 = "Inspector Test 1 (invented)"


def person_id(login):
    r = django("shell", "-c", f"from people.models import Person; print('PID=' + str(Person.objects.get(login_name='{login}').pk))")
    return next(x[4:] for x in r.stdout.split() if x.startswith("PID="))


def open_car(m, num):
    """The CAR's own Print button on screen: the new register (search, open CAR) or the old table (a row with the button)."""
    m.locator("[data-testid=cars-list], [data-testid=cars-table], [data-testid=cars-empty]").first.wait_for()
    if m.locator("[data-testid=cars-search]").count():
        m.fill("[data-testid=cars-search]", num)
        m.click(f'[data-testid="car-row-{num}"]')
    m.locator(f'[data-testid="car-print-{num}"]').wait_for()


class Held:
    """Holds back the answer to the INSIDE-FSA print request (no 'for=external') until release()."""

    def __init__(self, page):
        self.routes = []
        page.route("**/api/v1/records/*/cars/*/print*", self.on)

    def on(self, route):
        if "for=external" in route.request.url:
            route.continue_()
        else:
            self.routes.append(route)

    def release(self):
        for r in self.routes:
            r.continue_()
        n = len(self.routes)
        self.routes = []
        return n


def stale_shown(m):
    pr = m.locator("[data-testid=car-print]")
    return pr.count() > 0 and NAME1 in pr.inner_text()


def main():
    from playwright.sync_api import sync_playwright
    tag = secrets.token_hex(3)
    with Servers():
        api = Phone("insp2")
        api.open_and_fill()
        pid = person_id("insp1")
        r = api.send("nc.raise", {"level": "Minor", "area": "Other", "category": "Records", "description": f"Print audience walk ({tag}, invented)",
                                  "recipient_type": "fsa_staff", "recipient_person_id": pid, "due_on": day(3)})
        check("a CAR against FSA staff (insp1) is raised", r["outcome"] == "accepted", r)
        num = r["car_number"]
        c = car_of(api, num)
        r = api.send("nc.issue", {"nc_id": c["nc_id"], "recipient_type": "fsa_staff", "recipient": "inspector", "recipient_person_id": pid,
                                  "signature_png": tiny_png(), "car_hash": c["car_hash"]})
        check("and issued", r["outcome"] == "accepted", r)
        # third round (Fable re-check P3-1): an OLD (100 days) CAR to FSA staff, closed: only listed with "Show older CARs"
        old = earlier_day(24 * 100)
        r = old.send("nc.raise", {"level": "Minor", "area": "Other", "category": "Records", "description": f"Print audience walk, old ({tag}, invented)",
                                  "recipient_type": "fsa_staff", "recipient_person_id": pid, "due_on": day(-95)}, entered_hours_ago=24 * 100)
        check("an old CAR against FSA staff is raised (100 days ago)", r["outcome"] == "accepted", r)
        onum = r["car_number"]
        oc = car_of(old, onum)
        r = old.send("nc.issue", {"nc_id": oc["nc_id"], "recipient_type": "fsa_staff", "recipient": "inspector", "recipient_person_id": pid,
                                  "signature_png": tiny_png(), "car_hash": oc["car_hash"]})
        r2 = old.send("nc.reply", {"nc_id": oc["nc_id"], "root_cause": "Rota (invented)", "corrective_action": "Rota fixed (invented)",
                                   "corrected_on": day(-94), "corrected_by": "inspector", "signed_on_paper": True})
        code, body = WebSession("rm1").post(f"records/{old.rid}/cars/{oc['nc_id']}/review", {"outcome": "accepted", "text": "", "signature_png": tiny_png()})
        check("and issued, replied and closed by the regional manager", r["outcome"] == "accepted" and r2["outcome"] == "accepted" and code == 200, (r, r2, code, body))
        errs = Errors()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            # ---- at 1280: Print (inside), tick outside, the inside answer arrives late
            m = errs.watch(b.new_context(**DESK).new_page(), "rm1 at 1280")
            m.set_default_timeout(20000)
            watch_outside(m)
            mgr_sign_in(m, "rm1")
            open_car(m, num)
            held = Held(m)
            m.click(f'[data-testid="car-print-{num}"]')
            for _ in range(40):
                if held.routes:
                    break
                m.wait_for_timeout(100)
            check("1280: the inside-FSA print request is on its way (held back by the walk)", len(held.routes) == 1)
            m.locator("[data-testid=cars-external]").check()
            m.locator('[data-testid=cars-list][data-for="external"], [data-testid=cars-table]').first.wait_for()
            check("1280: the late inside-FSA answer is let through", held.release() == 1)
            m.wait_for_timeout(1500)
            check("1280: the late INSIDE print is never shown under the outside-FSA tick (no staff name on screen)", not stale_shown(m),
                  m.inner_text("[data-testid=car-print]")[:200] if m.locator("[data-testid=car-print]").count() else "")
            open_car(m, num)
            m.click(f'[data-testid="car-print-{num}"]')
            m.wait_for_selector("[data-testid=car-print]")
            pr = m.inner_text("[data-testid=car-print]")
            check("1280: the outside print asked for now hides the name", NAME1 not in pr and "FSA staff: FSA staff" in pr, pr[:200])
            # ---- the other way round: Print (outside), untick, the outside answer arrives late: not shown as the inside print either
            m.locator("[data-testid=car-print] >> text=Close").click()
            m.unroute("**/api/v1/records/*/cars/*/print*")
            held_ext = []
            m.route("**/api/v1/records/*/cars/*/print*", lambda rt: held_ext.append(rt) if "for=external" in rt.request.url else rt.continue_())
            m.click(f'[data-testid="car-print-{num}"]')
            for _ in range(40):
                if held_ext:
                    break
                m.wait_for_timeout(100)
            m.locator("[data-testid=cars-external]").uncheck()
            m.locator('[data-testid=cars-list][data-for="inside"], [data-testid=cars-table]').first.wait_for()
            for rt in held_ext:
                rt.continue_()
            m.wait_for_timeout(1500)
            prl = m.locator("[data-testid=car-print]")
            check("1280: a late OUTSIDE print is not shown under the inside register either", prl.count() == 0, prl.inner_text()[:120] if prl.count() else "")
            # ---- third round (Fable re-check P3-1), the 5 steps: Show older on; the old closed staff CAR; its Withdraw form open; Show older
            # off; Print for outside FSA on. The outside list does not hold that CAR: the open CAR box must NOT show the saved inside row.
            m.reload()
            m.wait_for_selector("[data-testid=who]")
            m.locator("[data-testid=cars-older]").check()
            m.locator("[data-testid=cars-window]", has_text="also the older closed").wait_for()
            pane = mgr_row(m, onum)
            check("5 steps, 2: the old closed staff CAR is open, inside FSA, with the name", NAME1 in pane.inner_text())
            m.click(f'[data-testid="car-withdraw-{onum}"]')
            m.wait_for_selector("[data-testid=car-act]")
            m.locator("[data-testid=cars-older]").uncheck()
            m.locator("[data-testid=cars-window]", has_text="last 90 days").wait_for()
            m.locator("[data-testid=cars-external]").check()
            m.locator('[data-testid=cars-list][data-for="external"]').wait_for()
            m.wait_for_timeout(800)
            box = m.locator("[data-testid=car-open]")
            recips = m.locator("[data-testid=cars-register] [data-testid=car-recipient]").all_inner_texts()
            check("5 steps, 5: under 'Print for outside FSA' no recipient in the open CAR box names the staff member, and the old CAR is not shown",
                  not any(NAME1 in t for t in recips) and m.locator(f'[data-testid=car-open][data-car="{onum}"]').count() == 0,
                  (recips, box.inner_text()[:200] if box.count() else "(no open CAR)"))
            check("5 steps, 5: the form opened under the other audience is closed", m.locator("[data-testid=car-act]").count() == 0)
            m.context.close()

            # ---- at 390: the tick is on the list screen, so: open the CAR, Print, Back, tick, the answer arrives, open the CAR again
            ph = errs.watch(b.new_context(**{**PHONE, "viewport": {"width": 390, "height": 844}}).new_page(), "rm1 at 390")
            ph.set_default_timeout(20000)
            watch_outside(ph)
            mgr_sign_in(ph, "rm1")
            open_car(ph, num)
            held = Held(ph)
            ph.click(f'[data-testid="car-print-{num}"]')
            for _ in range(40):
                if held.routes:
                    break
                ph.wait_for_timeout(100)
            check("390: the inside-FSA print request is on its way (held back)", len(held.routes) == 1)
            if ph.locator("[data-testid=car-back]").count():
                ph.click("[data-testid=car-back]")
            ph.locator("[data-testid=cars-external]").check()
            ph.locator('[data-testid=cars-list][data-for="external"], [data-testid=cars-table]').first.wait_for()
            held.release()
            ph.wait_for_timeout(1500)
            open_car(ph, num)
            ph.wait_for_timeout(500)
            check("390: after the tick the late INSIDE print is never shown (no staff name)", not stale_shown(ph),
                  ph.inner_text("[data-testid=car-print]")[:200] if ph.locator("[data-testid=car-print]").count() else "")
            errs.check("every page of the walk")
            b.close()
    finish()


if __name__ == "__main__":
    main()
