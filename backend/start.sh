#!/bin/sh
set -e

echo "==> Running Alembic migrations..."
alembic upgrade head

if [ "${AUTO_SEED:-true}" = "true" ]; then
    echo "==> Running idempotent seed script..."
    python scripts/seed_data.py
fi

echo "==> Starting Uvicorn on port ${PORT:-8000}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1
