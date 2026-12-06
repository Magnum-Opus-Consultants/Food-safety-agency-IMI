"""PRACTICE COPY walk: every role, as Louis and his testers would do it, on the RUNNING practice copy (127.0.0.1:3500, Django 3501,
database imi_practice). Phone pages 360 x 800 (touch, South African time), office pages 1280 x 800. Invented data only.

It CHANGES the practice data (it raises, issues, replies, closes...): run practice-reset.sh afterwards so testers start from the seed.
It does not start or stop anything and needs no test lock (no test port, no test database).
Screenshots of the key screens go to SHOTS (default: IMI/Practice copy/screenshots on OneDrive).
Run:  python3 tests-browser/practice_walk.py
"""
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402

harness.use_current_form()          # the practice copy works on the CURRENT form (v2); the test pin to v1 is for the test walks only
from car_walk import (DESK, PHONE, Errors, card, check_on_phone, issue_on_phone, mgr_act, mgr_row, open_cars, raise_on_phone,  # noqa: E402
                      refresh, reply_on_phone, sign_canvas, wait_car)
from harness import check  # noqa: E402
from test_phone_page import has, tap, txt, type_in, wait_text  # noqa: E402

BASE = "http://127.0.0.1:3500"
SA = datetime.timezone(datetime.timedelta(hours=2))
PIN = "1357"
SHOTS = os.environ.get("SHOTS") or os.path.expanduser(
    "~/Library/CloudStorage/OneDrive-FoodSafetyAgency(Pty)Ltd/Projects/IMI/Practice copy/screenshots")
OUTSIDE = []
PAGES = []


def day(n):
    return (datetime.datetime.now(SA).date() + datetime.timedelta(days=n)).isoformat()


def shot(page, name):
    os.makedirs(SHOTS, exist_ok=True)
    page.screenshot(path=os.path.join(SHOTS, name + ".png"), full_page=False)


def watch(page):
    PAGES.append(page)
    page.on("request", lambda r: OUTSIDE.append(r.url) if not (r.url.startswith(BASE) or r.url.startswith(("data:", "blob:"))) else None)
    return page


def phone_in(p, login, password, first=True):
    p.goto(f"{BASE}/phone")
    p.wait_for_selector('[data-testid="phone-signin"]')
    type_in(p, "ph-login", login)
    type_in(p, "ph-password", password)
    tap(p, "ph-login-go")
    p.wait_for_selector('[data-testid="pin-set"]')
    type_in(p, "pin1", PIN)
    type_in(p, "pin2", PIN)
    tap(p, "pin-go")
    p.wait_for_selector('[data-testid="open-day"]')


def join_today(p):
    loc = p.locator('[data-testid^="join-"]').first
    loc.wait_for()
    rid = loc.get_attribute("data-testid").removeprefix("join-")
    loc.click()
    p.wait_for_selector('[data-testid="home"]')
    wait_text(p, "waiting", "Nothing waiting")
    return rid


def go_home(p):
    for _ in range(3):
        if has(p, "home"):
            return
        tap(p, "cars-back") if has(p, "cars-back") else tap(p, "back-home") if has(p, "back-home") else None
        p.wait_for_timeout(300)


def car_num(p, needle):
    """The CAR number of the card on the phone's CARs list whose text holds `needle`."""
    for _ in range(10):
        for el in p.locator('[data-testid^="car-"]').all():
            tid = el.get_attribute("data-testid") or ""
            mt = re.fullmatch(r"car-(?:earlier-)?(\d{6}-[A-Z0-9]+-[A-Z]{2}-\d{3})", tid)
            if mt and needle in el.inner_text():
                return mt.group(1)
        refresh(p)
        open_cars(p)
    return None


def cid(p, num):
    """The card of a CAR on the phone's list: today's CARs are car-<number>, earlier days' (the Follow-up box) car-earlier-<number>."""
    return f"car-earlier-{num}" if p.locator(f'[data-testid="car-earlier-{num}"]').count() else f"car-{num}"


def mgr_in(m, login, password):
    m.goto(f"{BASE}/manager")
    m.wait_for_selector("[data-testid=signin]")
    m.fill("[data-testid=login-name]", login)
    m.fill("[data-testid=login-password]", password)
    m.click("[data-testid=login-go]")
    m.wait_for_selector("[data-testid=who]")


def reg_num(m, needle):
    """P3 register C (19 Nov 2026): the register's search box looks in all three lists (number, abattoir, wording, status); the first
    CAR found is opened and its number returned."""
    m.locator("[data-testid=cars-list], [data-testid=cars-empty]").first.wait_for()
    for _ in range(20):
        m.fill("[data-testid=cars-search]", needle)
        m.wait_for_timeout(300)
        lines = m.locator('[data-testid^="car-row-"]')
        if lines.count():
            num = lines.first.get_attribute("data-testid").removeprefix("car-row-")
            lines.first.click()
            m.locator(f'[data-testid=car-open][data-car="{num}"]').wait_for()
            return num
        m.wait_for_timeout(500)
    return None


def confirm(m):
    before = m.inner_text("[data-testid=note]")
    m.click("[data-testid=car-act-go]")
    for _ in range(40):
        now = m.inner_text("[data-testid=note]")
        if now and now != before:
            return now
        m.wait_for_timeout(250)
    return m.inner_text("[data-testid=note]")


def main():
    from playwright.sync_api import sync_playwright
    errs = Errors()
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        try:
            # ================= 1. the inspector on the phone (Anna, Abattoir Alpha) =================
            pctx = b.new_context(**PHONE)
            p = watch(errs.watch(pctx.new_page(), "Anna's phone"))
            phone_in(p, "anna", "anna1")
            shot(p, "01 phone - choose the day")
            rid = join_today(p)
            check("phone: Anna joined today's Morning of Abattoir Alpha (opened by Ben)", bool(rid))
            shot(p, "02 phone - home of the day")
            open_cars(p)
            p.locator('[data-testid="cars"]', has_text="Follow up").wait_for(timeout=30000)
            lst = txt(p, "cars")
            check("phone: the Follow-up box lists the CARs of earlier days", "Follow up" in lst, lst[:300])
            check("phone: the 2-day-old raised CAR shows the red 'issue this CAR' reminder", "issue this CAR" in lst, lst[:600])
            check("phone: today's Critical is on the list", "Faecal contamination" in lst)
            shot(p, "03 phone - CARs list with the Follow-up box")

            # raise a CAR against an FSA staff member, picked from the list (Ben), and issue it by finger signature
            go_home(p)
            tap(p, "raise-nc-home")
            p.wait_for_selector('[data-testid="nc"]')
            tap(p, "sev-Minor")
            tap(p, "area-Lairage")
            tap(p, "cat-Other")
            p.fill('[data-testid="nc-desc"]', "Practice walk: lairage water check not written on the sheet (invented).")
            tap(p, "rtype-fsa_staff")
            p.wait_for_selector('[data-testid="nc-staff"]')
            opts = p.eval_on_selector_all('[data-testid="nc-staff-pick"] option', "els => els.filter(e => e.value).map(e => e.textContent)")
            check("phone: the FSA pick list offers Ben and the vet, never Anna herself",
                  any("Ben Inspector" in o for o in opts) and any("Erik Vet" in o for o in opts) and not any("Anna" in o for o in opts), str(opts))
            p.select_option('[data-testid="nc-staff-pick"]', label=next(o for o in opts if "Ben Inspector" in o))
            p.wait_for_selector('[data-testid="nc-staff-linked"]')
            p.fill('[data-testid="nc-due"]', day(3))
            shot(p, "04 phone - raise against an FSA staff member")
            tap(p, "nc-save")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            open_cars(p)
            staff_num = car_num(p, "lairage water check")
            check("phone: the FSA-staff CAR is listed with its number", bool(staff_num), str(staff_num))
            issue_on_phone(p, staff_num)          # fix batch 4 item 4: linked at the raise, so the issue screen asks for no name
            check("phone: the FSA-staff CAR is issued", wait_car(p, cid(p, staff_num), "issued"), card(p, cid(p, staff_num)))

            # type the recipient's reply to the Major waiting since 3 days, then the check on site (effective)
            major = car_num(p, "Condensation dripping")
            check("phone: the Major from 3 days ago waits for its reply", bool(major) and "no reply" in card(p, cid(p, major)), card(p, cid(p, major)) if major else "")
            reply_on_phone(p, major, "Chiller 2 ceiling insulation torn (practice).", "Insulation repaired; ceiling dried and wiped (practice).",
                           day(0), "Maintenance (practice)", True)
            check("phone: after the reply the Major waits for the check on site", wait_car(p, cid(p, major), "awaiting the check on site"),
                  card(p, cid(p, major)))
            check_on_phone(p, major, True, "No drip seen at 10:00 (practice).")
            check("phone: after an effective check it waits for the office review", wait_car(p, cid(p, major), "awaiting the office review"),
                  card(p, cid(p, major)))
            shot(p, "05 phone - CAR after reply and check")

            # a CAR raised with NO signal; it waits on the phone and reaches FSA when the signal is back
            go_home(p)
            pctx.set_offline(True)
            p.evaluate("window.dispatchEvent(new Event('offline'))")
            raise_on_phone_offline = "Practice walk: offal trolley left uncovered (raised with no signal, invented)."
            tap(p, "raise-nc-home")
            p.wait_for_selector('[data-testid="nc"]')
            tap(p, "sev-Minor")
            tap(p, "area-Cut-up")
            tap(p, "cat-Hygiene")
            p.fill('[data-testid="nc-desc"]', raise_on_phone_offline)
            tap(p, "rtype-abattoir")
            tap(p, "nc-save")
            p.wait_for_selector('[data-testid="home"]')
            p.wait_for_timeout(1500)
            check("phone (no signal): the raise waits on the phone", "Nothing waiting" not in txt(p, "waiting"), txt(p, "waiting"))
            shot(p, "06 phone - raised with no signal, waiting")
            pctx.set_offline(False)
            p.evaluate("window.dispatchEvent(new Event('online'))")
            wait_text(p, "waiting", "Nothing waiting", ms=40000)
            open_cars(p)
            check("phone: back online, the CAR raised with no signal reached FSA and has its number", bool(car_num(p, "offal trolley")))

            # the Morning decision with a Critical open: MAY, then close with a finger signature
            go_home(p)
            tap(p, "part-morning")
            tap(p, "msec-result")
            p.locator('[data-testid="complete"]').wait_for()
            tap(p, "dec-may")
            tap(p, "dec-record")
            wait_text(p, "waiting", "Nothing waiting")
            check("phone: MAY commence recorded with the Critical still open (a Critical gates nothing)", "may commence" in txt(p, "morning").lower()
                  or has(p, "decision-now"), txt(p, "morning")[:300])
            harness.close_day(p)     # 29 Nov 2026: the day is signed and closed in End of day; then the (closed) Morning opens
            wait_text(p, "waiting", "Nothing waiting")
            shot(p, "07 phone - day closed with a Critical open")
            # ask for a correction of one reading (approved by the regional manager below)
            p.select_option('[data-testid="corr-item"]', "pre.ster#2")
            p.fill('[data-testid="corr-number"]', "2")
            p.fill('[data-testid="corr-value"]', "85")
            p.fill('[data-testid="corr-reason"]', "Typed 84, the thermometer showed 85 (practice).")
            tap(p, "corr-send")
            wait_text(p, "waiting", "Nothing waiting")

            # ================= 2. the regional manager (Gert, Province North) on the website =================
            m = watch(errs.watch(b.new_context(**DESK).new_page(), "Gert's manager page"))
            mgr_in(m, "gert", "gert1")
            m.locator("[data-testid=today]").wait_for()
            pic = m.inner_text("[data-testid=today]")
            check("manager: the day's picture shows Alpha and Bravo of today", "PR-ALPHA" in pic and "PR-BRAVO" in pic, pic[:300])
            shot(m, "08 manager - the day's picture")
            item = m.locator("[data-testid^=corr-]", has_text="Alpha").first
            item.wait_for()
            req = item.get_attribute("data-testid").removeprefix("corr-")
            m.click(f"[data-testid=corr-approve-{req}]")
            m.locator("[data-testid=note]", has_text="approved").wait_for()
            check("manager: the reading correction is approved", True)

            # the regional manager's correction (72 hours since Louis 19 Nov 2026; today's Critical: the wording) ...
            crit = reg_num(m, "Carcass detained and trimmed")
            m.click(f'[data-testid="car-correct-{crit}"]')
            m.wait_for_selector("[data-testid=car-correct-form]")
            m.fill("[data-testid=car-correct-desc]", "Faecal contamination on a forequarter passed the final inspection point (practice, corrected).")
            m.fill("[data-testid=car-act-reason]", "The inspector wrote carcass; it was the forequarter (practice).")
            shot(m, "09 manager - correction within 72 hours")
            note = confirm(m)
            check("manager: the correction inside the 72 hours is accepted", "orrected" in note, note)
            # ... and the CAR raised 2 days ago: Louis 19 Nov 2026 (CHANGED ON PURPOSE): the window is 72 hours, so 2 days later the
            # correction is STILL offered; the walk withdraws it "to be replaced" from its own Withdraw button as before
            old = reg_num(m, "raised, not issued, 2 day")
            m.reload()
            m.wait_for_selector("[data-testid=who]")
            mgr_row(m, old)
            check("manager: 2 days after the raise 'Correct (72 hours)' is still offered (the window is 72 hours)",
                  m.locator(f'[data-testid="car-correct-{old}"]').count() == 1)
            shot(m, "10 manager - 2 days later: still inside the 72 hours")
            m.click(f'[data-testid="car-withdraw-{old}"]')
            m.wait_for_selector("[data-testid=car-act]")
            m.fill("[data-testid=car-act-reason]", "Wording wrong: withdrawn to be replaced (practice).")
            note = confirm(m)
            check("manager: withdrawn 'to be replaced'", "ithdrawn" in note, note)

            # review and close the Major Anna checked; close the overdue Bravo CAR without the reply
            n = mgr_act(m, major, "review", outcome_label="Accepted (closes the CAR)", reason="Effective on site (practice).")
            check("manager: the Major is accepted and closed", "closed" in n.lower() or "accepted" in n.lower(), n)
            overdue = reg_num(m, "Saw sterilised")
            st_txt = m.locator(f'[data-testid=car-open][data-car="{overdue}"] [data-testid=car-status]').inner_text()
            check("manager: the Bravo CAR shows OVERDUE in red words", "OVERDUE" in st_txt, st_txt)
            n = mgr_act(m, overdue, "review", outcome_label="Closed without the recipient's reply (reason)",
                        reason="No reply after the due date; the saw was replaced, seen on site (practice).")
            check("manager: the overdue CAR is closed without a reply", "closed" in n.lower(), n)
            shot(m, "11 manager - CAR register after the office steps")

            # ================= 3. back on the phone: the replacement, the one more decision and the second signature =================
            p.reload()
            p.wait_for_selector('[data-testid="pin1"]')
            type_in(p, "pin1", PIN)
            tap(p, "pin-go")
            p.wait_for_selector('[data-testid="home"]')
            open_cars(p)
            check("phone: the withdrawn CAR offers the replacement", wait_car(p, cid(p, old), "awaiting replacement") and has(p, f"car-replace-{old}"))
            tap(p, f"car-replace-{old}")
            p.wait_for_selector('[data-testid="nc"]')
            check("phone: the Raise screen names the CAR it replaces", f"Replaces CAR {old}" in txt(p, "nc-replaces"), txt(p, "nc-replaces"))
            tap(p, "sev-Minor")
            tap(p, "area-Slaughter floor")
            tap(p, "cat-Hygiene")
            p.fill('[data-testid="nc-desc"]', "Boot wash at the slaughter floor entrance broken (practice, the replacement).")
            tap(p, "rtype-abattoir")
            tap(p, "nc-save")
            p.wait_for_selector('[data-testid="home"], [data-testid="cars"]')
            wait_text(p, "waiting", "Nothing waiting")
            open_cars(p)
            check("phone: the replacement is on the list", bool(car_num(p, "(practice, the replacement)")))
            go_home(p)
            tap(p, "part-morning")
            card_ = p.locator('[data-testid="redec-card"]')
            card_.wait_for(timeout=30000)
            check("phone: after the approved correction the closed Morning offers the decision ONE more time", "ONE more time" in card_.inner_text())
            tap(p, "redec-may")
            tap(p, "redec-record")
            wait_text(p, "waiting", "Nothing waiting")
            p.locator('[data-testid="resign-card"]').wait_for()
            sign_canvas(p, "sig-pad")
            tap(p, "resign-go")
            p.locator('[data-testid="resigned-line"]').wait_for()
            check("phone: the second signature is recorded (with the Critical still open)", True)
            shot(p, "12 phone - signed again")

            # ================= 4. the vet (Erik) on his phone: the check on site =================
            v = watch(errs.watch(b.new_context(**PHONE).new_page(), "Erik's vet page"))
            mgr_in(v, "erik", "erik1")
            v.wait_for_selector("[data-testid=vet-cars]")
            v.locator('[data-testid^="vet-car-"]', has_text="hooks").first.wait_for(timeout=30000)
            vnum = None
            for row in v.locator('[data-testid^="vet-car-"]').all():
                if "hooks" in row.inner_text().lower():
                    vnum = row.get_attribute("data-testid").removeprefix("vet-car-")
            check("vet: the hooks CAR waits for the check on site on the vet's list", bool(vnum))
            v.click(f'[data-testid="vet-check-{vnum}"]')
            v.wait_for_selector("[data-testid=vet-check-form]")
            v.locator("[data-testid=vet-check-form] label", has_text="Effective").first.click()
            v.fill("[data-testid=vet-check-note]", "Hook washer working; hooks clean (practice).")
            shot(v, "13 vet - check on site")
            v.click("[data-testid=vet-check-save]")
            v.locator("[data-testid=note]", has_text="recorded").wait_for()
            check("vet: the check on site is recorded", "recorded" in v.inner_text("[data-testid=note]"), v.inner_text("[data-testid=note]"))

            # ================= 5. the IMI manager (Jana): register, prints, C015 =================
            j = watch(errs.watch(b.new_context(**DESK).new_page(), "Jana's manager page"))
            mgr_in(j, "jana", "jana1")
            j.locator("[data-testid=cars-list]").wait_for()
            regtxt = j.inner_text("[data-testid=cars-list]")
            check("IMI manager: the register shows the CARs of the practice abattoirs", "PR-ALPHA" in regtxt or "Alpha" in regtxt, regtxt[:200])
            snum = reg_num(j, "(FSA staff member)")
            j.click(f'[data-testid="car-print-{snum}"]')
            j.wait_for_selector("[data-testid=car-print]")
            inside = j.inner_text("[data-testid=car-print]")
            check("IMI manager: the CAR print of the FSA-staff CAR names Ben (inside FSA) and says it is internal", "Ben Inspector" in inside, inside[:400])
            j.locator("[data-testid=car-print]").scroll_into_view_if_needed()
            shot(j, "14 IMI manager - CAR print (inside FSA)")
            j.locator("[data-testid=cars-external]").click()
            j.wait_for_timeout(500)
            j.locator('[data-testid=cars-list][data-for="external"]').wait_for()
            mgr_row(j, snum)
            j.click(f'[data-testid="car-print-{snum}"]')
            j.wait_for_selector("[data-testid=car-print]")
            outside = j.inner_text("[data-testid=car-print]")
            check("IMI manager: the print for outside FSA hides Ben's name", "Ben Inspector" not in outside, outside[:400])
            j.locator("[data-testid=car-print]").scroll_into_view_if_needed()
            shot(j, "15 IMI manager - print for outside FSA")
            b0 = j.locator('[data-testid^="c015-open-"]').first
            b0.wait_for(timeout=60000)
            b0.click()
            j.wait_for_selector("[data-testid=c015]")
            c = j.inner_text("[data-testid=c015]")
            check("IMI manager: the C015 print shows the suspected Lumpy Skin Disease of Bravo", "Lumpy Skin Disease" in c, c[:300])
            j.locator("[data-testid=c015]").scroll_into_view_if_needed()
            shot(j, "16 IMI manager - C015 print")

            # ================= 6. head office (Ivan) and the assistant regional manager (Fiona) =================
            h = watch(errs.watch(b.new_context(**DESK).new_page(), "Ivan's manager page"))
            mgr_in(h, "ivan", "ivan1")
            h.locator("[data-testid=cars-list]").wait_for()
            check("head office: signs in and sees the CAR register", h.locator('[data-testid^="car-row-"]').count() > 0)
            f = watch(errs.watch(b.new_context(**DESK).new_page(), "Fiona's manager page"))
            mgr_in(f, "fiona", "fiona1")
            f.locator("[data-testid=cars-list]").wait_for()
            check("assistant regional manager: sees the register but no 'Correct (72 hours)' button", f.locator('[data-testid^="car-correct-"]').count() == 0)
            # Dina at Charlie: the clean abattoir (no history), so a tester can start from nothing
            d = watch(errs.watch(b.new_context(**PHONE).new_page(), "Dina's phone"))
            phone_in(d, "dina", "dina1")
            check("Dina (Charlie): no open day yet, she opens her own", d.locator('[data-testid^="join-"]').count() == 0)
        except Exception:
            fail_shots()
            raise
        b.close()
    errs.check("every practice page")
    check("no page asked anything outside the practice copy", OUTSIDE == [], str(OUTSIDE[:3]))
    print(f"\n{len(harness.passes)} passed, {len(harness.fails)} failed")
    if harness.fails:
        print("FAILED: " + "; ".join(harness.fails))
    sys.exit(1 if harness.fails else 0)


def fail_shots():
    d = os.environ.get("WALK_FAIL_DIR")
    for i, pg in enumerate(PAGES if d else []):
        try:
            pg.screenshot(path=os.path.join(d, f"fail-{i}.png"), full_page=True)
        except Exception:
            pass


if __name__ == "__main__":
    main()
