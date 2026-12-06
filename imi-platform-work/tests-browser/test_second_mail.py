"""Louis's answer 2 (13 Nov 2026), for real over HTTP and through the real mail helper: a suspected notifiable disease gives ONE
e-mail, its confirmation gives a SECOND, a repeat of either status gives none. The mail goes only to the file catcher in
~/imi-dev/mail-catcher, addressed to alerts@imi-dev.invalid. No browser needed; no server of ours is left running."""
import glob
import os
import re

from harness import Phone, Servers, check, django, finish, mails_mentioning


def main():
    catcher = os.path.expanduser("~/imi-dev/mail-catcher")
    before = set(glob.glob(f"{catcher}/*"))
    with Servers():
        api = Phone()
        api.open_and_fill()
        for status in ("suspected", "suspected", "confirmed", "confirmed", "confirmed"):
            r = api.send("entry.set", {"item_key": "am.notifiable", "slot": 1, "status": status, "disease": "Anthrax (invented)"})
            check(f"{status} answer accepted", r["outcome"] == "accepted", r)
        r = django("run_mailer", "--once", env={"IMI_ENV": "development"})
        check("the mail helper ran", r.returncode == 0, r.stderr[-300:])
        mine = mails_mentioning(catcher, api.shift)        # mails, not files (several mails can share one file)
        check("exactly TWO e-mails for five answers (suspected, then confirmed)", len(mine) == 2, len(mine))
        subj = [re.search(r"^Subject: (.*)$", t, re.M).group(1) for t in mine]
        check("one says SUSPECTED and the other CONFIRMED", sorted(["SUSPECTED" in s for s in subj] + ["CONFIRMED" in s for s in subj]) == [False, False, True, True]
              and any("SUSPECTED" in s for s in subj) and any("CONFIRMED" in s for s in subj), subj)
        check("both addressed only to alerts@imi-dev.invalid", all(re.search(r"^To: alerts@imi-dev\.invalid$", t, re.M) for t in mine))
    finish()


if __name__ == "__main__":
    main()
