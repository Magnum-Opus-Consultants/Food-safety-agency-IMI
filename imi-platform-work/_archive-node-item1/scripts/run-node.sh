#!/bin/sh
# Runs Node with the settings from the private env file (never from the repository).
# Usage: sh scripts/run-node.sh <node arguments>
set -eu
ENVF="${IMI_ENV_FILE:-$HOME/imi-dev/.env}"
if [ ! -f "$ENVF" ]; then
  echo "run-node: settings file not found: $ENVF (create it with scripts/db-create.sh)" >&2
  exit 1
fi
exec node --env-file="$ENVF" "$@"
