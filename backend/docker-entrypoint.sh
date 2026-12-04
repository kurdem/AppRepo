#!/bin/sh
set -eu

# Datenbankmigrationen vor dem Start ausführen (idempotent).
if [ "${APPREPO_SKIP_MIGRATIONS:-0}" != "1" ]; then
    echo "AppRepo: führe Datenbankmigrationen aus ..."
    alembic upgrade head
fi

exec "$@"
