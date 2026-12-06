# Shared by the practice-*.sh scripts (sourced, not run). The PRACTICE COPY of the whole IMI system on this Mac:
#   database imi_practice in the IMI dev cluster (port 5434; never imi_dev, never the test databases, never port 5432),
#   Django on 127.0.0.1:3501, Next.js (production build in frontend/.next-practice) on 127.0.0.1:3500,
#   the mail helper writing caught mails as plain files into ~/imi-dev/practice-mail (.invalid addresses only; nothing leaves the Mac).
# Invented data only. Nothing here is scheduled: the practice copy runs only after a double-click (or practice-start.sh) and stops with
# practice-stop.sh. The test lock (~/imi-locks) is NOT needed: none of the test ports (3471, 3481, 3489) or test databases are used.
. "$(dirname "$0")/_db-common.sh"
HERE=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PR_DB=imi_practice
PR_DJ=3501
PR_NX=3500
PR_HOME="$IMI_DEV_HOME/practice"
PR_RUN="$PR_HOME/run"
PR_LOGS="$PR_HOME/logs"
PR_MAIL="$IMI_DEV_HOME/practice-mail"
NODE_BIN="$HOME/.nvm/versions/node/v24.19.0/bin"
[ -d "$NODE_BIN" ] && PATH="$NODE_BIN:$PATH" && export PATH
case "$PR_DB" in imi_dev|postgres|template0|template1|test_*) die "refusing: $PR_DB is not the practice database" ;; esac
for p in $PR_DJ $PR_NX; do case $p in 3470|3471|3480|3481|3489|5432|5434) die "refusing: port $p is not a practice port" ;; esac; done
mkdir -p "$PR_RUN" "$PR_LOGS" "$PR_MAIL"

# What every practice Django process is told (the private settings file still gives the password and the key).
practice_env() {
  export IMI_DB_NAME="$PR_DB" IMI_ENV=development IMI_MAIL_DIR="$PR_MAIL" IMI_HTTP_PORT="$PR_DJ"
}

pidfile_alive() {   # prints the PID in the file if that process still runs
  [ -f "$1" ] || return 1
  pid=$(cat "$1" 2>/dev/null)
  [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null && echo "$pid"
}

healthy() {         # 0 when Django answers its health check AND the phone page loads through Next.js
  curl -fsS -m 3 "http://127.0.0.1:$PR_DJ/api/healthz" > /dev/null 2>&1 && curl -fsS -m 5 -o /dev/null "http://127.0.0.1:$PR_NX/phone" 2>/dev/null
}
