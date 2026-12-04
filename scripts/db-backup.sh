#!/usr/bin/env bash
# Saves the production database to dumps/chess_<date>.sql.gz (to run on the server).
# Restore: gunzip -c dumps/chess_X.sql.gz | docker compose -f docker-compose.prod.yml exec -T db psql -U chess chess
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p dumps
file="dumps/chess_$(date +%Y%m%d_%H%M).sql.gz"
docker compose -f docker-compose.prod.yml exec -T db pg_dump -U chess --clean --if-exists chess | gzip > "$file"
echo "→ $file ($(du -h "$file" | cut -f1))"
