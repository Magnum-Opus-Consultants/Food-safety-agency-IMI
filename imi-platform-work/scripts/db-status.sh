#!/bin/sh
# Read-only: is the IMI dev database running, and what is on port 5432 (not ours)?
set -eu
. "$(dirname "$0")/_db-common.sh"
echo "IMI dev database ($PGDATA_DIR, port $IMI_PORT):"
if [ -f "$PGDATA_DIR/PG_VERSION" ] && "$PGBIN/pg_ctl" -D "$PGDATA_DIR" status > /dev/null 2>&1; then
  echo "  running, pid $(head -1 "$PGDATA_DIR/postmaster.pid")"
  "$PGBIN/pg_isready" -h 127.0.0.1 -p "$IMI_PORT" -d imi_dev | sed 's/^/  /' || true
else
  echo "  not running"
fi
MP=$(listener_pid "$MFX_PORT")
if [ -n "$MP" ]; then
  echo "Port $MFX_PORT (Meat Factor X, NOT ours, never touched): pid $MP, started $(ps -o lstart= -p "$MP")"
else
  echo "Port $MFX_PORT: nothing listening (Meat Factor X's server is not running; not ours either way)"
fi
