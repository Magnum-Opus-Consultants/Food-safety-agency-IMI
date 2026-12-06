"""Item 1b from the user's side of the glass: open the front-end page in a real browser.

Starts its own Django (port 3471) and Next.js (port 3481) so it never fights the ones a person may have running.
Needs: the database running (scripts/db-start.sh), frontend built with IMI_DJANGO_URL=http://127.0.0.1:3471.
Run:  python3 tests-browser/test_health_page.py   (the Mac's own Python, which has Playwright; not the project .venv)
A skip is not a pass: if Playwright or a server is missing this exits non-zero.
"""
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DJ, NX = 3471, 3481
fails = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        fails.append(name)


def wait_for(url, seconds=40):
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
    return subprocess.Popen(cmd, cwd=cwd, env={**os.environ, **(env or {})}, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True)


def stop(p):
    if p and p.poll() is None:
        os.killpg(p.pid, signal.SIGTERM)
        p.wait(timeout=10)


def main():
    from playwright.sync_api import sync_playwright
    django = nextjs = None
    try:
        django = start(["sh", f"{ROOT}/scripts/run-django.sh", "runserver", f"127.0.0.1:{DJ}", "--noreload"], ROOT)
        nextjs = start(["npx", "next", "start", "-H", "127.0.0.1", "-p", str(NX)], f"{ROOT}/frontend")
        check("Django came up", wait_for(f"http://127.0.0.1:{DJ}/api/healthz"))
        check("Next.js came up", wait_for(f"http://127.0.0.1:{NX}/"))
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_page()
            page.goto(f"http://127.0.0.1:{NX}/")
            # item 15: a locator wait (the page's content policy, added in item 10, rightly refuses Playwright's text-evaluated wait)
            page.locator("[data-testid=health]", has_text=re.compile(r"^Server: (working|answering|not reachable)")).wait_for()
            check("page says server and database are working", page.inner_text("[data-testid=health]") == "Server: working. Database: working.",
                  page.inner_text("[data-testid=health]"))
            check("page shows the version from Django", page.inner_text("[data-testid=version]") == "Version 0.2.0")
            check("page title", page.title() == "IMI platform")
            # the page reaches Django only through the front end's own /api address
            r = page.request.get(f"http://127.0.0.1:{NX}/api/healthz")
            check("/api/healthz through the front end answers 200", r.status == 200)
            check("no powered-by header", "x-powered-by" not in {k.lower() for k in r.headers})
            # Django stops: the page must say so plainly, not stay blank or claim all is well
            stop(django)
            page.goto(f"http://127.0.0.1:{NX}/")
            # item 15: a locator wait (the page's content policy, added in item 10, rightly refuses Playwright's text-evaluated wait)
            page.locator("[data-testid=health]", has_text=re.compile(r"^Server: (working|answering|not reachable)")).wait_for()
            check("with Django stopped the page says the server is not reachable",
                  page.inner_text("[data-testid=health]") == "Server: not reachable.", page.inner_text("[data-testid=health]"))
            b.close()
    finally:
        stop(django)
        stop(nextjs)
    print(f"\n{'FAILED' if fails else 'ALL PASSED'}: {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
