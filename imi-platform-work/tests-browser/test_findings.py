"""Louis's answer 1 (13 Nov 2026) from both sides of the glass: an ante-mortem problem is a FINDING. The inspector's phone shows it
and still lets him record MAY with no reason; the regional manager's page shows it, flagged, as "not a stop".
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'"""
from harness import NX, PW, Phone, Servers, check, finish, watch_outside

PIN = "9753"


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        api = Phone()
        api.open_and_fill({"am.dead#1": {"answer": "yes"}, "am.water#1": {"answer": "no"}})
        st = api.state()
        check("the server records two findings and no failed item", [f["item_key"] for f in st["findings"]] == ["am.dead", "am.water"] and st["fails"] == [],
              (st["findings"], st["fails"]))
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
            fl = p.locator('[data-testid="am-findings"]')
            fl.wait_for()
            check("the phone shows the two findings", "Dead or dying in the pens: Yes" in fl.inner_text() and "Potable water: No" in fl.inner_text(), fl.inner_text())
            check("...and they are not in the 'Not in order' list", p.locator('[data-testid="pre-fails"]').count() == 0)
            check("MAY is not blocked and needs no reason", not p.locator('[data-testid="dec-may"]').is_disabled())
            p.click('[data-testid="dec-may"]')
            check("the record button is usable with the reasons box empty", not p.locator('[data-testid="dec-record"]').is_disabled())
            p.click('[data-testid="dec-record"]')
            p.locator('[data-testid="waiting"]', has_text="Nothing waiting").wait_for()
            check("MAY recorded on the phone", "Slaughter MAY commence" in p.inner_text('[data-testid="decision-now"]'))
            s2 = api.state()
            check("the server holds MAY with no reason", s2["morning_state"] == "decided_may" and s2["decision"]["reasons"] == "", (s2["morning_state"], s2["decision"]))

            m = b.new_page(viewport={"width": 1280, "height": 800})
            watch_outside(m)
            m.goto(f"http://127.0.0.1:{NX}/manager")
            m.fill("[data-testid=login-name]", "rm1")
            m.fill("[data-testid=login-password]", PW)
            m.click("[data-testid=login-go]")
            row = m.locator(f"[data-testid=row-{api.rid}]")
            row.wait_for()
            flag = row.locator("[data-testid=findings-flag]")
            flag.wait_for()
            check("the manager page shows the findings flagged on that morning", "FINDING (2)" in flag.inner_text() and "Dead or dying in the pens: Yes" in flag.inner_text()
                  and "Potable water: No" in flag.inner_text(), flag.inner_text())
            check("...and says it is not a stop", "inspector decides" in flag.inner_text())
            check("...while the morning shows 'Slaughter MAY commence'", "Slaughter MAY commence" in row.locator("[data-testid=state]").inner_text())
            check("no script errors", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
