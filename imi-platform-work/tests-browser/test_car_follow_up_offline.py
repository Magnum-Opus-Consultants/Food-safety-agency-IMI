"""Batch A part 1, item A15, walk 6: the Follow-up box on the phone, the "not issued" reminder, overdue by the South African date, a
refused CAR step in plain words, and a CAR raised with NO signal that reaches FSA once.

An EARLIER day of the same abattoir (opened and raised two days ago by an API phone, as a phone that was offline would send it): CAR X
raised and never issued; CAR Y issued with a due date of yesterday. Today (insp1's phone): the home screen reminds "Issue ... CAR(s)
raised on an earlier day" and "... overdue"; the CARs list shows both under "Follow up: CARs of earlier days (not part of the signed
Morning)", X red "raised, not issued, 2 day(s)", Y "OVERDUE 1 day(s)"; the manager page shows both in red. Point 8: while the phone
shows X's issue screen another phone issues X: the phone's issue is refused and says so in plain words (never a code, never "sent").
Point 9: with no signal the issue screen says "Issue when connected" and offers no signature; a Minor raised offline waits on the
phone, then reaches FSA ONCE when the signal is back (asked again twice: still one). Throughout: no script error, every box
labelled, today's Morning's fingerprint unchanged by the follow-up work. Then the day is signed and closed in End of day (29 Nov 2026:
the day closes at End of day, and a submitted day takes no new non-conformance on the phone, as the app; so the close is the walk's last
step, after the raise with no signal).
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_car_follow_up_offline.py"""
import datetime
import secrets
import uuid

from car_walk import (DESK, PHONE, Errors, car_of, card, close_morning_on_phone, day, labelled, mgr_row, mgr_sign_in, morning_fingerprint,
                      open_cars, phone_join, phone_sign_in, raise_on_phone, refresh, sign_canvas, tiny_png, wait_car)
from harness import NS, SA, Phone, Servers, call, check, django, finish, watch_outside
from test_phone_page import has, tap, txt, wait_text


def earlier_day(hours=48):
    """An API phone's day opened `hours` ago (its own clock), as a phone without signal would deliver it now."""
    ph = Phone("insp2")
    when = datetime.datetime.now(SA) - datetime.timedelta(hours=hours)
    ph.date = when.date().isoformat()
    ph.shift = "FU " + secrets.token_hex(3)
    ph.rid = str(uuid.uuid5(NS, f"{ph.ab['abattoir_id']}|{ph.date}|{ph.shift}"))
    r = ph.send("day.open", {"abattoir_id": ph.ab["abattoir_id"], "record_date": ph.date, "shift": ph.shift}, entered_hours_ago=hours)
    check(f"an earlier day ({ph.date}) is opened by a late-arriving phone", r["outcome"] == "accepted", r)
    return ph


def main():
    from playwright.sync_api import sync_playwright
    tag = secrets.token_hex(3)
    dx, dy = f"Walk 6: X never issued ({tag}, invented)", f"Walk 6: Y overdue ({tag}, invented)"
    dz, doff = f"Walk 6: Z raised today ({tag}, invented)", f"Walk 6: raised with no signal ({tag}, invented)"
    with Servers():
        old = earlier_day(48)
        two_days_ago = old.date
        rx = old.send("nc.raise", {"level": "Major", "area": "Chiller", "category": "Temperature", "description": dx, "immediate_action": "Product moved (invented)",
                                   "observed_on": two_days_ago, "due_on": day(3)}, entered_hours_ago=48)
        ry = old.send("nc.raise", {"level": "Minor", "area": "Dispatch", "category": "Records", "description": dy, "observed_on": two_days_ago,
                                   "due_on": day(-1)}, entered_hours_ago=48)
        check("X and Y are raised on the earlier day", rx["outcome"] == "accepted" and ry["outcome"] == "accepted", (rx, ry))
        cy = car_of(old, desc=dy)
        r = old.send("nc.issue", {"nc_id": cy["nc_id"], "recipient_type": "abattoir", "signature_png": tiny_png(), "car_hash": cy["car_hash"]})
        check("Y is issued (due yesterday)", r["outcome"] == "accepted", r)
        nx, ny = rx["car_number"], cy["car_number"]

        api = Phone("insp2")
        api.open_and_fill()
        r = api.send("decision.record", {"verdict": "may", "reasons": "", "phone_facts_hash": api.state()["facts_hash"]})
        check("today's Morning has a MAY (API phone)", r["outcome"] == "accepted", r)
        errs = Errors()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(**PHONE)
            p = errs.watch(ctx.new_page(), "phone")
            p.set_default_timeout(20000)
            watch_outside(p)
            phone_sign_in(p, "insp1")
            phone_join(p, api.rid)
            fp0 = morning_fingerprint(api)

            # ---- point 7: the Follow-up box on the phone
            refresh(p)
            check("phone home: the reminder names CARs to issue and CARs overdue", has(p, "car-reminder") and "raised on an earlier day" in txt(p, "car-reminder")
                  and "overdue" in txt(p, "car-reminder"), txt(p, "car-reminder"))
            open_cars(p)
            check("phone: the earlier days' CARs are under 'Follow up ... (not part of the signed Morning)'",
                  "not part of the signed Morning" in txt(p, "cars-earlier-title"), txt(p, "cars-earlier-title"))
            check("phone: X is red 'raised, not issued, 2 day(s)' with 'issue this CAR'", "raised, not issued, 2 day(s)" in card(p, f"car-earlier-{nx}")
                  and "issue this CAR" in card(p, f"car-earlier-{nx}"), card(p, f"car-earlier-{nx}"))
            check("phone: Y is 'OVERDUE 1 day(s)' by the South African date", "OVERDUE 1 day(s)" in card(p, f"car-earlier-{ny}"), card(p, f"car-earlier-{ny}"))
            cx = car_of(old, nx)
            check("server: X not issued for 2 days, Y overdue 1 day", (cx["not_issued_days"], car_of(old, ny)["days_overdue"]) == (2, 1),
                  str((cx["not_issued_days"], car_of(old, ny)["days_overdue"])))
            code, rep = call(f"records/{api.rid}/morning-report", tok=api.tok)
            box = rep.get("follow_up_box") or {}
            check("Morning report: X and Y are in the Follow-up box, marked not part of the signed Morning, type only",
                  code == 200 and box.get("not_part_of_signed_morning") is True and {nx, ny} <= {c["car_number"] for c in box.get("cars", [])}
                  and all("recipient" not in c for c in box.get("cars", [])), str(code))
            labelled(p, "phone CARs list with the Follow-up box")

            m = errs.watch(b.new_context(**DESK).new_page(), "manager")
            m.set_default_timeout(20000)
            watch_outside(m)
            mgr_sign_in(m, "rm1")
            # P3 register C (CHANGED ON PURPOSE): ONE CAR is open at a time, so X is read before Y is opened
            red = "rgb(176, 0, 32)"
            sx = mgr_row(m, nx).locator("[data-testid=car-status]")
            check("manager: X red 'issue this CAR'", "issue this CAR" in sx.inner_text() and sx.evaluate("e => getComputedStyle(e).color") == red, sx.inner_text())
            sy = mgr_row(m, ny).locator("[data-testid=car-status]")
            check("manager: Y red 'OVERDUE 1 day(s)'", "OVERDUE 1 day(s)" in sy.inner_text() and sy.evaluate("e => getComputedStyle(e).color") == red, sy.inner_text())

            # ---- point 8: X is issued by another phone while this phone shows its issue screen: refused, in plain words
            tap(p, f"car-issue-{nx}")
            p.wait_for_selector('[data-testid="car-issue"]')
            r = old.send("nc.issue", {"nc_id": cx["nc_id"], "recipient_type": "abattoir", "signature_png": tiny_png(), "car_hash": cx["car_hash"]})
            check("another phone issues X first", r["outcome"] == "accepted", r)
            sign_canvas(p, "sig-pad")
            tap(p, "car-issue-go")
            p.wait_for_selector('[data-testid="needs"]')
            needs = txt(p, "needs")
            check("phone: the refused issue is shown in plain words ('already issued'), no code, not as sent",
                  "Issuing the CAR" in needs and "already issued" in needs and "already_issued" not in needs and "sent" not in needs.lower().replace("not sent", ""), needs)
            iss = django("shell", "-c", f"from ledger.models import NcIssue; print('N=' + str(NcIssue.objects.filter(nc__car_number='{nx}').count()))").stdout
            check("server: X has exactly ONE issue (the other phone's)", "N=1" in iss, iss)
            tap(p, "needs-clear") if has(p, "needs-clear") else None

            # ---- point 9: no signal
            tap(p, "back-home") if has(p, "back-home") else None
            if has(p, "cars"):
                tap(p, "cars-back")
            raise_on_phone(p, "Minor", dz, rtype="supplier", recipient="Invented Packaging CC (invented)", due=day(5), area="Dispatch", cat="Records")
            nz = car_of(api, desc=dz)["car_number"]
            open_cars(p)
            wait_car(p, f"car-{nz}", "raised, not issued")
            p.evaluate("navigator.serviceWorker.ready.then(() => true)")
            ctx.set_offline(True)
            p.evaluate("window.dispatchEvent(new Event('offline'))")
            tap(p, f"car-issue-{nz}")
            p.wait_for_selector('[data-testid="car-issue"]')
            check("offline: the issue screen says 'Issue when connected' and offers no signature", "Issue when connected" in txt(p, "car-issue-offline")
                  and not has(p, "car-issue-go") and not has(p, "sig-pad"), txt(p, "car-issue"))
            tap(p, "car-issue-back")
            p.wait_for_selector('[data-testid="cars"]')
            tap(p, "cars-back")
            p.wait_for_selector('[data-testid="home"]')
            tap(p, "raise-nc-home")
            p.wait_for_selector('[data-testid="nc"]')
            tap(p, "sev-Minor"); tap(p, "area-Chiller"); tap(p, "cat-Hygiene")
            p.fill('[data-testid="nc-desc"]', doff)
            p.fill('[data-testid="nc-due"]', day(6))
            tap(p, "nc-save")
            p.wait_for_selector('[data-testid="home"]')
            p.wait_for_timeout(800)
            check("offline: the raise waits on the phone (not received by FSA)", "Nothing waiting" not in txt(p, "waiting"), txt(p, "waiting"))
            n0 = sum(1 for c in api.state()["cars"] if c["description"] == doff)
            check("server: nothing arrived while offline", n0 == 0, n0)
            ctx.set_offline(False)
            p.evaluate("window.dispatchEvent(new Event('online'))")
            wait_text(p, "waiting", "Nothing waiting")
            refresh(p)
            refresh(p)
            same = [c for c in api.state()["cars"] if c["description"] == doff]
            check("back online: the CAR raised offline reached FSA exactly ONCE (asked again twice)", len(same) == 1, len(same))
            open_cars(p)
            check("phone: the CAR raised offline is listed with its server number", len(same) == 1 and wait_car(p, f"car-{same[0]['car_number']}", "raised, not issued"))

            check("today's Morning's fingerprint is unchanged by the follow-up work", morning_fingerprint(api) == fp0)
            tap(p, "cars-back")
            p.wait_for_selector('[data-testid="home"]')
            close_morning_on_phone(p)          # End of day: the same signed morning.close
            check("the day is signed and closed after the follow-up work", api.state()["closed"] is True)
            code, _ = call(f"records/{api.rid}/morning-report", tok=api.tok)
            check("today's Morning report is still current", code == 200, code)
            errs.check("the phone and the manager page")
            b.close()
    finish()


if __name__ == "__main__":
    main()
