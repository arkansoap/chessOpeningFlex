#!/usr/bin/env bash
# Deploys or updates ChessOpeningFlex on the server.
#
# Run from the root of the repository cloned on the server:
#   scripts/deploy.sh            # git pull + build + migrations + restart
#   scripts/deploy.sh --no-pull  # same without git pull (deploys the local state)
#
# First deployment: the script creates .env from .env.example and the htpasswd file when
# they are missing, then stops so that you complete them. See docs/DEPLOY.md.

set -euo pipefail
cd "$(dirname "$0")/.."

COMPOSE="docker compose -f docker-compose.prod.yml"
PULL=1
[[ "${1:-}" == "--no-pull" ]] && PULL=0

log() { printf '\n\033[1;34m▶ %s\033[0m\n' "$*"; }
die() { printf '\n\033[1;31m✖ %s\033[0m\n' "$*" >&2; exit 1; }

command -v docker >/dev/null || die "docker not found"
docker compose version >/dev/null 2>&1 || die "docker compose (v2) not found"

if [[ ! -f .env ]]; then
  cp .env.example .env
  secret=$(python3 -c 'import secrets;print(secrets.token_urlsafe(50))' 2>/dev/null || openssl rand -base64 48 | tr -d '\n=/+')
  pgpass=$(openssl rand -hex 16)
  sed -i "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=${secret}|; s|^DJANGO_DEBUG=.*|DJANGO_DEBUG=0|; s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=${pgpass}|; s|^DATABASE_URL=.*|# DATABASE_URL is set by docker-compose.prod.yml|" .env
  die ".env created with generated secrets. Fill in DJANGO_ALLOWED_HOSTS and DJANGO_CSRF_TRUSTED_ORIGINS (and WEB_PORT if needed), then run again."
fi

if [[ ! -f docker/htpasswd ]]; then
  read -rp "User name for the access to /admin/: " user
  read -rsp "Password: " pass; echo
  mkdir -p docker
  printf '%s:%s\n' "$user" "$(openssl passwd -apr1 "$pass")" > docker/htpasswd
  # 644: the nginx of the container runs as another user and must be able to read the
  # file (it only holds a hashed password).
  chmod 644 docker/htpasswd
  log "docker/htpasswd created for '$user'"
fi

if [[ $PULL -eq 1 ]]; then
  log "git pull"
  git pull --ff-only
fi

log "Building the images"
$COMPOSE build --pull

# Migrations before the restart, in a throwaway container of the new image: the new code
# never runs on the old schema (which would mean 500 errors while migrating). For those
# few seconds the old code sees the new schema, which it bears as long as migrations only
# add. A migration that removes or renames a column still read by the old code is
# deployed in two steps.
log "Migrations"
$COMPOSE run --rm -T backend python manage.py migrate --noinput

log "Starting"
$COMPOSE up -d --remove-orphans

log "Checking"
port=$(grep -E '^WEB_PORT=' .env | cut -d= -f2); port=${port:-8021}
for _ in $(seq 1 15); do
  if curl -fsS "http://localhost:${port}/api/health" >/dev/null 2>&1; then
    printf '\033[1;32m✔ Online on http://localhost:%s\033[0m\n' "$port"
    $COMPOSE ps
    # Without an account the app stays closed: nobody can sign in. The password is typed
    # by hand, it goes neither through a file nor through this script.
    if ! $COMPOSE exec -T backend python manage.py shell -v0 -c "import sys; from django.contrib.auth.models import User; sys.exit(not User.objects.filter(is_active=True).exists())"; then
      printf '\n\033[1;33m! No account yet: create yours to be able to sign in:\033[0m\n'
      printf '  %s exec backend python manage.py createsuperuser\n' "$COMPOSE"
    fi
    exit 0
  fi
  sleep 2
done
$COMPOSE logs --tail=50 backend web
die "The API does not answer on /api/health"
