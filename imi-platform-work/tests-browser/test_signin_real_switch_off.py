"""Real sign-in (S1 to S5, back end), from the people's side of the glass.

1. On the made-up (invented) development database the invented people still sign in: an inspector on the phone page (with a PIN) and a
   regional manager on the office page, exactly as before.
2. The IMI manager makes two new invented accounts through the new account routes (an inspector and an assistant regional manager),
   gives each a one-time set-up code, and each chooses his own password with it. Both sign in: the inspector on the phone page, the
   assistant regional manager on the office page.
3. The IMI manager switches both off. At once: the inspector's phone, on its very next call to the server, shows the sign-in screen,
   and signing in again is refused; the assistant regional manager's office page, opened again, shows the sign-in form, and signing in
   again is refused.
The two walk accounts stay in the development database, switched off (invented, with a random name), so other walks are not touched.
Build first:  sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build'
Run:  python3 tests-browser/test_signin_real_switch_off.py"""
import datetime
import json
import secrets
import urllib.request

from harness import DJ, NX, PW, SA, Servers, WebSession, call, check, finish, watch_outside
from test_phone_page import has, tap, txt, type_in

PIN = "2468"
PN = "Invented Province North"


def web_setup(login, code, password):
    """The set-up code used the way the office page will use it: a cookie session, signed in on success."""
    import http.cookiejar
    jar = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    req = urllib.request.Request(f"http://127.0.0.1:{DJ}/api/v1/auth/setup-code", method="POST", headers={"Content-Type": "application/json"},
                                 data=json.dumps({"login_name": login, "code": code, "new_password": password, "client": "web"}).encode())
    try:
        with op.open(req, timeout=20) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def office_sign_in(page, login, password):
    page.wait_for_selector("[data-testid=signin]")
    page.fill("[data-testid=login-name]", login)
    page.fill("[data-testid=login-password]", password)
    page.click("[data-testid=login-go]")


def phone_sign_in(p, login, password):
    p.wait_for_selector('[data-testid="phone-signin"]')
    type_in(p, "ph-login", login)
    type_in(p, "ph-password", password)
    tap(p, "ph-login-go")


def main():
    from playwright.sync_api import sync_playwright
    tag = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz") for _ in range(6))   # letters only: a 6-digit run would look like an ID number
    insp_login, arm_login = f"walkinsp{tag}", f"walkarm{tag}"
    # never the tag: it is in the login and display names, and the password rules refuse a password holding either (rightly)
    insp_pw, arm_pw = f"koei kalwe in die kraal {secrets.token_hex(3)}", f"die bul staan by die hek {secrets.token_hex(3)}"
    with Servers():
        imi = WebSession("imi1")
        st, made = imi.post("manager/accounts/new", {"login_name": insp_login, "display_name": f"Walk Inspector {tag} (invented)",
                                                    "role": "inspector", "scope_type": "abattoir", "scope_value": "INV-A",
                                                    "reason": "Browser walk: real sign-in (invented)"})
        check("the IMI manager makes an invented inspector through the account route", st == 201, f"{st} {made}")
        insp_id = made.get("person_id")
        st, made2 = imi.post("manager/accounts/new", {"login_name": arm_login, "display_name": f"Walk ARM {tag} (invented)",
                                                     "role": "arm", "scope_type": "province", "scope_value": PN,
                                                     "reason": "Browser walk: real sign-in (invented)"})
        check("... and an invented assistant regional manager", st == 201, f"{st} {made2}")
        arm_id = made2.get("person_id")
        st, c1 = imi.post(f"manager/accounts/{insp_id}/setup-code", {"reason": "Browser walk: first password"})
        st2, c2 = imi.post(f"manager/accounts/{arm_id}/setup-code", {"reason": "Browser walk: first password"})
        check("a one-time set-up code for each, shown once", st == 201 and st2 == 201 and len(c1.get("code", "")) == 9, f"{st} {st2}")
        st, used = call("auth/setup-code", {"login_name": insp_login, "code": c1["code"], "new_password": insp_pw, "client": "phone",
                                            "device_label": "walk set-up"})
        check("the inspector chooses his own password with the code", st == 200 and used.get("token"), f"{st} {used}")
        check("the assistant regional manager chooses his own password with the code", web_setup(arm_login, c2["code"], arm_pw) == 200)
        st, again = call("auth/setup-code", {"login_name": insp_login, "code": c1["code"], "new_password": insp_pw + " x", "client": "phone"})
        check("the code works once only", st == 401, f"{st}")

        with sync_playwright() as pw:
            b = pw.chromium.launch()
            phone_ctx = lambda: b.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True,
                                              timezone_id="Africa/Johannesburg", locale="en-ZA")
            errs = []

            # ---- 1. invented people sign in as before
            ph1 = phone_ctx().new_page()
            ph1.set_default_timeout(20000)
            watch_outside(ph1)
            ph1.on("pageerror", lambda e: errs.append(str(e)))
            ph1.goto(f"http://127.0.0.1:{NX}/phone")
            phone_sign_in(ph1, "insp1", PW)
            ph1.wait_for_selector('[data-testid="pin-set"]')
            type_in(ph1, "pin1", PIN)
            type_in(ph1, "pin2", PIN)
            tap(ph1, "pin-go")
            ph1.wait_for_selector('[data-testid="open-day"]')
            check("an invented inspector (insp1) still signs in on the phone page on the invented database", True)

            off1 = b.new_context(viewport={"width": 1280, "height": 800}).new_page()
            off1.set_default_timeout(20000)
            watch_outside(off1)
            off1.on("pageerror", lambda e: errs.append(str(e)))
            off1.goto(f"http://127.0.0.1:{NX}/manager")
            office_sign_in(off1, "rm1", PW)
            off1.wait_for_selector("[data-testid=who]")
            check("an invented regional manager (rm1) still signs in on the office page", "Regional Manager" in off1.inner_text("[data-testid=who]"),
                  off1.inner_text("main")[:200])

            # ---- 2. the walk's own accounts sign in with the passwords they chose
            ph2 = phone_ctx().new_page()
            ph2.set_default_timeout(20000)
            watch_outside(ph2)
            ph2.on("pageerror", lambda e: errs.append(str(e)))
            ph2.goto(f"http://127.0.0.1:{NX}/phone")
            phone_sign_in(ph2, insp_login, insp_pw)
            ph2.wait_for_selector('[data-testid="pin-set"]')
            type_in(ph2, "pin1", PIN)
            type_in(ph2, "pin2", PIN)
            tap(ph2, "pin-go")
            ph2.wait_for_selector('[data-testid="open-day"]')
            shift = "SO " + datetime.datetime.now(SA).strftime("%H%M%S") + tag
            ph2.fill('[data-testid="shift"]', shift)
            tap(ph2, "ab-INV-A")
            tap(ph2, "open-go")
            ph2.wait_for_selector('[data-testid="home"]')
            ph2.locator('[data-testid="waiting"]', has_text="Nothing waiting").first.wait_for(timeout=20000)
            check("the new inspector signs in on the phone page with his own password and opens a day", has(ph2, "home"))

            off2 = b.new_context(viewport={"width": 1280, "height": 800}).new_page()
            off2.set_default_timeout(20000)
            watch_outside(off2)
            off2.on("pageerror", lambda e: errs.append(str(e)))
            off2.goto(f"http://127.0.0.1:{NX}/manager")
            office_sign_in(off2, arm_login, arm_pw)
            off2.wait_for_selector("[data-testid=who]")
            check("the new assistant regional manager signs in on the office page with his own password", f"Walk ARM {tag}" in off2.inner_text("[data-testid=who]"))

            # ---- 3. both switched off: refused at once
            st_a, _ = imi.post(f"manager/accounts/{insp_id}/switch-off", {"reason": "Browser walk: switched off"})
            st_b, _ = imi.post(f"manager/accounts/{arm_id}/switch-off", {"reason": "Browser walk: switched off"})
            check("the IMI manager switches both off", st_a == 200 and st_b == 200, f"{st_a} {st_b}")

            tap(ph2, "part-morning")
            tap(ph2, "yn-pre.floor-yes")              # the phone's next call to the server
            ph2.wait_for_selector('[data-testid="phone-signin"]', timeout=20000)
            check("phone: on its next call the switched-off inspector's phone shows the sign-in screen", has(ph2, "phone-signin"))
            phone_sign_in(ph2, insp_login, insp_pw)
            ph2.locator('[data-testid="ph-login-msg"]', has_text="refused").first.wait_for(timeout=20000)
            check("phone: signing in again is refused", "refused" in txt(ph2, "ph-login-msg").lower(), txt(ph2, "ph-login-msg"))

            off2.reload()
            off2.wait_for_selector("[data-testid=signin], [data-testid=who]")
            check("office: the switched-off assistant regional manager's page shows the sign-in form at once",
                  off2.locator("[data-testid=signin]").count() == 1 and off2.locator("[data-testid=who]").count() == 0, off2.inner_text("main")[:200])
            office_sign_in(off2, arm_login, arm_pw)
            off2.locator("[data-testid=login-msg]", has_text="refused").first.wait_for(timeout=20000)
            check("office: signing in again is refused", "refused" in off2.inner_text("[data-testid=login-msg]").lower())

            # the invented people who were NOT switched off are untouched
            off1.reload()
            off1.wait_for_selector("[data-testid=who]")
            check("rm1's office page is still signed in", off1.locator("[data-testid=who]").count() == 1)
            ph1.reload()
            ph1.wait_for_selector('[data-testid="pin-check"]')
            check("insp1's phone still asks only for its PIN", has(ph1, "pin-check"))
            check("no page errors", errs == [], str(errs[:2]))
            b.close()
    finish()


if __name__ == "__main__":
    main()
