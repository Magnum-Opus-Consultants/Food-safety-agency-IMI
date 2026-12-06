"""Fix batch 6, item 1 (Codex round 3, P1-2, 19 Nov 2026), from the inspector's side of the glass: when the phone's OWN store cannot
save (a full or broken browser store: the outbox and the local change are rolled back and enqueue() returns null), a CAR form must
NOT close and must NOT lose what was typed. The old phone closed the form anyway, so the typed reply was gone (it was neither in the
outbox nor in the form when reopened).

The walk makes every write of the phone's store fail (IndexedDB put throws) while a form is saved, then lets the store work again and
saves the SAME form a second time. For each new CAR form (the reply, the check on site, the recipient took note, the due date change
before issue, the issue with its finger signature, and the raise of a non-conformance): the form stays open, every typed field and
choice is kept (the issue's signature too), the red "Do it again" message shows, nothing is waiting in the outbox for that save, the
Save button can be pressed again, and the second save goes through and reaches FSA exactly once.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_fix6_car_save_failed.py"""
import secrets

from car_walk import PHONE, Errors, car_of, card, day, open_cars, phone_join, phone_sign_in, refresh, sign_canvas, tiny_png, wait_car
from harness import Phone, Servers, check, finish, watch_outside
from test_phone_page import has, tap, txt, wait_text

# While window.__failSave is true every write of the phone's store throws, as a full store (quota exhausted) would.
FAIL = """(() => { const real = IDBObjectStore.prototype.put; window.__failSave = false;
  IDBObjectStore.prototype.put = function (value, key) {
    if (window.__failSave && this.transaction.mode === 'readwrite') throw new DOMException('the store is full (test)', 'QuotaExceededError');
    return real.call(this, value, key);
  };
})()"""


def outbox_types(p):
    return p.evaluate("""() => new Promise(r => { const q = indexedDB.open('imi-phone'); q.onsuccess = () => {
        const t = q.result.transaction('kv').objectStore('kv').get('outbox'); t.onsuccess = () => r(((t.result || {}).items || []).map(x => x.type)); }; })""")


def val(p, testid):
    return p.locator(f'[data-testid="{testid}"]').input_value()


def pressed(p, testid):
    return p.locator(f'[data-testid="{testid}"]').get_attribute("aria-pressed") == "true"


def enabled(p, testid):
    return p.locator(f'[data-testid="{testid}"]').count() == 1 and p.locator(f'[data-testid="{testid}"]').is_enabled()


def failed_save(p, button, form, what):
    """Taps `button` while the store fails. Returns True when the form `form` is still on the screen afterwards."""
    before = outbox_types(p)
    p.evaluate("window.__failSave = true")
    tap(p, button)
    p.wait_for_timeout(1500)
    p.evaluate("window.__failSave = false")
    still = has(p, form)
    check(f"{what}: the failed save does NOT close the form", still)
    check(f"{what}: the red 'Do it again' message shows", has(p, "save-error") and "Do it again" in txt(p, "save-error"), txt(p, "status"))
    check(f"{what}: nothing new is waiting in the outbox (the failed save was rolled back)", outbox_types(p) == before, f"{before} -> {outbox_types(p)}")
    check(f"{what}: Save can be pressed again (not left busy)", still and enabled(p, button))
    return still


def main():
    from playwright.sync_api import sync_playwright
    tag = secrets.token_hex(3)
    da, db_, dc = f"Fix6 A issued ({tag}, invented)", f"Fix6 B raised ({tag}, invented)", f"Fix6 C raised on the phone ({tag}, invented)"
    with Servers():
        api = Phone("insp2")
        api.open_and_fill()
        r = api.send("decision.record", {"verdict": "may", "reasons": "", "phone_facts_hash": api.state()["facts_hash"]})
        check("a MAY is on record for the walk's day (API phone)", r["outcome"] == "accepted", r)
        ra = api.send("nc.raise", {"level": "Major", "area": "Chiller", "category": "Temperature", "description": da, "immediate_action": "Product moved (invented)", "due_on": day(5)})
        rb = api.send("nc.raise", {"level": "Minor", "area": "Dispatch", "category": "Records", "description": db_, "due_on": day(6)})
        check("two CARs are raised by the API phone", ra["outcome"] == "accepted" and rb["outcome"] == "accepted", (ra, rb))
        ca = car_of(api, desc=da)
        r = api.send("nc.issue", {"nc_id": ca["nc_id"], "recipient_type": "abattoir", "signature_png": tiny_png(), "car_hash": ca["car_hash"]})
        check("CAR A is issued (API phone)", r["outcome"] == "accepted", r)
        na, nb = ra["car_number"], rb["car_number"]
        errs = Errors()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            p = errs.watch(b.new_context(**PHONE).new_page(), "phone")
            p.set_default_timeout(20000)
            p.add_init_script(FAIL)
            watch_outside(p)
            phone_sign_in(p, "insp1")
            phone_join(p, api.rid)
            open_cars(p)
            check("phone: CAR A shows issued", wait_car(p, f"car-{na}", "issued"))

            def step(what, open_fill, button, form, kept, after):
                open_fill()
                if failed_save(p, button, form, what):
                    kept()
                else:                                       # the old phone closed the form and lost it: type it again so the walk goes on
                    if has(p, "home") and form != "nc":
                        open_cars(p)
                    open_fill()
                tap(p, button)
                p.wait_for_selector(f'[data-testid="{after}"]')
                wait_text(p, "waiting", "Nothing waiting")

            # ---- 1. the reply (Codex's exact scenario)
            def reply():
                tap(p, f"car-reply-{na}")
                p.wait_for_selector('[data-testid="car-reply"]')
                p.fill('[data-testid="car-reply-rc"]', "Drain blocked (invented)")
                p.fill('[data-testid="car-reply-ca"]', "Cleared and disinfected (invented)")
                p.fill('[data-testid="car-reply-on"]', day(0))
                p.fill('[data-testid="car-reply-by"]', "Floor manager (invented)")
                tap(p, "car-reply-signed-yes")
            step("reply", reply, "car-reply-save", "car-reply", lambda: check(
                "reply: every typed field and the 'signed' choice are kept",
                (val(p, "car-reply-rc"), val(p, "car-reply-ca"), val(p, "car-reply-on"), val(p, "car-reply-by"), pressed(p, "car-reply-signed-yes"))
                == ("Drain blocked (invented)", "Cleared and disinfected (invented)", day(0), "Floor manager (invented)", True)), "cars")
            c = car_of(api, na)
            check("reply: the second save reached FSA exactly once, as typed", len(c["replies"]) == 1 and c["replies"][0]["root_cause"] == "Drain blocked (invented)",
                  str(c["replies"]))

            # ---- 2. the recipient took note
            def receipt():
                tap(p, f"car-receipt-{na}")
                p.wait_for_selector('[data-testid="car-receipt"]')
                p.fill('[data-testid="car-receipt-by"]', "Floor manager (invented)")
                p.fill('[data-testid="car-receipt-on"]', day(0))
                tap(p, "car-receipt-no")
            step("the recipient took note", receipt, "car-receipt-save", "car-receipt", lambda: check(
                "receipt: the typed name, date and 'signed' choice are kept",
                (val(p, "car-receipt-by"), val(p, "car-receipt-on"), pressed(p, "car-receipt-no")) == ("Floor manager (invented)", day(0), True)), "cars")
            check("receipt: the second save reached FSA exactly once", len(car_of(api, na).get("receipts", [])) == 1)

            # ---- 3. the check on site (not effective: a new round with a new date)
            check("phone: CAR A awaits the check on site", wait_car(p, f"car-{na}", "awaiting the check on site"))

            def check_site():
                tap(p, f"car-check-{na}")
                p.wait_for_selector('[data-testid="car-check"]')
                tap(p, "car-check-no")
                p.fill('[data-testid="car-check-due"]', day(9))
                p.fill('[data-testid="car-check-note"]', "Drain still slow (invented)")
            step("check on site", check_site, "car-check-save", "car-check", lambda: check(
                "check: 'NOT effective', the new date and the note are kept",
                (pressed(p, "car-check-no"), val(p, "car-check-due"), val(p, "car-check-note")) == (True, day(9), "Drain still slow (invented)")), "cars")
            check("check: the second save reached FSA exactly once", len(car_of(api, na).get("checks", [])) == 1, str(car_of(api, na).get("checks")))

            # ---- 4. the due date change before issue (CAR B: raised, the day is open)
            check("phone: CAR B shows raised", wait_car(p, f"car-{nb}", "raised, not issued"))

            def due_change():
                tap(p, f"car-due-{nb}")
                p.wait_for_selector('[data-testid="car-due"]')
                p.fill('[data-testid="car-due-date"]', day(8))
                p.fill('[data-testid="car-due-reason"]', "Spare part on order (invented)")
            step("due date change", due_change, "car-due-save", "car-due", lambda: check(
                "due date change: the new date and the reason are kept", (val(p, "car-due-date"), val(p, "car-due-reason")) == (day(8), "Spare part on order (invented)")), "cars")
            check("due date change: reached FSA (the CAR's due date is the new one)", wait_car(p, f"car-{nb}", f"Due {day(8)}"), card(p, f"car-{nb}"))

            # ---- 5. the issue, with its finger signature
            blank = p.evaluate("() => { const c = document.createElement('canvas'); c.width = 320; c.height = 140; return c.toDataURL('image/png'); }")

            def issue():
                check("phone: CAR B can be issued", wait_car(p, f"car-{nb}", "raised, not issued"))
                tap(p, f"car-issue-{nb}")
                p.wait_for_selector('[data-testid="car-issue"]')
                p.fill('[data-testid="car-issue-name"]', "Dispatch clerk (invented)")
                p.fill('[data-testid="car-issue-paper"]', "PAPER-F6 (invented)")
                sign_canvas(p, "sig-pad")

            def issue_kept():
                sig = p.evaluate("() => document.querySelector('[data-testid=\"sig-pad\"]').toDataURL('image/png')")
                check("issue: the name, the paper number and the finger signature are kept",
                      (val(p, "car-issue-name"), val(p, "car-issue-paper")) == ("Dispatch clerk (invented)", "PAPER-F6 (invented)") and sig != blank)
            step("issue", issue, "car-issue-go", "car-issue", issue_kept, "cars")
            c = car_of(api, nb)
            check("issue: the second save issued CAR B exactly once, with the typed recipient", c["issue"] is not None and c["issue"]["recipient"] == "Dispatch clerk (invented)",
                  str(c.get("issue")))

            # ---- 6. raise a non-conformance on the phone
            tap(p, "cars-back")
            p.wait_for_selector('[data-testid="home"]')

            def raise_nc():
                if not has(p, "nc"):
                    tap(p, "raise-nc-home")
                p.wait_for_selector('[data-testid="nc"]')
                tap(p, "sev-Major"); tap(p, "area-Chiller"); tap(p, "cat-Hygiene")
                p.fill('[data-testid="nc-desc"]', dc)
                p.fill('[data-testid="nc-imm"]', "Area closed off (invented)")
                p.fill('[data-testid="nc-recipient"]', "Chiller supervisor (invented)")
                p.fill('[data-testid="nc-due"]', day(4))
            step("raise", raise_nc, "nc-save", "nc", lambda: check(
                "raise: the level, description, immediate action, recipient and due date are kept",
                (pressed(p, "sev-Major"), val(p, "nc-desc"), val(p, "nc-imm"), val(p, "nc-recipient"), val(p, "nc-due"))
                == (True, dc, "Area closed off (invented)", "Chiller supervisor (invented)", day(4))), "home")
            refresh(p)
            same = [x for x in api.state()["cars"] if x["description"] == dc]
            check("raise: the second save reached FSA exactly once", len(same) == 1, len(same))
            errs.check("the phone")
            b.close()
    finish()


if __name__ == "__main__":
    main()
