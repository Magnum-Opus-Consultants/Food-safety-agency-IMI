"""P3 register option C (Louis, 19 Nov 2026: the 12-column CAR register is "absolutely too busy, it will frustrate the operator especially if
there are a lot of NCRs"; after the research sheet: "I like c please"). A LIST on the left and ONE open CAR on the right.

60 invented CARs are raised at abattoir A through the program's own routes (API phones, the managers' routes): 10 never issued for 3 days,
10 overdue, 10 issued and waiting, 6 awaiting the review, 6 Majors awaiting the check on site, 6 closed, 2 withdrawn, 1 to FSA staff, 8 raised
today and 1 Critical. Their arrival is set (correction window + 1) hours back (TEST ONLY, as test_car_rm_correction does) except the 8 of today.
Checked at 1280 and 390 px wide, as the regional manager (rm1) and the vet (vet1):
- the three filter buttons and their counts (equal to the server's), 'Needs me' the default, the first CAR of that list open;
- the list line (level as a WORD, the reason in words with "!", abattoir, area, number), search over all three lists;
- the open CAR's fields and buttons; 'Correct (72 hours)' only inside the correction window and gone after it;
- on a phone: the list fills the screen, a tapped CAR fills it with a big Back button, every button at least 44 x 44 px;
- "Print for outside FSA" still hides the FSA staff member's name (list, open CAR, print);
- the abattoir dropdown (Louis, 19 Nov 2026): the abattoirs of the viewer's scope only; choosing one narrows the counts and the search;
- page height and the number of buttons (before: Gert's practice page 10 802 px and 195 buttons at 1280, 21 742 px at 390), no
  sideways scroll at 390.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_p3_register_c.py"""
import secrets

from car_walk import correction_window_hours  # noqa: E402  (Louis 19 Nov 2026: 72 hours, read from the server)
from car_walk import DESK, PHONE, Errors, car_of, day, labelled, mgr_row, mgr_sign_in, mgr_sign_out, named, tiny_png
from harness import Phone, Servers, WebSession, check, django, finish, watch_outside
from test_car_follow_up_offline import earlier_day

NAME1 = "Inspector Test 1 (invented)"
AGE_SQL = """
from django.db import connection, transaction
with transaction.atomic(), connection.cursor() as c:
    c.execute("ALTER TABLE ledger_messagereceipt DISABLE TRIGGER no_change")
    c.execute("UPDATE ledger_messagereceipt SET received_at = received_at - make_interval(hours => [HOURS]) WHERE message_id IN "
              "(SELECT message_id FROM ledger_nonconformance WHERE car_number = ANY(%s))", [NUMS])
    print("aged", c.rowcount)
    c.execute("ALTER TABLE ledger_messagereceipt ENABLE TRIGGER no_change")
"""
MEASURE = """() => { const reg = document.querySelector('[data-testid=cars-register]'); const b = reg ? reg.getBoundingClientRect() : null;
  const small = Array.from(document.querySelectorAll('[data-testid=cars-register] button')).filter(x => { const r = x.getBoundingClientRect();
    return r.width > 0 && (r.height < 44 || r.width < 44); }).map(x => x.getAttribute('data-testid') || x.innerText.slice(0, 20));
  return {page: document.documentElement.scrollHeight, scrollW: document.documentElement.scrollWidth, clientW: document.documentElement.clientWidth,
          buttons: document.querySelectorAll('main button').length, regButtons: reg ? reg.querySelectorAll('button').length : 0,
          regHeight: b ? Math.round(b.height) : 0, small}; }"""


def age(nums):
    r = django("shell", "-c", AGE_SQL.replace("[NUMS]", repr([list(nums)])).replace("[HOURS]", str(correction_window_hours() + 1)))
    return f"aged {len(nums)}" in r.stdout


def make_cars(tag):
    """The 60 invented CARs; returns {kind: [car numbers]} and the numbers whose arrival must be set (window + 1) hours back."""
    old = earlier_day(72)
    cars = {}

    def raise_(ph, kind, i, level="Minor", hours=0, **extra):
        p = {"level": level, "area": "Chiller", "category": "Temperature", "description": f"P3C {kind} {i} ({tag}, invented)", **extra}
        if level != "Minor":
            p["immediate_action"] = "Product held (invented)"
        r = ph.send("nc.raise", p, entered_hours_ago=hours)
        assert r["outcome"] == "accepted", r
        cars.setdefault(kind, []).append(r["car_number"])
        return r["car_number"]

    def issue(ph, num, **extra):
        c = car_of(ph, num)
        r = ph.send("nc.issue", {"nc_id": c["nc_id"], "recipient_type": "abattoir", "signature_png": tiny_png(), "car_hash": c["car_hash"], **extra})
        assert r["outcome"] == "accepted", r

    def reply(ph, num):
        c = car_of(ph, num)
        r = ph.send("nc.reply", {"nc_id": c["nc_id"], "root_cause": "Step missed (invented)", "corrective_action": "Step added (invented)",
                                 "corrected_on": day(0), "corrected_by": "floor supervisor", "signed_on_paper": True})
        assert r["outcome"] == "accepted", r

    for i in range(10):
        raise_(old, "not_issued", i, hours=72, due_on=day(5))
    for i in range(10):
        issue(old, raise_(old, "overdue", i, hours=72, due_on=day(-2)))
    for i in range(10):     # the first one carries a date to be checked (observed 20 days before the raise): a flag for the line
        issue(old, raise_(old, "waiting", i, level="Major", hours=72, due_on=day(5), **({"observed_on": day(-23)} if i == 0 else {})))
    for i in range(6):
        n = raise_(old, "to_review", i, hours=72, due_on=day(5))
        issue(old, n)
        reply(old, n)
    for i in range(6):
        n = raise_(old, "to_check", i, level="Major", hours=72, due_on=day(5))
        issue(old, n)
        reply(old, n)
    arm, rm = WebSession("arm1"), WebSession("rm1")
    for i in range(6):
        n = raise_(old, "closed", i, hours=72, due_on=day(5))
        issue(old, n)
        reply(old, n)
        c = car_of(old, n)
        code, body = arm.post(f"records/{old.rid}/cars/{c['nc_id']}/review", {"outcome": "accepted", "text": "", "signature_png": tiny_png()})
        assert code == 200, (code, body)
    for i in range(2):
        c = car_of(old, raise_(old, "withdrawn", i, hours=72, due_on=day(5)))
        code, body = rm.post(f"records/{old.rid}/cars/{c['nc_id']}/withdraw", {"kind": "raised_in_error", "reason": "Wrong abattoir (invented)"})
        assert code == 200, (code, body)
    pid = person_id("insp1")
    n = raise_(old, "staff", 0, hours=72, due_on=day(5), recipient_type="fsa_staff", recipient_person_id=pid)
    issue(old, n, recipient_type="fsa_staff", recipient="inspector", recipient_person_id=pid)
    today = Phone("insp2")
    today.open_and_fill()
    raise_(today, "critical", 0, level="Critical", due_on=day(3))
    for i in range(8):
        raise_(today, "new_today", i, due_on=day(5))
    aged = [x for k, v in cars.items() if k != "new_today" for x in v]
    return cars, aged, today


def person_id(login):
    r = django("shell", "-c", f"from people.models import Person; print('PID=' + str(Person.objects.get(login_name='{login}').pk))")
    return next(x[4:] for x in r.stdout.split() if x.startswith("PID="))


def server_view(login):
    code, body = WebSession(login).get("cars/register")
    assert code == 200, (code, body)
    return body


def buttons_and_default(m, who, body):
    counts = body["counts"]
    for b, words in (("needs_me", "Needs me"), ("waiting", "Waiting on others"), ("closed", "Closed")):
        t = m.inner_text(f"[data-testid=cars-filter-{b}]")
        check(f"{who}: button '{words} ({counts[b]})' shows the server's count", t == f"{words} ({counts[b]})", t)
    want = "needs_me" if counts["needs_me"] else "waiting"
    check(f"{who}: the default list is '{want}'", m.get_attribute(f"[data-testid=cars-filter-{want}]", "aria-pressed") == "true")
    check(f"{who}: the three counts add up to every CAR listed ({len(body['rows'])})", sum(counts.values()) == len(body["rows"]))


def main():
    from playwright.sync_api import sync_playwright
    tag = secrets.token_hex(3)
    with Servers():
        cars, aged, today = make_cars(tag)
        check("60 invented CARs raised through the program's routes", sum(len(v) for v in cars.values()) == 60, {k: len(v) for k, v in cars.items()})
        check("their arrival set (window + 1) hours back, except the 8 of today (test only)", age(aged))
        rm_body = server_view("rm1")
        rows = {r["N2"]: r for r in rm_body["rows"]}
        want = {"not_issued": "not_issued", "overdue": "overdue", "waiting": None, "to_review": "to_review", "to_check": None, "closed": "closed",
                "withdrawn": "closed", "staff": None, "critical": "critical_open", "new_today": "new_today"}
        for kind, reason in want.items():
            got = [(rows[n]["bucket"], (rows[n]["needs_reasons"] or [None])[0]) for n in cars[kind]]
            exp = ("closed", None) if reason == "closed" else ("waiting", None) if reason is None else ("needs_me", reason)
            check(f"server (rm1): the {len(cars[kind])} '{kind}' CARs are {exp}", all(g == exp for g in got), str(got[:3]))
        vet_body = server_view("vet1")
        vrows = {r["N2"]: r for r in vet_body["rows"]}
        check("server (vet1): the 6 Majors awaiting the check need the vet ('check_on_site'), nothing else of the 60 does",
              all(vrows[n]["needs_reasons"] == ["check_on_site"] for n in cars["to_check"])
              and not any(vrows[n]["needs_reasons"] for k, v in cars.items() if k != "to_check" for n in v))
        errs = Errors()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            # ================= the regional manager at 1280 =================
            m = errs.watch(b.new_context(**DESK).new_page(), "rm1 at 1280")
            m.set_default_timeout(20000)
            watch_outside(m)
            mgr_sign_in(m, "rm1")
            m.locator("[data-testid=cars-list]").wait_for()
            buttons_and_default(m, "rm1 1280", server_view("rm1"))
            first = m.locator('[data-testid^="car-row-"]').first
            fnum = first.get_attribute("data-testid").removeprefix("car-row-")
            check("rm1 1280: the FIRST CAR of the list is open", m.locator(f'[data-testid=car-open][data-car="{fnum}"]').count() == 1, fnum)
            check("rm1 1280: the list shows at most 12 lines, then 'Show more'", m.locator('[data-testid^="car-row-"]').count() <= 12
                  and (m.locator("[data-testid=cars-more]").count() == 1) == (rm_body["counts"]["needs_me"] > 12))
            # search: over all three lists
            m.fill("[data-testid=cars-search]", tag)
            note = m.inner_text("[data-testid=cars-search-note]")
            check("rm1 1280: searching the walk's tag finds all 60 CARs in the three lists", note.startswith("60 found in all three lists"), note)
            od = cars["overdue"][3]
            m.fill("[data-testid=cars-search]", f"P3C overdue 3 ({tag}")
            check("rm1 1280: searching words of the description finds the one CAR", m.locator('[data-testid^="car-row-"]').count() == 1)
            line = m.inner_text(f'[data-testid="car-row-{od}"]')
            check("rm1 1280: the line: level as a word, '! OVERDUE 2 days' in words, abattoir, area, number",
                  line.startswith("MINOR") and "! OVERDUE 2 days" in line and "Abattoir A (invented)" in line and "Chiller" in line and od in line, line)
            red = m.locator(f'[data-testid="car-row-{od}"] [data-testid=car-line-why]').evaluate("e => getComputedStyle(e).color")
            check("rm1 1280: the warning is red AND written with '!' (colour is never the only signal)", red == "rgb(176, 0, 32)" and "!" in line, red)
            m.fill("[data-testid=cars-search]", od)
            m.click(f'[data-testid="car-row-{od}"]')
            pane = m.locator(f'[data-testid=car-open][data-car="{od}"]')
            pane.wait_for()
            pt = pane.inner_text()
            check("rm1 1280: the open CAR shows the fields of the old table (N1 to N9, status, wording, comments)",
                  all(x in pt for x in ("(N1)", "(N3)", "(N4)", "(N5)", "(N6)", "(N7)", "(N8)", "(N9)", "Status", "What was found", f"P3C overdue 3 ({tag}")), pt[:300])
            have = {k: m.locator(f'[data-testid="car-{k}-{od}"]').count() for k in ("print", "correct", "review", "due", "withdraw")}
            check("rm1 1280: an overdue CAR (older than the correction window): Print, Review, New due date, Withdraw; NO Correct", have ==
                  {"print": 1, "correct": 0, "review": 1, "due": 1, "withdraw": 1}, str(have))
            nt = cars["new_today"][0]
            mgr_row(m, nt)
            hw = correction_window_hours()
            check(f"rm1 1280: the correction window the server sends is 72 hours (Louis 19 Nov 2026)", hw == 72, hw)
            check(f"rm1 1280: a CAR raised today (inside the window) offers 'Correct ({hw} hours)'",
                  m.locator(f'[data-testid="car-correct-{nt}"]').count() == 1 and m.inner_text(f'[data-testid="car-correct-{nt}"]') == f"Correct ({hw} hours)",
                  m.inner_text(f'[data-testid="car-correct-{nt}"]') if m.locator(f'[data-testid="car-correct-{nt}"]').count() else "")
            check("rm1 1280: its line says NEW TODAY", "NEW TODAY" in m.inner_text(f'[data-testid="car-row-{nt}"]'))
            check("the correction window of that CAR set as over (test only)", age([nt]))
            m.reload()
            m.wait_for_selector("[data-testid=who]")
            mgr_row(m, nt)
            check("rm1 1280: after the window the Correct button is gone; Withdraw is offered instead",
                  m.locator(f'[data-testid="car-correct-{nt}"]').count() == 0 and m.locator(f'[data-testid="car-withdraw-{nt}"]').count() == 1)
            code, body = WebSession("rm1").post(f"records/{today.rid}/cars/{car_of(today, nt)['nc_id']}/correct", {"description": "x (invented)", "reason": "late"})
            check("server: and the correct route refuses it (the button and the route agree)", (code, body.get("reason_code")) == (409, "correction_window_closed"), (code, body))
            # the abattoir dropdown (Louis, 19 Nov 2026): 'All my abattoirs' plus each abattoir of the viewer's scope; it narrows the counts
            m.fill("[data-testid=cars-search]", "")
            abs_ = server_view("rm1")["abattoirs"]
            opts = m.locator("[data-testid=cars-abattoir] option").all_inner_texts()
            check("rm1 1280: the dropdown offers 'All my abattoirs' and exactly the abattoirs of his province (never Abattoir C, province South)",
                  opts == [f"All my abattoirs ({len(abs_)})"] + [f"{a['name']} ({a['code']})" for a in abs_] and not any("INV-C" in o for o in opts)
                  and any("INV-A" in o for o in opts), str(opts))
            a_id = next(a["abattoir_id"] for a in abs_ if a["code"] == "INV-A")
            ca = WebSession("rm1").get(f"cars/register?abattoir_id={a_id}")[1]["counts"]
            m.select_option("[data-testid=cars-abattoir]", "INV-A")
            got = {b: int(m.get_attribute(f"[data-testid=cars-filter-{b}]", "data-count")) for b in ("needs_me", "waiting", "closed")}
            check("rm1 1280: choosing Abattoir A gives Abattoir A's counts (as the server counts them for that abattoir)", got == ca, (got, ca))
            check("rm1 1280: ... and every line is of Abattoir A", all("Abattoir A (invented)" in x for x in m.locator('[data-testid^="car-row-"]').all_inner_texts()))
            others = [a["code"] for a in abs_ if a["code"] != "INV-A"]
            if others:
                cb = WebSession("rm1").get(f"cars/register?abattoir_id={next(a['abattoir_id'] for a in abs_ if a['code'] == others[0])}")[1]["counts"]
                m.select_option("[data-testid=cars-abattoir]", others[0])
                got = {b: int(m.get_attribute(f"[data-testid=cars-filter-{b}]", "data-count")) for b in ("needs_me", "waiting", "closed")}
                check(f"rm1 1280: choosing {others[0]} gives its own counts", got == cb, (got, cb))
                m.fill("[data-testid=cars-search]", tag)
                check(f"rm1 1280: the search keeps to the abattoir chosen (none of the walk's CARs at {others[0]})",
                      m.inner_text("[data-testid=cars-search-note]").startswith("0 found"), m.inner_text("[data-testid=cars-search-note]"))
                m.fill("[data-testid=cars-search]", "")
            m.select_option("[data-testid=cars-abattoir]", "")
            # the other lists
            m.click("[data-testid=cars-filter-waiting]")
            check("rm1 1280: 'Waiting on others' pressed and its first CAR open", m.get_attribute("[data-testid=cars-filter-waiting]", "aria-pressed") == "true"
                  and m.locator("[data-testid=car-open]").get_attribute("data-car") == m.locator('[data-testid^="car-row-"]').first.get_attribute("data-testid").removeprefix("car-row-"))
            m.click("[data-testid=cars-filter-closed]")
            whys = [x.inner_text() for x in m.locator('[data-testid^="car-row-"] [data-testid=car-line-why]').all()[:5]]
            check("rm1 1280: 'Closed' lists closed or withdrawn CARs", bool(whys) and all(w.startswith(("closed", "withdrawn")) for w in whys), str(whys))
            labelled(m, "rm1 1280: the CAR register", root="[data-testid=cars-register]")
            named(m, "rm1 1280: the manager page")
            m.click("[data-testid=cars-filter-needs_me]")
            mm = m.evaluate(MEASURE)
            print(f"MEASURE rm1 1280: page {mm['page']} px, {mm['buttons']} buttons on the page, register {mm['regHeight']} px with {mm['regButtons']} buttons")
            check("rm1 1280: the register is short (under 2 500 px; the old table alone made Gert's page 10 802 px)", mm["regHeight"] < 2500, mm)
            check("rm1 1280: few buttons in the register (at most 25; the old table had 195)", mm["regButtons"] <= 25, mm)
            # outside FSA: the staff member's name stays hidden
            sn = cars["staff"][0]
            check("rm1 1280 (inside FSA): the regional manager sees the staff member's name", NAME1 in mgr_row(m, sn).inner_text())
            m.locator("[data-testid=cars-external]").check()
            m.locator('[data-testid=cars-list][data-for="external"]').wait_for()
            pane = mgr_row(m, sn)
            check("rm1 1280 (outside FSA): the open CAR says 'FSA staff', never the name",
                  pane.locator("[data-testid=car-recipient]").inner_text() == "FSA staff: FSA staff" and NAME1 not in pane.inner_text(),
                  pane.inner_text()[:600])
            reg = m.inner_text("[data-testid=cars-register]")
            check("rm1 1280 (outside FSA): the name is nowhere in the register on screen", NAME1 not in reg, reg[max(0, reg.find(NAME1) - 200):reg.find(NAME1) + 60])
            m.click(f'[data-testid="car-print-{sn}"]')
            m.wait_for_selector("[data-testid=car-print]")
            pr = m.inner_text("[data-testid=car-print]")
            check("rm1 1280 (outside FSA): the CAR print hides the name", NAME1 not in pr and "FSA staff: FSA staff" in pr, pr[:200])
            m.locator("[data-testid=cars-external]").uncheck()
            mgr_sign_out(m)

            # ================= the regional manager at 390 (a phone) =================
            ph = errs.watch(b.new_context(**{**PHONE, "viewport": {"width": 390, "height": 844}}).new_page(), "rm1 at 390")
            ph.set_default_timeout(20000)
            watch_outside(ph)
            mgr_sign_in(ph, "rm1")
            ph.locator("[data-testid=cars-list]").wait_for()
            buttons_and_default(ph, "rm1 390", server_view("rm1"))
            check("rm1 390: the list fills the screen, no CAR open beside it", ph.locator("[data-testid=car-open]").count() == 0)
            ph.select_option("[data-testid=cars-abattoir]", "INV-A")
            check("rm1 390: the abattoir dropdown works at phone width too", all("Abattoir A (invented)" in x for x in ph.locator('[data-testid^="car-row-"]').all_inner_texts())
                  and ph.locator("[data-testid=cars-abattoir]").bounding_box()["height"] >= 44)
            ph.select_option("[data-testid=cars-abattoir]", "")
            mm = ph.evaluate(MEASURE)
            print(f"MEASURE rm1 390 (list): page {mm['page']} px, {mm['buttons']} buttons on the page, register {mm['regHeight']} px with {mm['regButtons']} buttons")
            check("rm1 390: no sideways scroll", mm["scrollW"] <= mm["clientW"], mm)
            check("rm1 390: every register button at least 44 x 44 px", mm["small"] == [], str(mm["small"][:5]))
            check("rm1 390: the register is short (under 4 000 px; Gert's whole page was 21 742 px)", mm["regHeight"] < 4000, mm)
            first = ph.locator('[data-testid^="car-row-"]').first
            fnum = first.get_attribute("data-testid").removeprefix("car-row-")
            first.click()
            ph.locator(f'[data-testid=car-open][data-car="{fnum}"]').wait_for()
            check("rm1 390: tapping a CAR opens it full screen (the list is gone) with a big Back button",
                  ph.locator("[data-testid=cars-list]").count() == 0 and ph.locator("[data-testid=car-back]").is_visible())
            # second round (Fable P2-2): the CAR is IN VIEW (not the top of the office page) and Back has the focus
            ph.wait_for_timeout(300)
            vb = ph.locator("[data-testid=car-back]").bounding_box()
            check("rm1 390: after the tap the Back button is inside the screen (the register section came into view)",
                  vb is not None and 0 <= vb["y"] and vb["y"] + vb["height"] <= 844, vb)
            check("rm1 390: and Back has the keyboard focus", ph.evaluate("() => document.activeElement && document.activeElement.getAttribute('data-testid')") == "car-back")
            bb = ph.locator("[data-testid=car-back]").bounding_box()
            check("rm1 390: Back is big (at least 44 px high, at least half the width)", bb["height"] >= 44 and bb["width"] >= 150, bb)
            mm = ph.evaluate(MEASURE)
            print(f"MEASURE rm1 390 (one CAR): page {mm['page']} px, register {mm['regHeight']} px with {mm['regButtons']} buttons")
            check("rm1 390 (one CAR): every button at least 44 x 44 px, no sideways scroll", mm["small"] == [] and mm["scrollW"] <= mm["clientW"], mm)
            ph.click("[data-testid=car-back]")
            ph.locator("[data-testid=cars-list]").wait_for()
            check("rm1 390: Back returns to the list", ph.locator("[data-testid=car-open]").count() == 0)
            ph.wait_for_timeout(300)
            lb = ph.locator(f'[data-testid="car-row-{fnum}"]').bounding_box()
            check("rm1 390: after Back the line of that CAR is inside the screen and has the focus",
                  lb is not None and 0 <= lb["y"] and lb["y"] + lb["height"] <= 844
                  and ph.evaluate("() => document.activeElement && document.activeElement.getAttribute('data-testid')") == f"car-row-{fnum}", lb)
            labelled(ph, "rm1 390: the CAR register", root="[data-testid=cars-register]")
            mgr_sign_out(ph)

            # ================= the vet (vet1, abattoir A) =================
            v = errs.watch(b.new_context(**DESK).new_page(), "vet1 at 1280")
            v.set_default_timeout(20000)
            watch_outside(v)
            mgr_sign_in(v, "vet1")
            v.locator("[data-testid=cars-list]").wait_for()
            vb = server_view("vet1")
            buttons_and_default(v, "vet1 1280", vb)
            tc = cars["to_check"][0]
            pane = mgr_row(v, tc)
            have = {k: v.locator(f'[data-testid="car-{k}-{tc}"]').count() for k in ("print", "correct", "review", "due", "withdraw")}
            check("vet1 1280: a CAR to check on site: Print only (no manager button), and the line says CHECK ON SITE",
                  have == {"print": 1, "correct": 0, "review": 0, "due": 0, "withdraw": 0} and "CHECK ON SITE" in v.inner_text(f'[data-testid="car-row-{tc}"]'), str(have))
            check("vet1 1280: the open CAR points to 'CARs to check on site'", pane.locator("[data-testid=car-open-vet-hint]").count() == 1)
            od = cars["overdue"][0]
            mgr_row(v, od)
            lt = v.inner_text(f'[data-testid="car-row-{od}"]')
            check("vet1 1280 (second round, Fable P3-4): an overdue CAR says '! OVERDUE 2 days' on the line also for the vet", "! OVERDUE 2 days" in lt, lt)
            wf = cars["waiting"][0]
            mgr_row(v, wf)
            lt = v.inner_text(f'[data-testid="car-row-{wf}"]')
            check("vet1 1280 (second round, Fable P3-3): a flag that asks for attention is said on the line ('! date to be checked')",
                  "! date to be checked" in lt, lt)
            check("vet1 1280: the vet's own 'CARs to check on site' block is still there", v.locator("[data-testid=vet-cars]").count() == 1)
            check("vet1 1280: the staff member's name is not on the vet's page", NAME1 not in v.inner_text("main"))
            mm = v.evaluate(MEASURE)
            print(f"MEASURE vet1 1280: page {mm['page']} px, {mm['buttons']} buttons, register {mm['regHeight']} px with {mm['regButtons']} buttons")
            mgr_sign_out(v)
            v2 = errs.watch(b.new_context(**{**PHONE, "viewport": {"width": 390, "height": 844}}).new_page(), "vet1 at 390")
            v2.set_default_timeout(20000)
            watch_outside(v2)
            mgr_sign_in(v2, "vet1")
            v2.locator("[data-testid=cars-list]").wait_for()
            mm = v2.evaluate(MEASURE)
            print(f"MEASURE vet1 390: page {mm['page']} px, {mm['buttons']} buttons, register {mm['regHeight']} px with {mm['regButtons']} buttons")
            check("vet1 390: no sideways scroll, every register button at least 44 x 44 px", mm["scrollW"] <= mm["clientW"] and mm["small"] == [], mm)
            errs.check("every page of the walk")
            b.close()
    finish()


if __name__ == "__main__":
    main()
