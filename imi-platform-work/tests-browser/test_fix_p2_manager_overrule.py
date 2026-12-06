"""QA report of fix-codex-r2 (14 Nov 2026), defect 2: after the regional manager overruled an answer, the first inspector's phone kept the
old answer with no notice. Inspector 1 answers Soap = Yes (sent). Inspector 2, who had not seen it, sends Soap = No (held). The regional
manager applies the held change: the server holds No. Inspector 1's phone, after a refresh and after reopening the page, must show No and a
visible line saying the answer was changed on the server; "I have seen this" clears the line.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_fix_p2_manager_overrule.py"""
import datetime
import secrets
import uuid

from harness import NS, NX, SA, Phone, Servers, WebSession, check, finish, watch_outside
from test_codex_f4_server_picture import refresh, sign_in
from test_phone_page import PIN, has, tap, txt, type_in, wait_text


def chosen(p, tid):
    return "rgb(11, 83, 148)" in (p.locator(f'[data-testid="{tid}"]').first.get_attribute("style") or "")


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        a_api = Phone("insp1")
        now = datetime.datetime.now(SA)
        shift = "OV " + now.strftime("%H%M%S") + secrets.token_hex(2)
        rid = str(uuid.uuid5(NS, f"{a_api.ab['abattoir_id']}|{now.date().isoformat()}|{shift}"))
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            watch_outside(p)
            errs = []
            p.on("pageerror", lambda e: errs.append(str(e)))
            sign_in(p, "insp1")
            p.fill('[data-testid="shift"]', shift)
            tap(p, "ab-INV-A")
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            two = Phone("insp2")
            two.rid, two.shift, two.date = rid, shift, now.date().isoformat()
            before = two.state()["last_chain_seq"]             # inspector 2 has seen the day BEFORE inspector 1's answer
            tap(p, "part-morning")
            tap(p, "yn-pre.soap-yes")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(700)
            r = two.send("entry.set", {"item_key": "pre.soap", "slot": 1, "answer": "no"}, base=before)
            check("inspector 2's No is held (it did not see inspector 1's Yes)", r["outcome"] == "held", r)
            rm = WebSession("rm1")
            code, body = rm.get("manager/conflicts")
            mine = [c for c in body.get("conflicts", []) if c.get("item_key") == "pre.soap" and c["shift"] == shift]
            check("the regional manager sees the clash", code == 200 and len(mine) == 1, str(body)[:200])
            code, res = rm.post(f"manager/conflicts/{mine[0]['case_id']}/settle", {"outcome": "apply_held", "note": "browser test p2 (invented)"}) if mine else (0, {})
            check("the regional manager applies the held No", code == 200, (code, res))
            check("the server now holds No", two.state()["values"]["pre.soap#1"] == {"answer": "no"})

            refresh(p)
            p.wait_for_timeout(800)
            check("after a refresh inspector 1's phone shows No", chosen(p, "yn-pre.soap-no") and not chosen(p, "yn-pre.soap-yes"))
            check("a visible line says the answer was changed on the server", has(p, "server-changed") and "now" in txt(p, "server-changed-line"),
                  txt(p, "server-changed"))
            line = txt(p, "server-changed-line")
            check("the line names the question in plain words and both answers", "Soap" in line and "No" in line and "Yes" in line and "pre.soap" not in line, line)
            p.reload()
            p.wait_for_selector('[data-testid="pin-check"]')
            type_in(p, "pin1", PIN)
            tap(p, "pin-go")
            p.wait_for_selector('[data-testid="home"]')
            check("after reopening the page the line is still there", has(p, "server-changed"), txt(p, "status"))
            tap(p, "part-morning")
            check("after reopening the page the phone still shows No", chosen(p, "yn-pre.soap-no"))
            tap(p, "server-changed-seen")
            p.wait_for_timeout(500)
            check("'I have seen this' clears the line", not has(p, "server-changed"))
            check("no page errors", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
