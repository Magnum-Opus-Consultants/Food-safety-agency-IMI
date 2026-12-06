"""Item 12: a dropped connection at every point loses nothing and duplicates nothing (design 4, the three cases).

Part 1, at the wire: a small proxy in THIS process (127.0.0.1:3489, stopped at the end) cuts the connection
  (a) before the request reaches the server, (b) after the server stored it but before the answer, (c) in the body.
Part 2, through the phone page: Playwright cuts the phone's own sync call (a) before and (b) after the server, and the
  phone's outbox recovers by itself. After every case the ledger has exactly one line per message.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
"""
import datetime
import http.client
import json
import socket
import threading
import time
import uuid

from harness import DJ, NX, PW, SA, Phone, Servers, WebSession, call, check, finish, watch_outside

PROXY = 3489


class CuttingProxy:
    def __init__(self):
        self.mode = "pass"
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", PROXY))
        self.sock.listen(8)
        self.alive = True
        threading.Thread(target=self.loop, daemon=True).start()

    @staticmethod
    def read_request(c):
        data = b""
        while b"\r\n\r\n" not in data:
            data += c.recv(65536)
        head, _, body = data.partition(b"\r\n\r\n")
        n = int([l.split(b":")[1] for l in head.split(b"\r\n") if l.lower().startswith(b"content-length")][0])
        while len(body) < n:
            body += c.recv(65536)
        return head, body

    def loop(self):
        while self.alive:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            try:
                head, body = self.read_request(c)
                if self.mode == "cut_before":
                    c.close()
                    continue
                up = socket.create_connection(("127.0.0.1", DJ))
                if self.mode == "cut_body":
                    up.sendall(head + b"\r\n\r\n" + body[: len(body) // 2])
                    time.sleep(0.3)
                    up.close()
                    c.close()
                    continue
                up.sendall(head + b"\r\n\r\n" + body)
                resp = b""
                while True:
                    chunk = up.recv(65536)
                    if not chunk:
                        break
                    resp += chunk
                up.close()
                if self.mode == "cut_after":
                    c.close()                      # the server has stored it; the answer never arrives
                    continue
                c.sendall(resp)
                c.close()
            except Exception:
                c.close()

    def stop(self):
        self.alive = False
        self.sock.close()


def post_via_proxy(body, tok):
    try:
        conn = http.client.HTTPConnection("127.0.0.1", PROXY, timeout=10)
        data = json.dumps(body).encode()
        conn.request("POST", "/api/v1/sync", body=data, headers={"Content-Type": "application/json", "Authorization": "Bearer " + tok,
                                                                 "X-IMI-Phone-Page": "2", "Connection": "close"})
        r = conn.getresponse()
        return r.status, json.loads(r.read() or b"{}")
    except Exception as e:
        return 0, str(e)


def lines(rid, reader):
    st, body = reader.get(f"records/{rid}/ledger")
    assert st == 200, (st, body)
    return body["events"], body["chain_check"]["ok"]


def main():
    from playwright.sync_api import sync_playwright
    with Servers():
        ph = Phone()
        ph.open_and_fill()
        rm_tok = WebSession("rm1")       # the ledger reader signs in like the manager page (a phone token is for inspectors only, D5)
        proxy = CuttingProxy()
        try:
            for case in ("cut_before", "cut_after", "cut_body"):
                before = len(lines(ph.rid, rm_tok)[0])
                now = datetime.datetime.now(SA).isoformat(timespec="seconds")
                m = {"message_id": str(uuid.uuid4()), "type": "entry.set", "record_id": ph.rid, "form_version_id": ph.fv, "entered_at": now,
                     "payload": {"item_key": "pre.ster", "slot": 3, "number": case, "value": "85"}}
                body = {"device_id": ph.dev, "device_time": now, "messages": [m]}
                proxy.mode = case
                st1, _ = post_via_proxy(body, ph.tok)
                check(f"({case}) the phone hears no answer", st1 == 0 or st1 >= 400, st1)
                proxy.mode = "pass"
                st2, again = post_via_proxy(body, ph.tok)
                r = again["results"][0] if st2 == 200 else {}
                check(f"({case}) sending the same message again is answered", st2 == 200 and r.get("outcome") == "accepted", (st2, r))
                check(f"({case}) duplicate only where the first one was stored", r.get("duplicate") is (case == "cut_after"), r.get("duplicate"))
                evs, ok = lines(ph.rid, rm_tok)
                check(f"({case}) exactly ONE new ledger line for the message, chain intact", len(evs) == before + 1 and ok, (before, len(evs), ok))
        finally:
            proxy.stop()

        # ---- part 2: through the phone page
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, timezone_id="Africa/Johannesburg")
            p = ctx.new_page()
            p.set_default_timeout(20000)
            watch_outside(p)
            p.goto(f"http://127.0.0.1:{NX}/phone")
            p.fill('[data-testid="ph-login"]', "insp1")
            p.fill('[data-testid="ph-password"]', PW)
            p.click('[data-testid="ph-login-go"]')
            p.fill('[data-testid="pin1"]', "1357")
            p.fill('[data-testid="pin2"]', "1357")
            p.click('[data-testid="pin-go"]')
            shift = "DC " + datetime.datetime.now(SA).strftime("%H%M%S")
            p.fill('[data-testid="shift"]', shift)
            p.click('[data-testid="open-go"]')
            p.locator('[data-testid="received"]').wait_for()           # the day itself has reached FSA
            rid = str(uuid.uuid5(uuid.UUID("6f1d3a0e-5b7c-5e7a-9c43-1e2f0a9b8c7d"), f"{ph.ab['abattoir_id']}|{ph.date}|{shift}"))
            for case in ("before", "after"):
                cut = {"n": 0}

                def handler(route, case=case, cut=cut):
                    if cut["n"] == 0:
                        cut["n"] = 1
                        if case == "after":
                            route.fetch()                # the server receives and stores it ...
                        route.abort("connectionreset")   # ... and the phone hears nothing
                    else:
                        route.continue_()
                p.route("**/api/v1/sync", handler)
                before = len(lines(rid, rm_tok)[0])
                p.click('[data-testid="part-morning"]')
                p.click('[data-testid="yn-pre.floor-' + ("yes" if case == "before" else "no") + '"]')
                p.click('[data-testid="back-home"]')
                p.locator('[data-testid="waiting"]', has_text="1 waiting").wait_for(timeout=10000)        # the cut left it in the outbox
                p.locator('[data-testid="waiting"]', has_text="Nothing waiting").wait_for(timeout=30000)  # ... and the retry sent it
                p.unroute("**/api/v1/sync")
                evs, ok = lines(rid, rm_tok)
                check(f"phone page, cut {case} the server: the outbox recovers by itself and the ledger has exactly ONE new line",
                      cut["n"] == 1 and len(evs) == before + 1 and ok, (cut, before, len(evs)))
                check(f"phone page, cut {case}: nothing in the needs-attention list", p.locator('[data-testid="needs"]').count() == 0)
            b.close()
    finish()


if __name__ == "__main__":
    main()
