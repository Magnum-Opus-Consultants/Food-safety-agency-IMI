#!/bin/sh
# PRACTICE COPY: is it running? Reads only.
set -u
. "$(dirname "$0")/_practice-common.sh"
for n in django next mailer; do
  if pid=$(pidfile_alive "$PR_RUN/$n.pid"); then echo "  $n: running (PID $pid)"; else echo "  $n: not running"; fi
done
echo "  port $PR_DJ (Django): $( [ -n "$(listener_pid $PR_DJ)" ] && echo listening || echo free)"
echo "  port $PR_NX (Next.js): $( [ -n "$(listener_pid $PR_NX)" ] && echo listening || echo free)"
echo "  caught practice mails: $(find "$PR_MAIL" -maxdepth 1 -type f | wc -l | tr -d ' ') file(s) in $PR_MAIL"
if healthy; then
  echo "practice-status: RUNNING. Phone page http://127.0.0.1:$PR_NX/phone  Manager page http://127.0.0.1:$PR_NX/manager"
else
  echo "practice-status: NOT RUNNING (start it with practice-start.sh or the double-click file)."
  exit 1
fi
