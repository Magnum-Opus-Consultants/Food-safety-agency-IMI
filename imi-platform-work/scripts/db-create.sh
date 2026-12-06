#!/bin/sh
# ONE-TIME: make the new, separate IMI database server in ~/imi-dev (port 5434, this Mac only),
# the database imi_dev, the role imi_dev, and the private settings file ~/imi-dev/.env (mode 600).
# Refuses if anything of the kind already exists. Never prints the password. Never touches port 5432.
set -eu
. "$(dirname "$0")/_db-common.sh"
HERE=$(cd "$(dirname "$0")/.." && pwd -P)

[ ! -e "$PGDATA_DIR" ] || die "$PGDATA_DIR already exists; nothing was changed"
[ ! -e "$ENV_FILE" ] || die "$ENV_FILE already exists; nothing was changed"
[ -z "$(listener_pid "$IMI_PORT")" ] || die "port $IMI_PORT is already in use; nothing was changed"
[ -f "$HERE/db/pg_hba.conf.template" ] && [ -f "$HERE/db/postgresql.conf.template" ] || die "templates missing in $HERE/db"

umask 077
mkdir -p "$IMI_DEV_HOME" "$RUN_DIR"
chmod 700 "$IMI_DEV_HOME" "$RUN_DIR"

PASS=$(openssl rand -hex 24)
printf '%s\n' \
  "IMI_DB_HOST=127.0.0.1" "IMI_DB_PORT=$IMI_PORT" "IMI_DB_NAME=imi_dev" "IMI_DB_USER=imi_dev" \
  "IMI_DB_PASSWORD=$PASS" "IMI_HTTP_HOST=127.0.0.1" "IMI_HTTP_PORT=3470" > "$ENV_FILE.new"
chmod 600 "$ENV_FILE.new"

"$PGBIN/initdb" -D "$PGDATA_DIR" -U "$OS_USER" -E UTF8 --locale=en_US.UTF-8 \
  --auth-local=peer --auth-host=scram-sha-256 > "$IMI_DEV_HOME/initdb.log" 2>&1 || die "initdb failed; see $IMI_DEV_HOME/initdb.log"

sed "s|@OSUSER@|$OS_USER|g" "$HERE/db/pg_hba.conf.template" > "$PGDATA_DIR/pg_hba.conf"
sed "s|@RUN_DIR@|$RUN_DIR|g" "$HERE/db/postgresql.conf.template" >> "$PGDATA_DIR/postgresql.conf"

"$PGBIN/pg_ctl" -D "$PGDATA_DIR" -l "$LOG_FILE" -w -t 60 start > /dev/null || die "the new server did not start; see $LOG_FILE"

# The password goes in through standard input, so it never appears in a process list.
"$PGBIN/psql" -X -q -v ON_ERROR_STOP=1 -h "$RUN_DIR" -p "$IMI_PORT" -U "$OS_USER" -d postgres <<SQL
CREATE ROLE imi_dev LOGIN NOSUPERUSER CREATEDB NOCREATEROLE NOREPLICATION PASSWORD '$PASS';
CREATE DATABASE imi_dev OWNER imi_dev ENCODING 'UTF8';
REVOKE ALL ON DATABASE imi_dev FROM PUBLIC;
SQL

mv "$ENV_FILE.new" "$ENV_FILE"
echo "db-create: done. New server in $PGDATA_DIR on 127.0.0.1:$IMI_PORT (running now); database imi_dev, role imi_dev."
echo "db-create: private settings written to $ENV_FILE (mode 600). Stop it with scripts/db-stop.sh; start it with scripts/db-start.sh."
