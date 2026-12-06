#!/bin/sh
# PRACTICE COPY: stop it. Stops the three practice programs by their PID files, then anything still listening on the two practice
# ports (3500, 3501) by its PID; never by program name. Leaves the database server running (other work uses it; db-stop.sh stops it).
# The practice data stays as it is (practice-reset.sh starts again from the seed).
set -u
. "$(dirname "$0")/_practice-common.sh"

stop_tree() {       # the process and its children (sh -> python, npx -> node)
  for c in $(pgrep -P "$1" 2>/dev/null); do stop_tree "$c"; done
  kill "$1" 2>/dev/null
}
for n in next django mailer; do
  if pid=$(pidfile_alive "$PR_RUN/$n.pid"); then stop_tree "$pid"; fi
done
i=0
while [ $i -lt 15 ] && [ -n "$(listener_pid $PR_DJ)$(listener_pid $PR_NX)" ]; do sleep 1; i=$((i + 1)); done
for p in $PR_DJ $PR_NX; do
  pid=$(listener_pid $p)
  [ -n "$pid" ] && kill "$pid" 2>/dev/null && sleep 2
done
for n in next django mailer; do
  if pid=$(pidfile_alive "$PR_RUN/$n.pid"); then kill -9 "$pid" 2>/dev/null; fi
  rm -f "$PR_RUN/$n.pid"
done
if [ -z "$(listener_pid $PR_DJ)$(listener_pid $PR_NX)" ]; then
  echo "practice-stop: the IMI practice copy is stopped (nothing on ports $PR_NX and $PR_DJ)."
else
  echo "practice-stop: something is still listening on $PR_NX or $PR_DJ:"; lsof -nP -iTCP:$PR_NX -iTCP:$PR_DJ -sTCP:LISTEN; exit 1
fi
