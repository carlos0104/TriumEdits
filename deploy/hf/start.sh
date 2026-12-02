#!/usr/bin/env bash
# Starts everything TriumEdits needs inside one container: a Hugging Face Space or a
# GitHub Codespace. Data lives in $TRIUM_DATA (lost on restart in a free Space; kept in a Codespace).
set -euo pipefail

APP="${TRIUM_APP_ROOT:-/app}"          # holds backend/, and the built site in $WEB
WEB="${TRIUM_WEB_ROOT:-$APP/web}"
DEPLOY="$(cd "$(dirname "$0")" && pwd)"
DATA="${TRIUM_DATA:-/tmp/trium}"
mkdir -p "$DATA"/{pg,storage,models,nginx,run}
export TRIUM_DATABASE_URL="postgresql+psycopg://trium@/trium?host=$DATA/run"
export TRIUM_REDIS_URL="redis://127.0.0.1:6379/0"
export TRIUM_STORAGE_ROOT="$DATA/storage"
export TRIUM_MODELS_DIR="$DATA/models"
export HF_HOME="$DATA/models/hf"
# The browser reaches the app over HTTPS through the host's proxy; accept that address.
# Codespaces does not always pass its name to startup commands; it is also kept in this file.
CS_ENV=/workspaces/.codespaces/shared/.env
if [ -z "${CODESPACE_NAME:-}" ] && [ -r "$CS_ENV" ]; then
  CODESPACE_NAME="$(sed -n 's/^CODESPACE_NAME=//p' "$CS_ENV" | tr -d '"\r')"
  GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN="${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-$(sed -n 's/^GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN=//p' "$CS_ENV" | tr -d '"\r')}"
fi
if [ -n "${SPACE_HOST:-}" ]; then
  export CORS_ALLOWED_ORIGINS="https://${SPACE_HOST}"
elif [ -n "${CODESPACE_NAME:-}" ]; then
  export CORS_ALLOWED_ORIGINS="https://${CODESPACE_NAME}-7860.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
fi
echo "== endereço aceito: ${CORS_ALLOWED_ORIGINS:-(mesmo endereço do pedido)}"

echo "== banco de dados"
# A pid file left by an abrupt stop blocks the start; remove it only if no server is running.
if [ -f "$DATA/pg/postmaster.pid" ] && ! pg_ctl -D "$DATA/pg" status > /dev/null 2>&1; then
  rm -f "$DATA/pg/postmaster.pid"
fi
if [ ! -s "$DATA/pg/PG_VERSION" ]; then
  initdb -D "$DATA/pg" -U trium --auth=trust -E UTF8 --locale=C.UTF-8 >/dev/null
fi
pg_ctl -D "$DATA/pg" status > /dev/null 2>&1 || pg_ctl -D "$DATA/pg" -l "$DATA/pg.log" -w \
  -o "-c listen_addresses='' -c unix_socket_directories='$DATA/run' -c shared_buffers=128MB" start
createdb -h "$DATA/run" -U trium trium 2>/dev/null || true

echo "== fila"
redis-cli -p 6379 ping > /dev/null 2>&1 || redis-server --port 6379 --bind 127.0.0.1 --save "" --appendonly no --dir "$DATA" --daemonize yes

cd "$APP/backend"
echo "== migrações e conta"
alembic upgrade head
python -m trium.cli ensure-admin

echo "== serviços"
celery -A trium.jobs.celery_app worker --loglevel=INFO --queues=default,render --concurrency=2 &
uvicorn app.asgi:app --host 127.0.0.1 --port 8080 --proxy-headers --forwarded-allow-ips=127.0.0.1 &
sed -e "s#__DATA__#$DATA#g" -e "s#__WEB__#$WEB#g" "$DEPLOY/nginx.conf" > "$DATA/nginx/nginx.conf"
nginx -c "$DATA/nginx/nginx.conf" -g "daemon off;" &

# If any of them stops, stop the container so Hugging Face restarts it.
wait -n
echo "Um serviço parou; reinicie o Space/Codespace." >&2
exit 1
