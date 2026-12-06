# Shared by the db-*.sh scripts (sourced, not run). Never touches the server on port 5432.
unset PGHOST PGPORT PGDATA PGUSER PGDATABASE PGSERVICE PGSERVICEFILE PGPASSWORD PGPASSFILE PGOPTIONS PGSSLMODE PGHOSTADDR
PGBIN="${IMI_PGBIN:-$HOME/Applications/Postgres.app/Contents/Versions/18/bin}"
IMI_DEV_HOME="${IMI_DEV_HOME:-$HOME/imi-dev}"
PGDATA_DIR="$IMI_DEV_HOME/pgdata"
RUN_DIR="$IMI_DEV_HOME/run"
LOG_FILE="$IMI_DEV_HOME/postgres.log"
ENV_FILE="$IMI_DEV_HOME/.env"
IMI_PORT=5434
OS_USER=$(id -un)
MFX_PORT=5432
MFX_DATA="$HOME/Library/Application Support/Postgres"

die() { echo "$(basename "$0"): $*" >&2; exit 1; }

[ -x "$PGBIN/pg_ctl" ] || die "PostgreSQL programs not found in $PGBIN"
case "$PGDATA_DIR" in "$MFX_DATA"*) die "refusing: that is Meat Factor X's database folder" ;; esac
[ "$IMI_PORT" != "$MFX_PORT" ] || die "refusing: port 5432 belongs to Meat Factor X"

# Who is listening on a TCP port (read-only): prints "pid" or nothing.
listener_pid() { lsof -nP -iTCP:"$1" -sTCP:LISTEN -t 2>/dev/null | head -1; }
