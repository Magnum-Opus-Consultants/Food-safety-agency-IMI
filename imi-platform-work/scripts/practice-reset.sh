#!/bin/sh
# PRACTICE COPY: start again from the seed. (Re)makes the database imi_practice (port 5434), runs ALL migrations, loads the two
# placeholder Morning forms (v1, then v2 published as the current form) and seeds INVENTED abattoirs, people and a few days of history
# through the program's own routes (scripts/practice_seed.py). Drops ONLY imi_practice (which this script made); never imi_dev, never
# a test database, never port 5432. Earlier caught practice mails are MOVED into a dated folder, never deleted.
# Refuses while the practice servers run (stop them first with practice-stop.sh).
set -eu
. "$(dirname "$0")/_practice-common.sh"

[ -z "$(listener_pid $PR_DJ)$(listener_pid $PR_NX)" ] || die "the practice copy is running; stop it first (scripts/practice-stop.sh)"
sh "$HERE/scripts/db-start.sh" > /dev/null || die "the IMI database server (port 5434) did not start"

# The cluster's access rules must name imi_practice (password sign-in from this Mac only, the same role as imi_dev). Added ONCE, with a
# dated backup of the file beside it; nothing else in the line or the file changes. A reload re-reads the rules (no restart, nobody cut off).
HBA="$PGDATA_DIR/pg_hba.conf"
if ! grep -Eq '^host[[:space:]]+[^[:space:]]*imi_practice' "$HBA"; then
  grep -Eq '^host[[:space:]]+imi_dev,[^[:space:]]+[[:space:]]+imi_dev[[:space:]]+127\.0\.0\.1/32[[:space:]]+scram-sha-256' "$HBA" \
    || die "the access rules in $HBA do not look as expected; not changed (add imi_practice by hand)"
  cp -p "$HBA" "$HBA.bak-$(date +%Y%m%d-%H%M%S)-before-practice"
  sed -E 's/^(host[[:space:]]+imi_dev,[^[:space:]]+)/\1,imi_practice/' "$HBA" > "$HBA.new" && mv "$HBA.new" "$HBA" && chmod 600 "$HBA"
  "$PGBIN/pg_ctl" -D "$PGDATA_DIR" reload > /dev/null || die "the database server did not re-read its access rules"
  sleep 1
  echo "practice-reset: imi_practice added to the access rules (backup beside $HBA)"
fi

echo "practice-reset: making the practice database $PR_DB again (port $IMI_PORT)"
"$PGBIN/psql" -X -q -v ON_ERROR_STOP=1 -h "$RUN_DIR" -p "$IMI_PORT" -U "$OS_USER" -d postgres <<SQL
DROP DATABASE IF EXISTS $PR_DB WITH (FORCE);
CREATE DATABASE $PR_DB OWNER imi_dev ENCODING 'UTF8';
REVOKE ALL ON DATABASE $PR_DB FROM PUBLIC;
SQL

if [ -n "$(ls -A "$PR_MAIL" 2>/dev/null | grep -v '^before-reset-' || true)" ]; then
  old="$PR_MAIL/before-reset-$(date +%Y%m%d-%H%M%S)"
  mkdir -p "$old"
  find "$PR_MAIL" -maxdepth 1 -type f -exec mv {} "$old/" \;
  echo "practice-reset: earlier practice mails moved to $old"
fi

practice_env
cd "$HERE"
sh scripts/run-django.sh migrate --noinput > "$PR_LOGS/reset-migrate.log" 2>&1 || die "migrations failed; see $PR_LOGS/reset-migrate.log"
sh scripts/run-django.sh form_load formdefs/data/RM-MORNING-v1.json --publish > "$PR_LOGS/reset-forms.log" 2>&1 || die "form v1 did not load"
sh scripts/run-django.sh form_load formdefs/data/RM-MORNING-v2.json --publish >> "$PR_LOGS/reset-forms.log" 2>&1 || die "form v2 did not load"
"$HERE/.venv/bin/python" scripts/practice_seed.py || die "the seed failed (the database is half made: run this reset again)"
echo "practice-reset: done. Start it with scripts/practice-start.sh (or the double-click file)."
