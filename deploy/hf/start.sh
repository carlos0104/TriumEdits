#!/usr/bin/env bash
# Starts everything TriumEdits needs inside one container (Hugging Face Space).
# Data lives in $TRIUM_DATA and is lost when the Space restarts (free Spaces have no disk).
set -euo pipefail

DATA="${TRIUM_DATA:-/tmp/trium}"
mkdir -p "$DATA"/{pg,storage,models,nginx,run}
export TRIUM_DATABASE_URL="postgresql+psycopg://trium@/trium?host=$DATA/run"
export TRIUM_REDIS_URL="redis://127.0.0.1:6379/0"
export TRIUM_STORAGE_ROOT="$DATA/storage"
export TRIUM_MODELS_DIR="$DATA/models"
export HF_HOME="$DATA/models/hf"

echo "== banco de dados"
if [ ! -s "$DATA/pg/PG_VERSION" ]; then
  initdb -D "$DATA/pg" -U trium --auth=trust -E UTF8 --locale=C.UTF-8 >/dev/null
fi
pg_ctl -D "$DATA/pg" -l "$DATA/pg.log" -w \
  -o "-c listen_addresses='' -c unix_socket_directories='$DATA/run' -c shared_buffers=128MB" start
createdb -h "$DATA/run" -U trium trium 2>/dev/null || true

echo "== fila"
redis-server --port 6379 --bind 127.0.0.1 --save "" --appendonly no --dir "$DATA" --daemonize yes

cd /app/backend
echo "== migrações e conta"
alembic upgrade head
python -m trium.cli ensure-admin

echo "== serviços"
celery -A trium.jobs.celery_app worker --loglevel=INFO --queues=default,render --concurrency=2 &
uvicorn app.asgi:app --host 127.0.0.1 --port 8080 --proxy-headers --forwarded-allow-ips=127.0.0.1 &
sed "s#__DATA__#$DATA#g" /app/deploy/nginx.conf > "$DATA/nginx/nginx.conf"
nginx -c "$DATA/nginx/nginx.conf" -g "daemon off;" &

# If any of them stops, stop the container so Hugging Face restarts it.
wait -n
echo "Um serviço parou; reiniciando o Space." >&2
exit 1
