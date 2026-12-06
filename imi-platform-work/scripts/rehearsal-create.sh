#!/bin/sh
# Real sign-in S5 (design 3.1; Louis 19 Nov 2026: "use real names" for the rehearsal). Makes the REHEARSAL database on this Mac's own IMI
# database server (port 5434; never 5432, never imi_dev, imi_practice or a test database), builds its tables, and marks it REAL, for good.
#   sh scripts/rehearsal-create.sh "<full name of the person at the keyboard>" [database name]
# The name defaults to imi_rehearsal; another name must start with imi_rehearsal_ (a throw-away check). Refuses if it exists.
# Then (each step prints what it did; nothing is mailed):
#   IMI_DB_NAME=imi_rehearsal sh scripts/run-django.sh pilot_load "<PRIVATE folder>"                      (dry run)
#   IMI_DB_NAME=imi_rehearsal sh scripts/run-django.sh pilot_load "<PRIVATE folder>" --apply --operator "<name>"
#   IMI_DB_NAME=imi_rehearsal sh scripts/run-django.sh first_account --login ... --display ... --role imi_manager   (if no manager loaded)
#   IMI_ENV=pilot IMI_REHEARSAL=1 IMI_DB_NAME=imi_rehearsal sh scripts/run-django.sh runserver 127.0.0.1:<port>   (plain http, this Mac)
# The real names live in this database only; it is not in OneDrive and not in git. Removing it later is Louis's decision.
set -eu
. "$(dirname "$0")/_db-common.sh"
HERE=$(cd "$(dirname "$0")/.." && pwd -P)
OP="${1:-}"
DB="${2:-imi_rehearsal}"
[ "$(printf %s "$OP" | tr -d ' ' | wc -c)" -ge 3 ] || die "give the FULL NAME of the person at the keyboard as the first argument"
case "$DB" in imi_rehearsal|imi_rehearsal_[a-z0-9]*) ;; *) die "refusing: the rehearsal database is imi_rehearsal (or imi_rehearsal_<x> for a check)" ;; esac
case "$DB" in *[!a-z0-9_]*) die "refusing: the name may hold only small letters, digits and _" ;; esac
[ -n "$(listener_pid "$IMI_PORT")" ] || die "the IMI database server is not running on $IMI_PORT (sh scripts/db-start.sh)"
PSQL() { "$PGBIN/psql" -X -q -At -v ON_ERROR_STOP=1 -h "$RUN_DIR" -p "$IMI_PORT" -U "$OS_USER" -d postgres "$@"; }
[ -z "$(PSQL -c "SELECT 1 FROM pg_database WHERE datname = '$DB'")" ] || die "$DB already exists; nothing was changed"
# The server's access rules (pg_hba.conf) name each database the program's account may reach. Without a line for this one the program
# cannot reach it: say so before anything is made (the access rules are changed only on the head agent's or Louis's word).
[ "$(PSQL -c "SELECT count(*) FROM pg_hba_file_rules WHERE '$DB' = ANY(database) AND 'imi_dev' = ANY(user_name)")" != "0" ] || die "the database server's access rules ($PGDATA_DIR/pg_hba.conf) have no line letting imi_dev reach $DB from 127.0.0.1. Add $DB to the host line for imi_dev (and reload the server) first; nothing was changed"
"$PGBIN/createdb" -h "$RUN_DIR" -p "$IMI_PORT" -U "$OS_USER" -O imi_dev -E UTF8 "$DB"
PSQL -c "REVOKE ALL ON DATABASE $DB FROM PUBLIC"
echo "rehearsal-create: database $DB made (owner imi_dev, port $IMI_PORT)."
IMI_ENV= IMI_DB_NAME="$DB" sh "$HERE/scripts/run-django.sh" migrate --noinput > /dev/null
echo "rehearsal-create: tables built."
IMI_ENV= IMI_DB_NAME="$DB" sh "$HERE/scripts/run-django.sh" set_database_kind real --operator "$OP"
echo "rehearsal-create: done. Next: pilot_load (dry run first), see the top of this script."
