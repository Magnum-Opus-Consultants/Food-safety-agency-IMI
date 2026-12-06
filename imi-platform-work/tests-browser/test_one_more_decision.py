"""Louis's answer 3 (13 Nov 2026) from both sides of the glass. The inspector closes the Morning (MAY) and asks for a correction; the
regional manager approves it on the manager page. The decision is then OUT OF DATE on a CLOSED Morning: the inspector's phone offers to
record the decision ONE more time and to sign again; the manager page says so at each step; nothing else on the Morning opens; a
second approved correction does not give a second "one more time".
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'"""
import re

from harness import NX, PW, Phone, Servers, check, close_day, finish, watch_outside

PIN = "9753"


def sign(p, pad_test_id="sig-pad"):
    p.locator(f'[data-testid="{pad_test_id}"]').scroll_into_view_if_needed()
    box = p.locator(f'[data-testid="{pad_test_id}"]').bounding_box()
    p.mouse.move(box["x"] + 20, box["y"] + 40)
    p.mouse.down()
    for i in range(1, 12):
        p.mouse.move(box["x"] + 20 + i * 20, box["y"] + 40 + (i % 3) * 25)
    p.mouse.up()


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        api = Phone()
        api.open_and_fill()
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            watch_outside(p)
            errs = []
            p.on("pageerror", lambda e: errs.append(str(e)))
            p.goto(f"http://127.0.0.1:{NX}/phone")
            p.fill('[data-testid="ph-login"]', "insp1")
            p.fill('[data-testid="ph-password"]', PW)
            p.click('[data-testid="ph-login-go"]')
            p.fill('[data-testid="pin1"]', PIN)
            p.fill('[data-testid="pin2"]', PIN)
            p.click('[data-testid="pin-go"]')
            p.fill('[data-testid="shift"]', api.shift)
            p.click('[data-testid="open-go"]')
            p.locator('[data-testid="received"]').wait_for()
            p.click('[data-testid="part-morning"]')
            p.click('[data-testid="msec-result"]')
            p.locator('[data-testid="complete"]').wait_for()
            p.click('[data-testid="dec-may"]')
            p.click('[data-testid="dec-record"]')
            p.locator('[data-testid="waiting"]', has_text="Nothing waiting").wait_for()
            close_day(p)             # 29 Nov 2026: the day is signed and closed in End of day; then the (closed) Morning opens
            p.locator('[data-testid="waiting"]', has_text="Nothing waiting").wait_for()
            check("closed: the phone offers no 'one more decision' while nothing is out of date", p.locator('[data-testid="redec-card"]').count() == 0)
            st = api.state()
            check("server: closed, nothing allowed yet", st["closed"] and not st["redecision_allowed"] and not st["resign_due"], st)
            r = api.send("decision.record", {"verdict": "may", "reasons": ""})
            check("a decision before any approved correction is refused: record_closed", r.get("reason_code") == "record_closed", r)

            p.select_option('[data-testid="corr-item"]', "pre.ster#2")
            p.fill('[data-testid="corr-number"]', "2")
            p.fill('[data-testid="corr-value"]', "84")
            p.fill('[data-testid="corr-reason"]', "Typed 83, the thermometer showed 84 (invented)")
            p.click('[data-testid="corr-send"]')
            p.locator('[data-testid="waiting"]', has_text="Nothing waiting").wait_for()

            m = b.new_page(viewport={"width": 1280, "height": 800})
            watch_outside(m)
            m.goto(f"http://127.0.0.1:{NX}/manager")
            m.fill("[data-testid=login-name]", "rm1")
            m.fill("[data-testid=login-password]", PW)
            m.click("[data-testid=login-go]")
            item = m.locator("[data-testid^=corr-]", has_text=api.shift).first
            item.wait_for()
            req = item.get_attribute("data-testid").removeprefix("corr-")
            m.click(f"[data-testid=corr-approve-{req}]")
            m.locator("[data-testid=note]", has_text="approved").wait_for()
            row = m.locator(f"[data-testid=row-{api.rid}]")
            row.locator("[data-testid=redecision-note]", has_text="ONE more time").wait_for()
            check("manager page: closed, OUT OF DATE, and says the inspector may decide ONE more time and sign again",
                  "Closed" in row.inner_text() and "OUT OF DATE" in row.inner_text() and "ONE more time and sign again" in row.inner_text(), row.inner_text())

            p.reload()
            p.fill('[data-testid="pin1"]', PIN)
            p.click('[data-testid="pin-go"]')
            p.click('[data-testid="part-morning"]')
            card = p.locator('[data-testid="redec-card"]')
            card.wait_for()
            check("phone: the closed Morning offers the decision ONE more time", "ONE more time" in card.inner_text(), card.inner_text())
            check("phone: no other edit screen opens (no questions, no old decision form, no close button)",
                  p.locator('[data-testid="preop"]').count() == 0 and p.locator('[data-testid="dec-record"]').count() == 0
                  and p.locator('[data-testid="close-go"]').count() == 0)
            p.click('[data-testid="redec-may"]')
            p.click('[data-testid="redec-record"]')
            p.locator('[data-testid="waiting"]', has_text="Nothing waiting").wait_for()
            st = api.state()
            check("server: the decision was recorded again (number 2), the facts are current, the Morning is still closed",
                  st["decision"]["decision_seq"] == 2 and not st["out_of_date"] and st["closed"] and st["redecision_used"] and st["resign_due"],
                  (st["decision"]["decision_seq"], st["out_of_date"], st["redecision_used"], st["resign_due"]))
            check("phone: the one-more-decision card is gone and the page asks for the signature again", p.locator('[data-testid="redec-card"]').count() == 0
                  and p.locator('[data-testid="resign-card"]').count() == 1)
            check("the new signature waits for a stroke", p.locator('[data-testid="resign-go"]').is_disabled())
            sign(p)
            p.click('[data-testid="resign-go"]')
            p.locator('[data-testid="resigned-line"]').wait_for()
            p.locator('[data-testid="waiting"]', has_text="Nothing waiting").wait_for()
            st = api.state()
            check("server: signed again, nothing left to do", st["resigned_at"] is not None and not st["resign_due"] and st["closed"], st.get("resigned_at"))
            # Codex r2 D (14 Nov 2026): a STOP is never refused, also not here (Django: test_codex_r2_d_stop_always_flows_in); a third MAY is.
            r = api.send("decision.record", {"verdict": "may", "reasons": "x (test)", "phone_facts_hash": st["facts_hash"]})
            check("a third decision (a MAY) is refused: record_closed", r.get("reason_code") == "record_closed", r)

            m.reload()
            row = m.locator(f"[data-testid=row-{api.rid}]")
            row.locator("[data-testid=redecision-note]", has_text="signed again").wait_for()
            check("manager page: 'Decision recorded again and signed again'", "signed again" in row.inner_text() and "OUT OF DATE" not in row.inner_text(), row.inner_text())
            m.click(f"[data-testid=ledger-{api.rid}]")
            m.wait_for_selector("[data-testid=history]")
            lines = m.locator("[data-testid=ledger-line]").all_inner_texts()
            check("the ledger shows both decisions and both signatures", sum(bool(re.match(r"^\d\d:\d\d decision \d", t)) for t in lines) == 2 and any("signed again" in t for t in lines), lines)
            check("the chain still fits", m.inner_text("[data-testid=chain-check]") == "Chain checked: every line fits.")

            # a second correction, approved afterwards, does NOT give a second one-more-decision
            q = api.send("correction.request", {"item_key": "pre.ster", "slot": 2, "proposed": {"number": "2", "value": "85"}, "reason": "again (invented)"})
            check("a second correction can still be requested and approved", q["outcome"] == "accepted", q)
            m.reload()
            item = m.locator("[data-testid^=corr-]", has_text=api.shift).first
            item.wait_for()
            m.click(f"[data-testid=corr-approve-{item.get_attribute('data-testid').removeprefix('corr-')}]")
            m.locator("[data-testid=note]", has_text="approved").wait_for()
            row = m.locator(f"[data-testid=row-{api.rid}]")
            row.locator("[data-testid=redecision-note]", has_text="already used").wait_for()
            check("manager page: out of date, 'the one more decision is already used'", "already used" in row.inner_text(), row.inner_text())
            st = api.state()
            check("server: out of date, no further decision allowed", st["out_of_date"] and not st["redecision_allowed"], (st["out_of_date"], st["redecision_allowed"]))
            r = api.send("decision.record", {"verdict": "may", "reasons": ""})
            check("...and a decision is refused: record_closed", r.get("reason_code") == "record_closed", r)
            check("no script errors", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
