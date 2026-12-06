#!/bin/sh
# Start the IMI dev database by hand (port 5434, this Mac only). Nothing starts it automatically.
set -eu
. "$(dirname "$0")/_db-common.sh"
[ -f "$PGDATA_DIR/PG_VERSION" ] || die "no database at $PGDATA_DIR; run scripts/db-create.sh once"
if "$PGBIN/pg_ctl" -D "$PGDATA_DIR" status > /dev/null 2>&1; then
  echo "db-start: already running"
else
  [ -z "$(listener_pid "$IMI_PORT")" ] || die "port $IMI_PORT is in use by something else; not starting"
  "$PGBIN/pg_ctl" -D "$PGDATA_DIR" -l "$LOG_FILE" -w -t 60 start > /dev/null || die "did not start; see $LOG_FILE"
fi
"$PGBIN/pg_isready" -h 127.0.0.1 -p "$IMI_PORT" -d imi_dev
