"""Item 14 from both sides of the glass: the inspector closes the Morning with a finger signature and asks for a
correction; the regional manager approves it on the manager page; the inspector sees the notification line.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'"""
from harness import NX, PW, Phone, Servers, check, close_day, finish, watch_outside

PIN = "9753"


def phone_sign_in(p):
    p.goto(f"http://127.0.0.1:{NX}/phone")
    p.fill('[data-testid="ph-login"]', "insp1")
    p.fill('[data-testid="ph-password"]', PW)
    p.click('[data-testid="ph-login-go"]')
    p.fill('[data-testid="pin1"]', PIN)
    p.fill('[data-testid="pin2"]', PIN)
    p.click('[data-testid="pin-go"]')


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
            phone_sign_in(p)
            p.fill('[data-testid="shift"]', api.shift)
            p.click('[data-testid="open-go"]')
            p.locator('[data-testid="received"]').wait_for()
            p.click('[data-testid="part-morning"]')
            p.click('[data-testid="msec-result"]')
            p.locator('[data-testid="complete"]').wait_for()
            check("the phone joined the day and took the answers already on the server", p.locator('[data-testid="complete"]').count() == 1)
            p.click('[data-testid="dec-may"]')
            p.click('[data-testid="dec-record"]')
            p.locator('[data-testid="waiting"]', has_text="Nothing waiting").wait_for()
            check("MAY recorded and received", "Slaughter MAY commence" in p.inner_text('[data-testid="decision-now"]'))
            # 29 Nov 2026: the Morning ends with the decision; the day is signed and closed in END OF DAY (the same signed morning.close)
            check("the Morning has no close any more", p.locator('[data-testid="close-card"]').count() == 0)
            p.click('[data-testid="back-home"]')
            p.click('[data-testid="part-eod"]')
            p.locator('[data-testid="close-card"]').wait_for()
            check("the close button waits for a signature", p.locator('[data-testid="close-go"]').is_disabled())
            p.click('[data-testid="back-home"]')
            close_day(p)
            p.locator('[data-testid="waiting"]', has_text="Nothing waiting").wait_for()
            check("the day is closed on the phone", "This day is submitted" in p.inner_text('[data-testid="closed-line"]'))
            st = api.state()
            check("...and on the server, signature stored", st["closed"] is True and st["morning_state"] == "decided_may", (st.get("closed"), st.get("morning_state")))
            check("no edit screens after the close", p.locator('[data-testid="preop"]').count() == 0 and p.locator('[data-testid="dec-record"]').count() == 0)
            p.select_option('[data-testid="corr-item"]', "pre.ster#2")
            p.fill('[data-testid="corr-number"]', "2")
            p.fill('[data-testid="corr-value"]', "84")
            check("a correction needs a reason", p.locator('[data-testid="corr-send"]').is_disabled())
            p.fill('[data-testid="corr-reason"]', "Typed 83, the thermometer showed 84 (invented)")
            p.click('[data-testid="corr-send"]')
            p.locator('[data-testid="waiting"]', has_text="Nothing waiting").wait_for()
            check("the request is sent once", p.locator('[data-testid="corr-sent"]').count() == 1 and p.locator('[data-testid="corr-send"]').is_disabled())
            check("the server holds one open correction", api.state()["corrections_open"] == 1)

            m = b.new_page(viewport={"width": 1280, "height": 800})
            watch_outside(m)
            m.goto(f"http://127.0.0.1:{NX}/manager")
            m.fill("[data-testid=login-name]", "rm1")
            m.fill("[data-testid=login-password]", PW)
            m.click("[data-testid=login-go]")
            item = m.locator("[data-testid^=corr-]", has_text=api.shift).first
            item.wait_for()
            check("the regional manager sees the request: now 83, asked 84, why and who",
                  "No. 2, 83 °C" in item.inner_text() and "No. 2, 84 °C" in item.inner_text() and "Sterilizer reading 2" in item.inner_text() and "Inspector Test 1" in item.inner_text(), item.inner_text())
            rid = item.get_attribute("data-testid").removeprefix("corr-")
            m.click(f"[data-testid=corr-approve-{rid}]")
            m.locator("[data-testid=note]", has_text="approved").wait_for()
            st = api.state()
            check("approved: the record now says 84", st["values"]["pre.ster#2"] == {"number": "2", "value": "84"}, st["values"].get("pre.ster#2"))
            check("R12: the decision covered 83, so it is out of date until recorded again", st["out_of_date"] is True)
            m.click(f"[data-testid=ledger-{api.rid}]")
            m.wait_for_selector("[data-testid=history]")
            check("the history shows the old and the new value", "Sterilizer reading 2: No. 2, 83 °C to No. 2, 84 °C" in m.inner_text("[data-testid=history]"), m.inner_text("[data-testid=history]"))
            check("the chain still fits", m.inner_text("[data-testid=chain-check]") == "Chain checked: every line fits.")

            p.reload()
            p.fill('[data-testid="pin1"]', PIN)
            p.click('[data-testid="pin-go"]')
            p.locator('[data-testid="notif-line"]').first.wait_for()
            check("the inspector sees the notification line", "approved" in p.inner_text('[data-testid="notif-line"]'))
            check("no script errors", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
