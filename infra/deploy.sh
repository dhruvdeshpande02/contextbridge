#!/usr/bin/env bash
# Run from inside the contextbridge repo directory on the server.
# Syncs to the latest committed code and restarts the Docker stack.
#
# Topology reminder: nginx runs on the HOST (not in Docker), terminates TLS on
# :443 for contextbridge.dhruvdeshpande.in, and reverse-proxies to this stack on
# localhost (see nginx/contextbridge.conf). The containers therefore only need to
# listen on 127.0.0.1 — docker-compose.yml binds them there.
set -euo pipefail

if [ ! -f .env ]; then
  echo "ERROR: .env not found. Copy .env.prod.example to .env and fill in real values first."
  exit 1
fi

echo "==> Syncing to origin/main (discards any local edits on the box)..."
git fetch origin main
git reset --hard origin/main

echo "==> Building and starting containers..."
docker compose up -d --build --remove-orphans

echo "==> Waiting for DB to be healthy..."
for i in $(seq 1 20); do
  if docker compose exec -T db pg_isready -U "$(grep POSTGRES_USER .env | cut -d= -f2)" >/dev/null 2>&1; then
    echo "    DB ready."
    break
  fi
  echo "    Waiting... ($i/20)"
  sleep 3
done

echo "==> Running database migrations..."
docker compose exec -T api alembic upgrade head

echo "==> Deploy complete. Health check..."
sleep 2
curl -sf http://localhost:8000/health && echo " API OK" || echo " WARNING: health check failed — check: docker compose logs api"

echo "==> Reminder: if you changed nginx/contextbridge.conf, make the same change"
echo "    in /etc/nginx/sites-available/contextbridge and reload:  sudo nginx -t && sudo systemctl reload nginx"
