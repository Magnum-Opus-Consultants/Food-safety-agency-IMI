"""Shared by the CAR browser walks of batch A part 1 (item A15, design addendum 11 v2.5; brief 12 section 5).

Phone 360 x 800 (touch, South African time), manager page 1280 x 800. Invented data only. Every walk uses these helpers so the same
three checks run everywhere (item A15 point 10): no script error on any page, a visible label joined to every box, and the SIGNED
Morning's fingerprint unchanged by the CAR work (follow-up lines are new rows outside the Morning: R-N6).
"""
import base64
import datetime
import json
import struct
import zlib

from harness import NX, PW, SA, check, close_day
from test_fix_p2_labels import UNLABELLED
from test_phone_page import PIN, has, no_sideways, tap, txt, type_in, wait_text

PHONE = {"viewport": {"width": 360, "height": 800}, "is_mobile": True, "has_touch": True, "timezone_id": "Africa/Johannesburg", "locale": "en-ZA"}
DESK = {"viewport": {"width": 1280, "height": 800}, "timezone_id": "Africa/Johannesburg", "locale": "en-ZA"}


def today():
    return datetime.datetime.now(SA).date()


def day(n):
    """The South African date n days from today, as the date boxes take it (YYYY-MM-DD)."""
    return (today() + datetime.timedelta(days=n)).isoformat()


def tiny_png():
    """A small white PNG as a data URL (a finger signature for an API phone; the server checks only that it is a real PNG)."""
    w = h = 24
    raw = b"".join(b"\x00" + b"\xff\xff\xff" * w for _ in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    return "data:image/png;base64," + base64.b64encode(png).decode()


class Errors:
    """Script errors of every page of a walk (point 10)."""

    def __init__(self):
        self.items = []

    def watch(self, page, name):
        page.on("pageerror", lambda e: self.items.append(f"{name}: {e}"))
        return page

    def check(self, where="every page"):
        check(f"no script errors on {where}", self.items == [], str(self.items[:3]))


def labelled(p, where, root=None):
    """The phone's rule (QA P2 7, 14 Nov 2026): every box has a VISIBLE label joined to it. `root` limits it to one part of a page (the
    manager page's CAR register and its forms are held to the phone's rule; the rest of the manager page is checked by `named`)."""
    script = UNLABELLED if root is None else UNLABELLED.replace("document.querySelectorAll('main input, main textarea, main select')",
                                                                f"document.querySelectorAll({json.dumps(f'{root} input, {root} textarea, {root} select')})")
    bad = p.evaluate(script)
    check(f"{where}: every box has a visible label joined to it", bad == [], str(bad[:6]))


NAMED = """() => { const out = []; document.querySelectorAll('main input, main textarea, main select').forEach(el => {
  const b = el.getBoundingClientRect(); if (b.width === 0 && b.height === 0) return;
  const lab = Array.from(el.labels || []).some(l => l.innerText.trim().length > 1);
  if (!lab && !(el.getAttribute('aria-label') || '').trim()) out.push(el.getAttribute('data-testid') || el.outerHTML.slice(0, 60)); }); return out; }"""


def named(p, where):
    """The whole manager page: every box has a name a screen reader reads (a joined label or aria-label), the standard the manager page
    was built to before batch A (corrections, conflicts and site settings use aria-label)."""
    bad = p.evaluate(NAMED)
    check(f"{where}: every box has a name (label or aria-label)", bad == [], str(bad[:6]))


def phone_sign_in(p, login="insp1"):
    p.goto(f"http://127.0.0.1:{NX}/phone")
    p.wait_for_selector('[data-testid="phone-signin"]')
    type_in(p, "ph-login", login)
    type_in(p, "ph-password", PW)
    tap(p, "ph-login-go")
    p.wait_for_selector('[data-testid="pin-set"]')
    type_in(p, "pin1", PIN)
    type_in(p, "pin2", PIN)
    tap(p, "pin-go")
    p.wait_for_selector('[data-testid="open-day"]')


def phone_join(p, rid):
    p.locator(f'[data-testid="join-{rid}"]').wait_for()
    tap(p, f"join-{rid}")
    p.wait_for_selector('[data-testid="home"]')
    wait_text(p, "waiting", "Nothing waiting")


def refresh(p):
    """The phone asks the server again (as it does when the signal comes back)."""
    p.evaluate("window.dispatchEvent(new Event('online'))")
    p.wait_for_timeout(1200)


def sign_canvas(p, testid):
    loc = p.locator(f'[data-testid="{testid}"]')
    loc.scroll_into_view_if_needed()
    box = loc.bounding_box()
    p.mouse.move(box["x"] + 20, box["y"] + 40)
    p.mouse.down()
    for i in range(1, 12):
        p.mouse.move(box["x"] + 20 + i * 20, box["y"] + 40 + (i % 3) * 25)
    p.mouse.up()


def close_morning_on_phone(p):
    """The browser phone closes the day (a decision is already on record) with a finger signature. 29 Nov 2026: in END OF DAY (the
    Morning ends with the decision), the same signed morning.close."""
    close_day(p, then_morning=False)
    wait_text(p, "waiting", "Nothing waiting")
    tap(p, "back-home") if has(p, "back-home") else None


def open_cars(p):
    if not has(p, "cars"):
        if not has(p, "home"):
            tap(p, "back-home") if has(p, "back-home") else None
        tap(p, "cars-home")
    p.wait_for_selector('[data-testid="cars"]')


def wait_car(p, testid, needle, tries=12):
    """Wait until the CAR card shows `needle` (the phone shows the server's picture after each sync); asks the server again between tries."""
    for _ in range(tries):
        loc = p.locator(f'[data-testid="{testid}"]', has_text=needle)
        if loc.count():
            return True
        refresh(p)
        if not has(p, "cars"):
            open_cars(p)
    return False


def card(p, testid):
    loc = p.locator(f'[data-testid="{testid}"]')
    return loc.first.inner_text() if loc.count() else ""


def raise_on_phone(p, level, desc, imm="", rtype="abattoir", recipient="", due="", observed=None, area="Slaughter floor", cat="Hygiene"):
    """The Raise screen, as an inspector fills it. Returns after the raise left the phone."""
    tap(p, "raise-nc-home")
    p.wait_for_selector('[data-testid="nc"]')
    tap(p, f"sev-{level}")
    tap(p, f"area-{area}")
    tap(p, f"cat-{cat}")
    p.fill('[data-testid="nc-desc"]', desc)
    if imm:
        p.fill('[data-testid="nc-imm"]', imm)
    tap(p, f"rtype-{rtype}")
    if recipient:
        p.fill('[data-testid="nc-recipient"]', recipient)
    if observed:
        p.fill('[data-testid="nc-observed"]', observed)
    if due:
        p.fill('[data-testid="nc-due"]', due)
    labelled(p, f"raise a {level} non-conformance")
    check(f"raise {level}: no sideways scroll on the phone", no_sideways(p))
    tap(p, "nc-save")
    p.wait_for_selector('[data-testid="home"]')
    wait_text(p, "waiting", "Nothing waiting")


def issue_on_phone(p, num, name=None, due=None, paper=None):
    tap(p, f"car-issue-{num}")
    p.wait_for_selector('[data-testid="car-issue"]')
    if name is not None:
        p.fill('[data-testid="car-issue-name"]', name)
    if due is not None:
        p.fill('[data-testid="car-issue-due"]', due)
    if paper:
        p.fill('[data-testid="car-issue-paper"]', paper)
    labelled(p, f"issue CAR {num}")
    sign_canvas(p, "sig-pad")
    tap(p, "car-issue-go")
    p.wait_for_selector('[data-testid="cars"]')
    wait_text(p, "waiting", "Nothing waiting")


def reply_on_phone(p, num, rc, ca, on, by, signed):
    tap(p, f"car-reply-{num}")
    p.wait_for_selector('[data-testid="car-reply"]')
    p.fill('[data-testid="car-reply-rc"]', rc)
    p.fill('[data-testid="car-reply-ca"]', ca)
    if on:
        p.fill('[data-testid="car-reply-on"]', on)
    if by:
        p.fill('[data-testid="car-reply-by"]', by)
    tap(p, "car-reply-signed-yes" if signed else "car-reply-signed-no")
    labelled(p, f"reply to CAR {num}")
    mark = txt(p, "car-reply-mark")
    tap(p, "car-reply-save")
    p.wait_for_selector('[data-testid="cars"]')
    wait_text(p, "waiting", "Nothing waiting")
    return mark


def check_on_phone(p, num, effective, note="", new_due=None):
    tap(p, f"car-check-{num}")
    p.wait_for_selector('[data-testid="car-check"]')
    tap(p, "car-check-yes" if effective else "car-check-no")
    if not effective:
        disabled_without_due = p.locator('[data-testid="car-check-save"]').is_disabled()
        check(f"CAR {num}: 'not effective' cannot be saved without a new due date", disabled_without_due)
        p.fill('[data-testid="car-check-due"]', new_due)
    if note:
        p.fill('[data-testid="car-check-note"]', note)
    labelled(p, f"check on site of CAR {num}")
    tap(p, "car-check-save")
    p.wait_for_selector('[data-testid="cars"]')
    wait_text(p, "waiting", "Nothing waiting")


def correction_window_hours(login="rm1"):
    """Louis 19 Nov 2026: correction window 72 hours. The walks never write the number: they read it from the server (the register's
    correction_window_hours = carcorrect.CORRECTION_WINDOW_HOURS)."""
    from harness import WebSession
    code, body = WebSession(login).get("cars/register")
    assert code == 200, (code, body)
    return body["correction_window_hours"]


def mgr_sign_in(m, login):
    m.goto(f"http://127.0.0.1:{NX}/manager")
    m.wait_for_selector("[data-testid=signin]")
    m.fill("[data-testid=login-name]", login)
    m.fill("[data-testid=login-password]", PW)
    m.click("[data-testid=login-go]")
    m.wait_for_selector("[data-testid=who]")


def mgr_sign_out(m):
    m.click("[data-testid=signout]")
    m.wait_for_selector("[data-testid=signin]")


LOADED = "[data-testid=cars-list], [data-testid=cars-empty]"


def mgr_row(m, num):
    """P3 register C (19 Nov 2026): the register is a list with ONE open CAR. This finds the CAR (the search box looks in all three
    lists), opens it, and returns the OPEN CAR (testid car-open, data-car=<number>): it holds every field the old table row had (car-status,
    car-n5, car-n6, car-recipient, car-critical-open, N7, N9 ...) and the CAR's buttons (car-print-, car-correct-, car-review-, ...)."""
    pane = m.locator(f'[data-testid=car-open][data-car="{num}"]')
    m.locator(LOADED).first.wait_for()
    if pane.count() == 0:
        m.fill("[data-testid=cars-search]", num)
        line = m.locator(f'[data-testid="car-row-{num}"]')
        line.wait_for()
        line.click()
    pane.wait_for()
    return pane


def mgr_act(m, num, kind, outcome_label=None, reason="", due=None, without=False, wkind_label=None, sign=True):
    """kind: review | withdraw | due. Fills the form on the manager page and confirms; returns the note the page shows."""
    m.reload()
    m.wait_for_selector("[data-testid=who]")
    mgr_row(m, num)
    m.click(f'[data-testid="car-{kind}-{num}"]')
    m.wait_for_selector("[data-testid=car-act]")
    if outcome_label:
        m.locator("[data-testid=car-review-form] label", has_text=outcome_label).click()
    if wkind_label:
        m.locator("[data-testid=car-act] label", has_text=wkind_label).click()
    if without:
        m.locator("[data-testid=car-review-form] label", has_text="Accept without on-site check").click()
    if due is not None:
        m.fill("[data-testid=car-review-due]" if kind == "review" else "[data-testid=car-act-due]", due)
    if reason:
        m.fill("[data-testid=car-act-reason]", reason)
    labelled(m, f"manager: {kind} form of CAR {num}", root="[data-testid=car-act]")
    named(m, f"manager page with the {kind} form open")
    if kind == "review" and sign:
        sign_canvas(m, "car-review-sig")
    before = m.inner_text("[data-testid=note]")
    m.click("[data-testid=car-act-go]")
    for _ in range(40):
        now = m.inner_text("[data-testid=note]")
        if now and now != before:
            return now
        m.wait_for_timeout(250)
    return m.inner_text("[data-testid=note]")


def mgr_print(m, num, external=False):
    """Opens the CAR print on the manager page; returns {line no: value} plus the marks and the internal line."""
    ext = m.locator("[data-testid=cars-external]")
    if ext.is_checked() != external:
        ext.click()
        m.wait_for_timeout(150)
        # the other register's rows go at once; wait for the new list (P3 register C: the list, no longer the table)
        m.locator(f'[data-testid=cars-list][data-for="{"external" if external else "inside"}"]').wait_for()
    mgr_row(m, num)
    m.click(f'[data-testid="car-print-{num}"]')
    m.wait_for_selector("[data-testid=car-print]")
    out = {f"CA{i}": m.inner_text(f"[data-testid=car-print-CA{i}]") for i in range(1, 17)}
    out["marks"] = [m.locator("[data-testid=car-print-mark]").nth(i).inner_text() for i in range(m.locator("[data-testid=car-print-mark]").count())]
    out["internal"] = m.inner_text("[data-testid=car-print-internal]") if m.locator("[data-testid=car-print-internal]").count() else ""
    out["all"] = m.inner_text("[data-testid=car-print]")
    return out


def morning_fingerprint(api):
    """What the SIGNED Morning is: the fingerprint signed at the close and everything that says whether it is still current."""
    st = api.state()
    return json.dumps({k: st.get(k) for k in ("facts_hash", "closed", "closed_at", "out_of_date", "morning_state", "resign_due",
                                              "redecision_used", "resigned_at", "decision")}, sort_keys=True)


def car_of(api, num=None, desc=None, rid=None):
    """A CAR as the server holds it in the record state of its own day."""
    from harness import call
    st = api.state() if rid is None else call(f"records/{rid}/state", tok=api.tok)[1]
    for c in st["cars"]:
        if (num and c["car_number"] == num) or (desc and c["description"] == desc):
            return c
    return None
