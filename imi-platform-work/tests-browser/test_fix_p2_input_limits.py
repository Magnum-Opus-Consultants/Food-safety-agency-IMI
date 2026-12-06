"""QA report of fix-codex-r2 (14 Nov 2026), defect 6: answers the server refused (a sterilizer number over 20 characters with reading 84, a
lot name of 41 characters, an "Other" disease name over 100 characters) stayed on the phone as recorded: "OK: 84 °C", a complete lot, a red
disease line saying "The server alerts the regional managers", while the server held an empty row, a lot with no numbers, and the old
disease. The only sign was "entry.set: The phone sent something the server could not read" at the top.
Now the boxes take at most the server's limits and say so (what the server then holds is what the phone shows), and an answer the server
does refuse is marked NOT ACCEPTED where it stands, in plain words, never "OK"; a new good answer takes the mark away. For the refusal the
walk lengthens one number on its way to the server (as an older phone without the box limit would send it).
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_fix_p2_input_limits.py"""
import json

from harness import Phone, Servers, check, finish, watch_outside
from test_codex_f4_server_picture import sign_in
from test_codex_r2_stop_and_waiting_may import on_shift
from test_phone_page import has, tap, txt, type_in, wait_text


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        api = Phone("insp1")
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            watch_outside(p)
            errs = []
            p.on("pageerror", lambda e: errs.append(str(e)))
            sign_in(p, "insp1")
            p.fill('[data-testid="shift"]', api.shift)
            tap(p, "ab-INV-A")
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            on_shift(api, api.shift)
            tap(p, "part-morning")

            # sterilizer number: 25 characters typed, 20 kept
            type_in(p, "pre.ster-no-1", "STERILIZER-NUMBER-0123456")
            check("the sterilizer number box keeps 20 characters", len(p.input_value('[data-testid="pre.ster-no-1"]')) == 20, p.input_value('[data-testid="pre.ster-no-1"]'))
            check("and says so in plain words", "at most 20 characters" in txt(p, "pre.ster-no-1-cut"), txt(p, "pre.ster-no-1-cut"))
            type_in(p, "pre.ster-t-1", "84")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(700)
            sv = api.state()["values"].get("pre.ster#1") or {}
            check("the server holds the number and the reading the phone shows", sv.get("number") == "STERILIZER-NUMBER-01" and sv.get("value") in ("84", "84.0", "84.00"), sv)
            check("the phone says OK for it", "OK" in txt(p, "pre.ster-res-1"), txt(p, "pre.ster-res-1"))

            # a refusal by the server is marked on the answer itself, never "OK"
            def lengthen(route):
                req = route.request
                if req.method == "POST" and req.post_data:
                    body = json.loads(req.post_data)
                    for m in body.get("messages", []):
                        pl = m.get("payload") or {}
                        if m.get("type") == "entry.set" and pl.get("item_key") == "pre.ster" and pl.get("slot") == 2:
                            pl["number"] = "N" * 25
                    route.continue_(post_data=json.dumps(body))
                else:
                    route.continue_()
            p.route("**/api/v1/sync", lengthen)
            type_in(p, "pre.ster-no-2", "2")
            type_in(p, "pre.ster-t-2", "84")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(800)
            p.unroute("**/api/v1/sync")
            check("the refused reading row says NOT ACCEPTED", has(p, "refused-pre.ster#2") and "NOT ACCEPTED" in txt(p, "refused-pre.ster#2"), txt(p, "preop")[:200])
            check("the refused reading row does not say OK", "OK" not in txt(p, "pre.ster-res-2"), txt(p, "pre.ster-res-2"))
            needs = txt(p, "needs")
            check("the 'Not accepted' box uses plain words (no computer words)", "entry.set" not in needs and "could not read" not in needs and "Sterilizer" in needs, needs)
            type_in(p, "pre.ster-no-2", "22")                     # a new good answer
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(800)
            check("a new good answer takes the NOT ACCEPTED mark away", not has(p, "refused-pre.ster#2"))
            check("and the server holds it", (api.state()["values"].get("pre.ster#2") or {}).get("number") == "22")

            # lot name: 45 characters typed, 40 kept
            tap(p, "msec-am")
            type_in(p, "lot-lot-1", "Lot of forty-five characters for the walk 123")
            check("the lot name box keeps 40 characters", len(p.input_value('[data-testid="lot-lot-1"]')) == 40, p.input_value('[data-testid="lot-lot-1"]'))
            type_in(p, "lot-insp-1", "12")
            type_in(p, "lot-fit-1", "12")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(700)
            lot = api.state()["values"].get("am.lot#1") or {}
            check("the server holds the lot with its name and numbers", len(lot.get("lot", "")) == 40 and lot.get("insp") == "12", lot)

            # disease: 120 characters typed, 100 kept
            tap(p, "notif-suspected")
            p.fill('[data-testid="disease-other"]', "D" * 120)
            check("the disease box keeps 100 characters", len(p.input_value('[data-testid="disease-other"]')) == 100)
            check("and says so", "at most 100 characters" in txt(p, "disease-other-cut"), txt(p, "disease-other-cut"))
            tap(p, "disease-other-go")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(700)
            nv = api.state()["values"].get("am.notifiable#1") or {}
            check("the server holds the suspected disease with the name the phone shows", nv.get("status") == "suspected" and nv.get("disease") == "D" * 100, nv)
            check("no page errors", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
