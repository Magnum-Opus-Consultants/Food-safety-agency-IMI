#!/bin/sh
# PRACTICE COPY: start it. Starts the IMI database server if it is not running (db-start.sh), resets NOTHING, and starts three programs
# in the background, each with its own log and PID file in ~/imi-dev/practice:
#   Django   http://127.0.0.1:3501 (the practice database imi_practice, IMI_ENV=development, invented data only)
#   Next.js  http://127.0.0.1:3500 (production build in frontend/.next-practice, made the first time or with --rebuild)
#   the mail helper (a pass every 10 seconds): caught mails become plain files in ~/imi-dev/practice-mail (.invalid addresses only)
# Waits until the pages answer, then prints the two addresses. Stop everything with practice-stop.sh. Nothing is scheduled.
set -eu
. "$(dirname "$0")/_practice-common.sh"
REBUILD=no
[ "${1:-}" = "--rebuild" ] && REBUILD=yes

if healthy; then
  echo "practice-start: already running."
  echo "  Phone page (inspector):  http://127.0.0.1:$PR_NX/phone"
  echo "  Manager page (office):   http://127.0.0.1:$PR_NX/manager"
  exit 0
fi
[ -z "$(listener_pid $PR_DJ)" ] || die "port $PR_DJ is in use but the practice copy does not answer; run practice-stop.sh first"
[ -z "$(listener_pid $PR_NX)" ] || die "port $PR_NX is in use but the practice copy does not answer; run practice-stop.sh first"

sh "$HERE/scripts/db-start.sh" > /dev/null || die "the IMI database server (port 5434) did not start"
"$PGBIN/psql" -X -q -t -h "$RUN_DIR" -p "$IMI_PORT" -U "$OS_USER" -d postgres -c "SELECT 1 FROM pg_database WHERE datname='$PR_DB'" \
  | grep -q 1 || die "there is no practice database yet: run practice-reset.sh once"

if [ "$REBUILD" = yes ] || [ ! -f "$HERE/frontend/.next-practice/BUILD_ID" ]; then
  echo "practice-start: building the practice front end (about a minute, only the first time)"
  (cd "$HERE/frontend" && IMI_NEXT_DIST=.next-practice IMI_DJANGO_URL="http://127.0.0.1:$PR_DJ" npx next build) > "$PR_LOGS/build.log" 2>&1 \
    || die "the front end did not build; see $PR_LOGS/build.log"
fi

practice_env
cd "$HERE"
nohup sh scripts/run-django.sh runserver "127.0.0.1:$PR_DJ" --noreload >> "$PR_LOGS/django.log" 2>&1 < /dev/null &
echo $! > "$PR_RUN/django.pid"
nohup sh scripts/run-django.sh run_mailer --every 10 >> "$PR_LOGS/mailer.log" 2>&1 < /dev/null &
echo $! > "$PR_RUN/mailer.pid"
cd "$HERE/frontend"
IMI_NEXT_DIST=.next-practice IMI_DJANGO_URL="http://127.0.0.1:$PR_DJ" nohup npx next start -H 127.0.0.1 -p "$PR_NX" >> "$PR_LOGS/next.log" 2>&1 < /dev/null &
echo $! > "$PR_RUN/next.pid"
cd "$HERE"

i=0
while [ $i -lt 90 ]; do
  healthy && break
  sleep 1
  i=$((i + 1))
done
healthy || die "the practice copy did not come up within 90 seconds; see the logs in $PR_LOGS (then run practice-stop.sh)"
echo "practice-start: the IMI practice copy is running (invented data only; nothing leaves this Mac)."
echo "  Phone page (inspector):  http://127.0.0.1:$PR_NX/phone"
echo "  Manager page (office):   http://127.0.0.1:$PR_NX/manager"
echo "  Caught practice mails:   $PR_MAIL"
