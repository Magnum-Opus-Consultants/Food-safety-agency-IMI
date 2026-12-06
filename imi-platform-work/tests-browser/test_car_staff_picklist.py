"""Batch A part 2, PICKLIST (Louis, 17 Nov 2026: "yes"): the pick list of the abattoir's FSA people on the phone's Raise screen (360 x 800).

1. After sign-in the list is on the phone: inspector 2 and the vets of abattoir A (vet1, vet2), with their role; NOT the raiser himself, NOT
   the people of abattoir C, NOT a manager. Every box labelled, touch size at least 44 px, no sideways scroll.
2. No signal: a CAR is raised against a person picked from the list kept on the phone. While it waits, that person's assignment ends.
   When the signal comes back the raise reaches FSA ONCE, linked to the person, and flagged "not on the list": stored, never refused.
3. A list older than 7 days (the server cannot be reached for a new one): not offered; the screen says so; the typed name is used and the
   CAR is not linked to a person.
4. No list on the phone at all: the screen says so; the typed name is used.
5. With signal again, the list is fetched again, and the person whose assignment ended is no longer offered.
Throughout: no script error. Invented data only (one invented inspector is added for the walk; its assignment is ended, nothing deleted).
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_car_staff_picklist.py"""
import secrets

from car_walk import PHONE, Errors, day, phone_join, phone_sign_in
from harness import Phone, Servers, check, django, finish, watch_outside
from staff_pick import detail_of, idb_staff, open_staff_raise, pick_options, save_raise, size_checks
from test_phone_page import PIN, has, tap, txt, type_in, wait_text

NAME1 = "Inspector Test 1 (invented)"
NAME2 = "Inspector Test 2 (invented)"
ROUTE = "**/api/v1/phone/fsa-people"


def unlock_after_reload(p):
    p.reload()
    p.wait_for_selector('[data-testid="pin-check"]')
    type_in(p, "pin1", PIN)
    tap(p, "pin-go")
    p.wait_for_selector('[data-testid="home"]')
    p.wait_for_timeout(800)


def main():
    from playwright.sync_api import sync_playwright
    tag = secrets.token_hex(3)
    login_t = f"pick-{tag}"
    name_t = f"Inspector Pick {tag} (invented)"
    with Servers():
        r = django("shell", "-c", "from people.models import Person, Assignment; "
                   f"p = Person.create_with_user('{login_t}', '{name_t}', password=None); "
                   "Assignment.objects.create(person=p, role_id='inspector', scope_type='abattoir', scope_value='INV-A'); print('MADE')")
        check("an invented inspector for the walk is added to abattoir A", "MADE" in r.stdout, r.stderr[-300:])
        api2 = Phone("insp2")
        api2.open_and_fill()
        errs = Errors()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(**PHONE)
            p = errs.watch(ctx.new_page(), "phone")
            p.set_default_timeout(20000)
            watch_outside(p)
            phone_sign_in(p, "insp1")
            phone_join(p, api2.rid)

            # ---- 1. the list after sign-in
            open_staff_raise(p, "Minor", f"Pick walk: list check ({tag}, invented)")
            names = pick_options(p)
            for want in (f"{NAME2} (inspector)", "Vet Test 1 (invented) (vet)", "Vet Test 2 (invented) (vet)", f"{name_t} (inspector)"):
                check(f"the list offers {want}", want in names, str(names))
            for never in (NAME1, "Inspector Test 3", "Vet Test 3", "Vet Test 4", "Vet Test 5", "Regional Manager", "IMI Manager", "Head Office"):
                check(f"the list never offers {never}", not any(never in x for x in names), str(names))
            size_checks(p, "Raise screen, FSA staff, nobody picked yet (360 x 800)")
            tap(p, "nc-back")
            p.wait_for_selector('[data-testid="home"]')

            # ---- 2. no signal: picked from the list kept on the phone; the person leaves the list before the raise arrives
            desc2 = f"Pick walk: raised offline ({tag}, invented)"
            p.evaluate("navigator.serviceWorker.ready.then(() => true)")
            ctx.set_offline(True)
            p.evaluate("window.dispatchEvent(new Event('offline'))")
            open_staff_raise(p, "Minor", desc2)
            p.select_option('[data-testid="nc-staff-pick"]', label=f"{name_t} (inspector)")
            check("offline: the person is picked from the list kept on the phone", name_t in txt(p, "nc-staff-linked"), txt(p, "nc-staff"))
            size_checks(p, "Raise screen offline, person picked")
            save_raise(p, due=day(5), wait_sent=False)
            check("offline: the raise waits on the phone", "Nothing waiting" not in txt(p, "waiting"), txt(p, "waiting"))
            r = django("shell", "-c", "import datetime; from django.utils import timezone; from people.models import Assignment; "
                       f"n = Assignment.objects.filter(person__login_name='{login_t}').update(valid_from=timezone.localdate() - datetime.timedelta(days=30), "
                       "valid_to=timezone.localdate() - datetime.timedelta(days=1)); print('ENDED=' + str(n))")
            check("while the raise waits, the person's assignment to abattoir A ends", "ENDED=1" in r.stdout, r.stdout + r.stderr[-200:])
            ctx.set_offline(False)
            p.evaluate("window.dispatchEvent(new Event('online'))")
            wait_text(p, "waiting", "Nothing waiting")
            n = django("shell", "-c", f"from ledger.models import NonConformance; print('N=' + str(NonConformance.objects.filter(description='{desc2}').count()))").stdout
            check("back online: the raise reached FSA exactly once", "N=1" in n, n)
            det = detail_of(desc2)
            check("the raise is linked to the person and flagged 'not on the list' (stored, never refused)",
                  det["person"] == login_t and "recipient_not_on_list" in det["flags"], str(det))
            check("no message was refused on the phone", not has(p, "needs"), txt(p, "needs"))

            # ---- 3. a list older than 7 days, and the server cannot be reached for a new one
            p.route(ROUTE, lambda route: route.abort())
            idb_staff(p, age_days=8)
            unlock_after_reload(p)
            desc3 = f"Pick walk: stale list ({tag}, invented)"
            open_staff_raise(p, "Minor", desc3)
            check("stale list: not offered, and the screen says so", has(p, "nc-staff-stale") and not has(p, "nc-staff-pick")
                  and "older than 7 days" in txt(p, "nc-staff-stale") and "NOT be linked" in txt(p, "nc-staff-stale"), txt(p, "nc-staff"))
            p.fill('[data-testid="nc-recipient"]', "Line inspector (invented)")
            size_checks(p, "Raise screen, stale list, typed name")
            save_raise(p, due=day(5))
            det = detail_of(desc3)
            check("stale list: the typed name is stored, not linked to a person", det["person"] == "-" and det["recipient"] == "Line inspector (invented)", str(det))

            # ---- 4. no list on the phone
            idb_staff(p, delete=True)
            unlock_after_reload(p)
            open_staff_raise(p, "Minor", f"Pick walk: no list ({tag}, invented)")
            check("no list: the screen says so and offers the typed name", has(p, "nc-staff-missing") and has(p, "nc-recipient")
                  and not has(p, "nc-staff-pick") and "not on this phone" in txt(p, "nc-staff-missing"), txt(p, "nc-staff"))
            size_checks(p, "Raise screen, no list, typed name")
            tap(p, "nc-back")
            p.wait_for_selector('[data-testid="home"]')

            # ---- 5. signal again: the list is fetched again; the person whose assignment ended is gone
            p.unroute(ROUTE)
            unlock_after_reload(p)
            p.wait_for_timeout(1500)
            open_staff_raise(p, "Minor", f"Pick walk: fresh list ({tag}, invented)")
            p.wait_for_selector('[data-testid="nc-staff-pick"]')
            names = pick_options(p)
            check("fresh list: fetched again with signal, inspector 2 offered", f"{NAME2} (inspector)" in names, str(names))
            check("fresh list: the person whose assignment ended is no longer offered", not any(name_t in x for x in names), str(names))
            tap(p, "nc-back")
            errs.check("the phone")
            b.close()
    finish()


if __name__ == "__main__":
    main()
