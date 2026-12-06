"""Codex round 1, finding 6 (13 Nov 2026), from the inspector's side of the glass: a local change and its outbox message are saved
TOGETHER or not at all.

The page "dies" in the middle of saving: the test makes the browser abort the SECOND write of a save (as a crash or a closed page
would). With two separate saves (the old code) the first one stays: an answer is on the phone with nothing waiting to send it, so it
never reaches the server; a day is on the phone without its day.open message; and when the server REFUSES a message, the outbox
forgets it while the refused decision still shows as done. With one save, either both are there or neither.
No signal is simulated for the first two walks (the sync call is cut), so nothing reaches the server behind the test's back.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_codex_f6_atomic_store.py"""
import datetime
import secrets
import uuid

from harness import NS, NX, PW, SA, Phone, Servers, call, check, finish, watch_outside
from test_phone_page import PIN, has, tap, txt, type_in, wait_text

# From now on (when __crash is set) the first write of a save goes through and the second one aborts its transaction. With
# __armOnSync set, the crash starts the moment the answer of a sync call has arrived (the phone is about to record what the server said).
CRASH = """(() => { const real = IDBObjectStore.prototype.put; window.__crash = false; window.__puts = 0; window.__armOnSync = false;
  IDBObjectStore.prototype.put = function (value, key) {
    if (window.__crash && this.transaction.mode === 'readwrite') {
      window.__puts += 1;
      if (window.__puts === 2) { try { this.transaction.abort(); } catch (e) {} throw new DOMException('crashed', 'AbortError'); }
    }
    return real.call(this, value, key);
  };
  const realFetch = window.fetch.bind(window);
  window.fetch = (url, opts) => realFetch(url, opts).then((r) => { if (window.__armOnSync && String(url).includes('/api/v1/sync')) { window.__armOnSync = false; window.__crash = true; window.__puts = 0; } return r; });
})()"""


def idb_get(p, key):
    return p.evaluate("""(k) => new Promise(r => { const q = indexedDB.open('imi-phone'); q.onsuccess = () => {
        const t = q.result.transaction('kv').objectStore('kv').get(k); t.onsuccess = () => r(t.result === undefined ? null : t.result); }; })""", key)


def days_of(p, login="insp1"):
    return (idb_get(p, "daysBy") or {}).get(login, {})


def outbox_items(p):
    return (idb_get(p, "outbox") or {"items": []}).get("items", [])


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        api = Phone("insp1")
        now = datetime.datetime.now(SA)
        shift = "F6 " + now.strftime("%H%M%S") + secrets.token_hex(2)
        rid = str(uuid.uuid5(NS, f"{api.ab['abattoir_id']}|{now.date().isoformat()}|{shift}"))
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg", locale="en-ZA")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            p.add_init_script(CRASH)
            watch_outside(p)

            def reload_and_unlock():
                p.evaluate("window.__crash = false; window.__armOnSync = false")
                p.reload()
                p.wait_for_selector('[data-testid="pin-check"]')
                type_in(p, "pin1", PIN)
                tap(p, "pin-go")
                p.wait_for_selector('[data-testid="status"]')
                p.wait_for_timeout(600)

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

            # ---- 1. day.open: the day and its message are saved together
            p.route("**/api/v1/sync", lambda route: route.abort())          # no signal: nothing reaches the server
            p.fill('[data-testid="shift"]', shift)
            tap(p, "ab-INV-A")
            p.evaluate("window.__crash = true; window.__puts = 0")
            tap(p, "open-go")
            p.wait_for_timeout(1200)
            reload_and_unlock()
            on_phone = any(d.get("shift") == shift for d in days_of(p).values())
            queued = any(x["type"] == "day.open" for x in outbox_items(p))
            check("day.open: never a day on the phone with no day.open message waiting to open it", not (on_phone and not queued), f"day on phone={on_phone}, day.open waiting={queued}")
            check("day.open: and never a day.open message waiting for a day the phone does not hold", not (queued and not on_phone), f"day on phone={on_phone}, day.open waiting={queued}")
            if not on_phone:                                                 # nothing was saved: the inspector simply opens the day again
                p.wait_for_selector('[data-testid="open-day"]')
                p.fill('[data-testid="shift"]', shift)
                tap(p, "ab-INV-A")
                tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            p.unroute("**/api/v1/sync")
            wait_text(p, "waiting", "Nothing waiting")
            tap(p, "part-morning")

            # ---- 2. an answer and its message are saved together
            p.route("**/api/v1/sync", lambda route: route.abort())
            p.evaluate("window.__crash = true; window.__puts = 0")
            tap(p, "yn-pre.floor-yes")
            p.wait_for_timeout(1200)
            reload_and_unlock()
            d = next((x for x in days_of(p).values() if x.get("shift") == shift), None)
            answered = bool(d and "pre.floor#1" in (d.get("values") or {}))
            waiting = any(x["type"] == "entry.set" and (x.get("payload") or {}).get("item_key") == "pre.floor" for x in outbox_items(p))
            check("answer: never an answer on the phone with no message waiting to send it", not (answered and not waiting), f"answer on phone={answered}, message waiting={waiting}")
            check("answer: and never a message waiting for an answer the phone does not hold", not (waiting and not answered), f"answer on phone={answered}, message waiting={waiting}")
            p.unroute("**/api/v1/sync")

            # ---- 3. a REFUSED message: the outbox and the undoing of the refused decision are saved together
            two = Phone("insp2")
            two.open_and_fill()
            p.wait_for_selector('[data-testid="home"]') if has(p, "home") else None
            if has(p, "other-day"):
                tap(p, "other-day")
            p.wait_for_selector('[data-testid="open-day"]')
            p.fill('[data-testid="shift"]', two.shift)
            tap(p, "ab-INV-A")
            tap(p, "open-go")
            p.wait_for_selector('[data-testid="home"]')
            wait_text(p, "waiting", "Nothing waiting")
            p.wait_for_timeout(800)
            tap(p, "part-morning")
            tap(p, "msec-result")
            p.wait_for_selector('[data-testid="complete"]')
            nt = two.send("decision.record", {"verdict": "not", "reasons": "Atomic walk (test)"})          # a stop with no resolution refuses this phone's MAY (R10)
            check("inspector 2's stop is on the server (recorded after this phone last asked)", nt["outcome"] == "accepted", nt)
            tap(p, "dec-may")
            p.evaluate("window.__armOnSync = true")                           # the crash starts when the server's refusal arrives
            tap(p, "dec-record")
            p.wait_for_timeout(2500)
            reload_and_unlock()
            d2 = next((x for x in days_of(p).values() if x.get("shift") == two.shift), None)
            dec = [x for x in (d2 or {}).get("decisions", []) if x["verdict"] == "may"]
            in_outbox = any(x["type"] == "decision.record" for x in outbox_items(p))
            marked = bool(dec and dec[0].get("refused"))
            check("refusal: the phone never holds BOTH 'message forgotten' and 'decision still counted as done'",
                  in_outbox or marked or not dec, f"decision on phone={bool(dec)}, still in outbox={in_outbox}, marked refused={marked}")
            p.wait_for_timeout(2500)                                           # the phone sends it again and the server's answer is recorded
            wait_text(p, "waiting", "Nothing waiting", ms=30000)
            tap(p, "back-home") if has(p, "back-home") else None
            if has(p, "home"):
                check("in the end a refused MAY is not shown as done", "MAY commence" not in txt(p, "part-morning-state"), txt(p, "part-morning-state"))
            check("the server holds only inspector 2's stop for that day (this phone's MAY was refused)", two.state()["decision"]["verdict"] == "not" and two.state()["decision"]["decision_seq"] == 1)
            b.close()
    finish()


if __name__ == "__main__":
    main()
