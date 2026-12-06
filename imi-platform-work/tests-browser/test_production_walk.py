"""PRODUCTION from the inspector's side of the glass (build spec 29 Nov 2026): the web inspector page at phone width (360 x 800, touch, South
African time) against the REAL server, the whole Production part as Louis's design has it: Counts (head counts, a whole-carcass condemnation,
"No offal condemned today", the medium tier's checks), "Production complete" listing the open issues first, Stun and bleed (a typed sample
over the limit with its "Raise non-conformance" pre-filled, a bleeding time below the minimum), Detained / disease (a detained carcass and the
vet's decision through the existing vet.marked), then "Production complete" and the day screen's "Done". No Morning decision is recorded:
Production is accepted with the warning (R14), which the screen shows. Invented data only.

Needs the server's Production endpoints (GET production/definition, set-up with tier and lines, entry.set {"item_key","slot","data"}).
Ends on End of day (summary with the production totals; no decision, so it cannot be submitted).
Written 29 Nov 2026 together with the phone page; run it on the Mac once the server side is in (not yet in scripts/run-all-tests.sh).
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_production_walk.py"""
import datetime
import secrets
import uuid

from harness import NS, NX, PW, SA, Phone, Servers, check, django, finish, watch_outside

PIN = "2468"


def tap(p, tid):
    p.locator(f'[data-testid="{tid}"]').first.click()
    p.wait_for_timeout(60)


def type_in(p, tid, v):
    loc = p.locator(f'[data-testid="{tid}"]')
    loc.fill(v)
    loc.press("Tab")
    p.wait_for_timeout(60)


def txt(p, tid):
    loc = p.locator(f'[data-testid="{tid}"]')
    return loc.first.inner_text() if loc.count() else ""


def has(p, tid):
    return p.locator(f'[data-testid="{tid}"]').count() > 0


def sent(p):
    p.locator('[data-testid="waiting"]', has_text="Nothing waiting").first.wait_for(timeout=20000)
    p.wait_for_timeout(600)


def small_targets(p):
    return p.evaluate("""() => { const out = []; document.querySelectorAll('main button, main input, main textarea').forEach(el => {
        const b = el.getBoundingClientRect(); if (b.width === 0 && b.height === 0) return;
        if (b.height < 43.5 || b.width < 43.5) out.push((el.dataset.testid || el.tagName) + ' ' + Math.round(b.width) + 'x' + Math.round(b.height)); });
        return out; }""")


def no_sideways(p):
    return p.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        api = Phone()                  # read-only use: what the SERVER holds at the end
        shift = "PR " + datetime.datetime.now(SA).strftime("%H%M%S") + secrets.token_hex(2)
        date = datetime.datetime.now(SA).date().isoformat()
        rid = str(uuid.uuid5(NS, f"{api.ab['abattoir_id']}|{date}|{shift}"))
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(15000)
            watch_outside(p)
            errs = []
            p.on("pageerror", lambda e: errs.append(str(e)))
            p.goto(f"http://127.0.0.1:{NX}/phone")
            p.wait_for_selector('[data-testid="phone-signin"]')
            type_in(p, "ph-login", "insp1")
            type_in(p, "ph-password", PW)
            tap(p, "ph-login-go")
            p.wait_for_selector('[data-testid="pin-set"]')
            type_in(p, "pin1", PIN)
            type_in(p, "pin2", PIN)
            tap(p, "pin-go")
            p.wait_for_selector('[data-testid="open-day"]')
            p.fill('[data-testid="shift"]', shift)
            tap(p, "ab-INV-A")
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            sent(p)
            check("home: Production not started, no decision yet (a warning)", txt(p, "part-production-state").startswith("No decision yet"), txt(p, "part-production-state"))

            # ---- Counts (INV-A: medium tier, Line 1 with Cattle and Sheep)
            tap(p, "part-production")
            p.wait_for_selector('[data-testid="production"]')
            check("the production definition reached the phone (the counts show)", has(p, "head-Cattle") and has(p, "head-Sheep"), txt(p, "production")[:300])
            check("no decision: the warning, not a block", has(p, "prod-nodecision") and not p.locator('[data-testid="head-Cattle"]').is_disabled())
            check("the unit hints", "Cattle (1 = 1 unit)" in txt(p, "slaughtered") and "Sheep (6 = 1 unit)" in txt(p, "slaughtered"), txt(p, "slaughtered"))
            check("the medium tier's checks", "Checks · twice a shift" in txt(p, "checks"), txt(p, "checks")[:120])
            type_in(p, "head-Cattle", "12")
            type_in(p, "head-Sheep", "6")
            p.fill('[data-testid="carc-cond-search"]', "cyst")
            tap(p, "carc-cond-pick-Cysticercosis")
            p.fill('[data-testid="carc-n"]', "2")
            tap(p, "carc-add")
            tap(p, "no-off")
            check("the live line", "18 head = 13 units · carcasses condemned 2" in txt(p, "live"), txt(p, "live"))
            sent(p)
            tap(p, "prod-done")
            check("Production complete lists the open issues first (the checks)", "Line 1: answer the checks that are due." in txt(p, "issues"), txt(p, "issues"))
            for c in ("ster1", "bone1", "ster2", "bone2"):
                tap(p, f"check-{c}-yes")

            # ---- Stun and bleed
            tap(p, "psec-sb")
            p.fill('[data-testid="sb-typed"]', "61")
            check("61 s is over the limit of 60 s", "OVER the limit of 60 s" in txt(p, "sb-typed-res"), txt(p, "sb-typed-res"))
            tap(p, "sb-add")
            p.fill('[data-testid="bleed-typed"]', "7,5")
            tap(p, "bleed-add")
            sent(p)
            check("the flags in red", has(p, "sb-over") and has(p, "bleed-flag"))
            tap(p, "sb-nc-0")
            p.wait_for_selector('[data-testid="nc"]')
            check("Raise non-conformance pre-filled as the design", p.locator('[data-testid="nc-desc"]').input_value().startswith("Stun-to-bleed 61,00 s on Cattle, limit 60 s"))
            tap(p, "nc-back")
            p.wait_for_selector('[data-testid="production"]')

            # ---- Detained / disease: the vet's decision through vet.marked
            tap(p, "psec-det")
            p.fill('[data-testid="det-no"]', "112")
            p.fill('[data-testid="det-reason"]', "lesions in the liver (browser test, invented)")
            tap(p, "det-add")
            sent(p)
            check("the detained carcass waits for the vet", "1 open" in txt(p, "det-open") and "Waiting for the vet" in txt(p, "det-status"))
            tap(p, "detdec-1-Passed")
            p.locator('[data-testid^="det-vet-1-"]').first.click()
            tap(p, "det-paper-1-yes")
            tap(p, "det-record-1")
            sent(p)
            p.wait_for_timeout(800)
            check("the vet's decision shows on the list", "Passed" in txt(p, "det-decided"), txt(p, "det-list"))
            check("touch targets are at least 44 px", small_targets(p) == [], str(small_targets(p)[:4]))
            check("no sideways scroll", no_sideways(p))

            # ---- complete
            tap(p, "prod-done")
            p.wait_for_selector('[data-testid="home"]')
            sent(p)
            check("home: Production Done with its time", txt(p, "part-production-state").startswith("Done: completed at"), txt(p, "part-production-state"))
            # END OF DAY (29 Nov 2026): the summary shows the production totals; with no Morning decision the day cannot be submitted yet
            tap(p, "part-eod")
            p.wait_for_selector('[data-testid="eod-summary"]')
            check("End of day: the production totals in the summary", "Line 1 (Schedule 8)" in txt(p, "eod-summary") and "18 head = 13 units" in txt(p, "eod-summary"), txt(p, "eod-summary")[:400])
            check("End of day: the app's blocker, no signature yet", "Record the decision first." in txt(p, "eod-blocked") and not has(p, "sig-pad"), txt(p, "eod-blocked"))
            check("End of day: touch targets and no sideways scroll", small_targets(p) == [] and no_sideways(p), str(small_targets(p)[:4]))
            tap(p, "back-home")
            check("no script errors", errs == [], str(errs[:2]))
            b.close()

        # ---- what the SERVER holds
        api.rid = rid
        st = api.state()
        dets = st.get("vet_detentions", [])
        check("server: the vet's decision on the detained carcass (vet.marked, entered by the inspector for the vet)",
              len(dets) == 1 and dets[0]["current"] and dets[0]["current"]["outcome"] == "passed" and dets[0]["current"]["mode"] == "inspector_for_vet", str(dets)[:300])
        r = django("shell", "-c", f"from ledger.models import Entry; print('N=' + str(Entry.objects.filter(record_id='{rid}', part='production').count()))")
        check("server: the Production rows were recorded", "N=" in r.stdout and int(r.stdout.split("N=")[1].split()[0]) >= 10, r.stdout)
    finish()


if __name__ == "__main__":
    main()
