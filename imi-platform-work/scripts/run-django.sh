#!/bin/sh
# Runs the Django program's command-line tool inside the project's own Python environment (.venv).
# The private settings (database password, secret key) are read by the program itself from ~/imi-dev/.env.
# Usage: sh scripts/run-django.sh <manage.py arguments>      e.g.  test --noinput | runserver 127.0.0.1:3470
set -eu
HERE=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
[ -x "$HERE/.venv/bin/python" ] || { echo "run-django: no .venv; make it with: python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt" >&2; exit 1; }
cd "$HERE/backend"
exec "$HERE/.venv/bin/python" manage.py "$@"
