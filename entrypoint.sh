#!/usr/bin/env sh
set -eu

# Basic entrypoint for Docker dev/prod-like runs.
# - Waits for Postgres if DATABASE_URL is set
# - Runs migrations
# - Optionally collects static
# - Starts the given command (default: runserver)

WAIT_SECONDS=${WAIT_SECONDS:-60}

if [ -n "${DATABASE_URL:-}" ]; then
  echo "[entrypoint] DATABASE_URL detected. Waiting for database..."

  python - <<'PY'
import os
import sys
import time
from urllib.parse import urlparse

import psycopg2

wait_seconds = int(os.environ.get("WAIT_SECONDS", "60"))
db_url = os.environ.get("DATABASE_URL")

u = urlparse(db_url)
host = u.hostname
port = u.port or 5432
name = (u.path or "").lstrip("/")
user = u.username
password = u.password

deadline = time.time() + wait_seconds
last_err = None

while time.time() < deadline:
    try:
        conn = psycopg2.connect(
            host=host,
            port=port,
            dbname=name,
            user=user,
            password=password,
            connect_timeout=3,
        )
        conn.close()
        print("[entrypoint] Database is ready")
        sys.exit(0)
    except Exception as e:
        last_err = e
        print("[entrypoint] DB not ready yet, retrying...")
        time.sleep(2)

print(f"[entrypoint] ERROR: Database not ready after {wait_seconds}s: {last_err}")
sys.exit(1)
PY
fi

# Apply migrations
echo "[entrypoint] Running migrations..."
python manage.py migrate --noinput

# Collect static if desired (commonly in prod)
if [ "${DJANGO_COLLECTSTATIC:-0}" = "1" ]; then
  echo "[entrypoint] Collecting static files..."
  python manage.py collectstatic --noinput
fi

# Start server (or any command passed to the container)
if [ "$#" -eq 0 ]; then
  echo "[entrypoint] No command provided. Starting Django runserver..."
  exec python manage.py runserver 0.0.0.0:8000
else
  echo "[entrypoint] Executing: $*"
  exec "$@"
fi