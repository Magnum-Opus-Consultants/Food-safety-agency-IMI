"""Codex round 1, finding 5 (13 Nov 2026), from the inspector's side of the glass: "first change wins" must not be skipped because
of a refresh.

Inspector A shows floor-clean = Yes (A's own answer, ledger number n). Inspector B (another phone, who HAS seen A's answer) records No
at n+1. A answers something unrelated; the refresh that follows used to move A's "seen up to" number past B's No although A's screen
still showed Yes. A taps Yes again: the answer named the newer number, so the server APPLIED it and B's No was silently
superseded. Now A's tap still names the number of the answer A was shown (n): the server HOLDS it for the regional manager, B's No
stands, and the manager sees the conflict.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_codex_f5_seen_sequence.py"""
import datetime
import secrets
import uuid

from harness import NS, NX, PW, SA, Phone, Servers, WebSession, check, finish, watch_outside
from test_phone_page import PIN, has, tap, txt, type_in, wait_text


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        a_api = Phone("insp1")
        now = datetime.datetime.now(SA)
        shift = "F5 " + now.strftime("%H%M%S") + secrets.token_hex(2)
        rid = str(uuid.uuid5(NS, f"{a_api.ab['abattoir_id']}|{now.date().isoformat()}|{shift}"))
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(20000)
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
            wait_text(p, "waiting", "Nothing waiting")
            tap(p, "part-morning")
            tap(p, "yn-pre.floor-yes")
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(700)

            # B has seen A's answer and records No on top of it
            two = Phone("insp2")
            two.rid, two.shift, two.date = rid, shift, now.date().isoformat()
            seen_by_b = two.state()["last_chain_seq"]
            r = two.send("entry.set", {"item_key": "pre.floor", "slot": 1, "answer": "no"}, base=seen_by_b)
            check("B's No is accepted (B had seen A's answer)", r["outcome"] == "accepted", r)

            # Fix p2 (QA defect 2, 14 Nov 2026): a refresh now SHOWS B's newer, different answer with a note, so the "unrelated answer"
            # step of this walk would show B's No to A. The protection this walk is about is kept and tested directly: A, who has NOT seen
            # B's No (no refresh since), taps Yes again; the tap names the number A was shown (n) and is held for the regional manager.
            yes_btn = p.locator('[data-testid="yn-pre.floor-yes"]').first
            check("A's screen still shows Yes for the floor (A has not been shown B's No yet)", "rgb(11, 83, 148)" in (yes_btn.get_attribute("style") or ""))
            tap(p, "yn-pre.floor-yes")                        # A taps Yes again
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(900)
            st = two.state()
            check("B's No STANDS on the server (first change wins)", st["values"]["pre.floor#1"] == {"answer": "no"}, st["values"].get("pre.floor#1"))
            check("A's second Yes is held for the regional manager", st.get("held_count") == 1, st.get("held_count"))
            rm = WebSession("rm1")
            code, body = rm.get("manager/conflicts")
            mine = [c for c in body.get("conflicts", []) if c.get("item_key") == "pre.floor" and c["shift"] == shift]
            check("the regional manager sees the conflict (A's Yes against B's No)", code == 200 and len(mine) == 1, str(body)[:200])
            check("the phone tells A a change is waiting for the regional manager", "Waiting for the regional manager" in txt(p, "held"), txt(p, "held"))
            # leave the shared development database as found: the regional manager settles it (keeps B's No)
            code, res = rm.post(f"manager/conflicts/{mine[0]['case_id']}/settle", {"outcome": "keep_current", "note": "walk finished (invented)"}) if mine else (0, {})
            check("the walk's own conflict is settled again (keep the current value)", code == 200, (code, res))
            tap(p, "yn-pre.soap-yes")                          # an unrelated answer: the refresh after it shows what the server holds
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(900)
            no_btn = p.locator('[data-testid="yn-pre.floor-no"]').first
            check("after the clash is settled, A's screen shows B's No (QA defect 2)", "rgb(11, 83, 148)" in (no_btn.get_attribute("style") or ""))
            check("and says the floor answer was changed on the server", "Slaughter floor" in txt(p, "server-changed"), txt(p, "server-changed"))
            check("no script errors on the phone page", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
