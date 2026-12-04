#!/usr/bin/env bash
# Starts the whole development environment in one command: Postgres (Docker), Django
# (8030), Vite (5175). Ctrl+C stops the two servers; the database keeps running.
set -euo pipefail
cd "$(dirname "$0")/.."

[[ -f .env ]] || { cp .env.example .env; echo ".env created from .env.example"; }

docker compose up -d db
until docker compose exec -T db pg_isready -U chess -d chess >/dev/null 2>&1; do sleep 1; done

export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
[[ -s "$NVM_DIR/nvm.sh" ]] && . "$NVM_DIR/nvm.sh" && nvm use 22 >/dev/null
unset VIRTUAL_ENV

(cd backend && uv sync -q && uv run python manage.py migrate --noinput)
# Local account dev / dev, only when the database has no account at all.
(cd backend && uv run python manage.py shell -v0 -c "from django.contrib.auth.models import User; User.objects.exists() or User.objects.create_superuser('dev', password='dev')")
# Native Stockfish for the batch analysis; without it the app works, minus that analysis.
[[ -x backend/.tools/stockfish/stockfish ]] || (cd backend && uv run python scripts/fetch_stockfish.py) || true
[[ -d frontend/node_modules ]] || (cd frontend && npm install)

trap 'kill 0' EXIT INT TERM
(cd backend && uv run python manage.py runserver 8030) &
(cd frontend && npm run dev) &
echo
echo "  App: http://localhost:5175   API: http://localhost:8030/api/docs   Admin: http://localhost:8030/admin/"
echo "  Local account: dev / dev (created if the database had none)"
echo
wait
