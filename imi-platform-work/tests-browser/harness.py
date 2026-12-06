"""Shared by the real-browser tests (Playwright from the Mac's own Python).

Starts its own Django (3471, IMI_ENV=development for that process only) and Next.js (3481, built with
IMI_DJANGO_URL=http://127.0.0.1:3471) and stops both at the end. Uses the dev database imi_dev (invented data only).
The invented people's password is made at random inside this process, set with `seed_invented --reset-passwords`,
held only in memory and never printed. A skip is not a pass: a missing piece exits non-zero.

FORM VERSION PIN (integration, 14 Nov 2026): the walks written for form v1 fill v1-shaped days. Once test_form_v2_walk has published
v2 in a database (a published version is never unpublished), "the current form" there is v2. So every walk's test phone is pinned to
form version 1 by default: the API Phone below opens its days on v1, and every browser context made with Browser.new_context sends the
phone page's "current form" request to version 1 instead (forms/RM-MORNING/current -> forms/RM-MORNING/versions/1). The server still
accepts a new day on v1, as it does for any published version. A walk that wants the real current form (test_form_v2_walk) calls
use_current_form() first. Nothing in the program changes: only what the test phones ask for.
"""
import datetime
import json
import os
import secrets
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DJ, NX = 3471, 3481
SA = datetime.timezone(datetime.timedelta(hours=2))
NS = uuid.UUID("6f1d3a0e-5b7c-5e7a-9c43-1e2f0a9b8c7d")
PW = secrets.token_urlsafe(24)
VEC = json.load(open(os.path.join(ROOT, "shared", "rules-vectors.json"), encoding="utf-8"))
fails, passes = [], []
OUTSIDE = []
FORM_PIN = {"version": 1}          # the walks' test phone uses form v1 unless use_current_form() is called (see above)


def use_current_form():
    FORM_PIN["version"] = None


def _pin_form(ctx):
    v = FORM_PIN["version"]
    if v is not None:
        ctx.route("**/api/v1/forms/RM-MORNING/current",
                  lambda r: r.continue_(url=r.request.url.replace("/forms/RM-MORNING/current", f"/forms/RM-MORNING/versions/{v}")))
    return ctx


try:                                # every browser context of a walk gets the pin (made here once, so no walk can forget it)
    from playwright.sync_api import Browser as _Browser
    if not getattr(_Browser.new_context, "_imi_pinned", False):
        _orig_new_context = _Browser.new_context

        def _new_context(self, *a, **kw):
            return _pin_form(_orig_new_context(self, *a, **kw))
        _new_context._imi_pinned = True
        _Browser.new_context = _new_context
except ImportError:                 # a walk without a browser still runs
    pass


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""), flush=True)
    (passes if cond else fails).append(name)


def wait_for(url, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=2)
            return True
        except urllib.error.HTTPError:
            return True
        except Exception:
            time.sleep(0.5)
    return False


def start(cmd, cwd, env=None):
    return subprocess.Popen(cmd, cwd=cwd, env={**os.environ, **(env or {})}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL, start_new_session=True)


def stop(p):
    if p and p.poll() is None:
        os.killpg(p.pid, signal.SIGTERM)
        try:
            p.wait(timeout=15)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)


def django(*args, env=None):
    return subprocess.run(["sh", f"{ROOT}/scripts/run-django.sh", *args], cwd=ROOT, env={**os.environ, **(env or {})},
                          stdin=subprocess.DEVNULL, capture_output=True, text=True)


class Servers:
    def __enter__(self):
        r = django("migrate")
        if r.returncode != 0:
            raise SystemExit("migrate failed: " + r.stderr[-400:])
        r = django("seed_invented", env={"IMI_SEED_PASSWORD": PW})
        r = django("seed_invented", "--reset-passwords", env={"IMI_SEED_PASSWORD": PW})
        if r.returncode != 0:
            raise SystemExit("password reset failed")
        self.dj = start(["sh", f"{ROOT}/scripts/run-django.sh", "runserver", f"127.0.0.1:{DJ}", "--noreload"], ROOT, {"IMI_ENV": "development"})
        self.nx = start(["npx", "next", "start", "-H", "127.0.0.1", "-p", str(NX)], f"{ROOT}/frontend")
        check("Django came up", wait_for(f"http://127.0.0.1:{DJ}/api/healthz"))
        check("Next.js came up", wait_for(f"http://127.0.0.1:{NX}/"))
        return self

    def __exit__(self, *exc):
        stop(self.nx)
        stop(self.dj)
        time.sleep(1)
        left = subprocess.run(["lsof", "-nP", f"-iTCP:{DJ}", f"-iTCP:{NX}", "-sTCP:LISTEN", "-t"], capture_output=True, text=True).stdout.strip()
        check("both test servers stopped (nothing left on 3471 or 3481)", left == "", left)
        return False


def call(path, data=None, tok=None, method=None, base=None):
    url = (base or f"http://127.0.0.1:{DJ}") + "/api/v1/" + path
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 method=method or ("POST" if data is not None else "GET"),
                                 headers={"Content-Type": "application/json", "X-IMI-Phone-Page": "2",       # fix batch 8: the phone page mark
                                          **({"Authorization": "Bearer " + tok} if tok else {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


class WebSession:
    """A manager signed in the way the manager page does it (a cookie session, not a phone token; D5, 13 Nov 2026):
    used to READ what the server holds. Reads only."""

    def __init__(self, login):
        import http.cookiejar
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        st, body = self._do("auth/login", {"login_name": login, "password": PW, "client": "web"})
        assert st == 200, (st, body)

    def _do(self, path, data=None):
        req = urllib.request.Request(f"http://127.0.0.1:{DJ}/api/v1/" + path, data=json.dumps(data).encode() if data is not None else None,
                                     method="POST" if data is not None else "GET", headers={"Content-Type": "application/json"})
        try:
            with self.opener.open(req, timeout=20) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def get(self, path):
        return self._do(path)

    def post(self, path, data):
        """A write the way the manager page makes it: session cookie plus the page's request token (CSRF). Used only to leave the shared
        development database as a walk found it (for example to settle a conflict the walk made on purpose)."""
        self._do("auth/csrf")
        tok = next((c.value for c in self.jar if c.name == "csrftoken"), "")
        req = urllib.request.Request(f"http://127.0.0.1:{DJ}/api/v1/" + path, data=json.dumps(data).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "X-CSRFToken": tok})
        try:
            with self.opener.open(req, timeout=20) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")


class Phone:
    """An inspector's phone driven through the API (no screen): used to put a morning on record for the manager page."""

    def __init__(self, login="insp1"):
        st, lg = call("auth/login", {"login_name": login, "password": PW, "client": "phone", "device_label": "browser test"})
        assert st == 200, (st, lg)
        self.tok, self.dev = lg["token"], lg["device_id"]
        st, su = call("setup", tok=self.tok)
        self.ab = su["abattoirs"][0]
        self.fv = su["forms"]["RM-MORNING"]["form_version_id"]
        if FORM_PIN["version"] is not None:       # the walks' test phone opens its days on the pinned version (see above)
            st, fv = call(f"forms/RM-MORNING/versions/{FORM_PIN['version']}", tok=self.tok)
            assert st == 200, (st, fv)
            self.fv = fv["form_version_id"]
        now = datetime.datetime.now(SA)
        self.shift = "BT " + now.strftime("%H%M%S") + secrets.token_hex(2)
        self.date = now.date().isoformat()
        self.rid = str(uuid.uuid5(NS, f"{self.ab['abattoir_id']}|{self.date}|{self.shift}"))

    def send(self, mtype, payload, base=None, entered_hours_ago=0):
        now = datetime.datetime.now(SA).isoformat(timespec="seconds")
        entered = (datetime.datetime.now(SA) - datetime.timedelta(hours=entered_hours_ago)).isoformat(timespec="seconds")
        m = {"message_id": str(uuid.uuid4()), "type": mtype, "record_id": self.rid, "form_version_id": self.fv, "entered_at": entered, "payload": payload,
             "base_chain_seq": base}
        st, body = call("sync", {"device_id": self.dev, "device_time": now, "messages": [m]}, self.tok)
        assert st == 200, (st, body)
        return body["results"][0]

    def join(self, other):
        """Work on the same day as another API phone."""
        self.rid, self.shift, self.date = other.rid, other.shift, other.date
        return self

    def state(self):
        st, body = call(f"records/{self.rid}/state", tok=self.tok)
        assert st == 200, (st, body)
        return body

    def open_and_fill(self, overrides=None):
        assert self.send("day.open", {"abattoir_id": self.ab["abattoir_id"], "record_date": self.date, "shift": self.shift})["outcome"] == "accepted"
        vals = dict(VEC["base_day"]["values"])
        vals.update(overrides or {})
        for k, v in vals.items():
            item, _, slot = k.rpartition("#")
            r = self.send("entry.set", {"item_key": item, "slot": int(slot), **v})
            assert r["outcome"] == "accepted", r


def mails_mentioning(catcher, needle):
    """Every MAIL in the development file catcher that mentions `needle` (a walk's own unique shift name). Django's file backend can put
    several mails in ONE file (it names a file by the second and an object number that may be reused), so mails are counted, never files:
    each message in a file ends with a line of 79 dashes (django/core/mail/backends/filebased.py). Integration, 14 Nov 2026: counting
    files made test_end_to_end report "1 of 20" when both of its mails had arrived in the same file."""
    import glob as _glob
    out = []
    for f in sorted(_glob.glob(os.path.join(catcher, "*"))):
        text = open(f, encoding="utf-8", errors="replace").read()
        out += [m for m in text.split("-" * 79) if needle in m]
    return out


def watch_outside(page):
    def on_request(req):
        u = req.url
        if not (u.startswith(f"http://127.0.0.1:{NX}") or u.startswith("data:") or u.startswith("blob:")):
            OUTSIDE.append(u)
    page.on("request", on_request)


def sign_pad(p, testid="sig-pad"):
    """A finger signature on the phone page's signature pad (the same strokes every walk used)."""
    loc = p.locator(f'[data-testid="{testid}"]').first
    loc.scroll_into_view_if_needed()
    box = loc.bounding_box()
    p.mouse.move(box["x"] + 20, box["y"] + 40)
    p.mouse.down()
    for i in range(1, 12):
        p.mouse.move(box["x"] + 20 + i * 20, box["y"] + 40 + (i % 3) * 25)
    p.mouse.up()


def close_day(p, then_morning=True):
    """END OF DAY (orchestrator's decision, 29 Nov 2026: the day closes at End of day on the app and the website; the Morning ends with the
    decision). From a screen of the phone page: the three parts, End of day, sign, "Submit and close the day", confirm ("Submit"). It sends
    the same signed morning.close as the Morning's own close did before. Then, by default, the Morning is opened (where the walks went on
    after the close before: the closed line, the correction request, the stop after the close)."""
    if p.locator('[data-testid="back-home"]').count():
        p.locator('[data-testid="back-home"]').first.click()
    p.wait_for_selector('[data-testid="home"]')
    p.locator('[data-testid="part-eod"]').click()
    p.wait_for_selector('[data-testid="close-card"]')
    sign_pad(p)
    p.locator('[data-testid="close-go"]').click()
    p.locator('[data-testid="eod-confirm"]').click()
    p.wait_for_selector('[data-testid="eod-submitted"], [data-testid="eod-pending"]')
    if then_morning:
        p.locator('[data-testid="back-home"]').first.click()
        p.wait_for_selector('[data-testid="home"]')
        p.locator('[data-testid="part-morning"]').click()
        p.wait_for_selector('[data-testid="closed-line"]')


def finish():
    check("the page asked nothing outside its own server", OUTSIDE == [], str(OUTSIDE[:3]))
    print(f"\n{len(passes)} passed, {len(fails)} failed")
    if fails:
        print("FAILED: " + "; ".join(fails))
    sys.exit(1 if fails else 0)
