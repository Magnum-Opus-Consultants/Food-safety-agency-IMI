#!/bin/sh
# Stop the IMI dev database (only the one in ~/imi-dev/pgdata; never any other server).
set -eu
. "$(dirname "$0")/_db-common.sh"
[ -f "$PGDATA_DIR/PG_VERSION" ] || die "no database at $PGDATA_DIR"
if "$PGBIN/pg_ctl" -D "$PGDATA_DIR" status > /dev/null 2>&1; then
  "$PGBIN/pg_ctl" -D "$PGDATA_DIR" -m fast -w -t 60 stop > /dev/null
  echo "db-stop: stopped"
else
  echo "db-stop: it was not running"
fi
