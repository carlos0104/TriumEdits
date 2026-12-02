#!/usr/bin/env bash
# Starts TriumEdits in the background each time the Codespace starts. Log: /tmp/triumedits.log
set -uo pipefail
cd "$(dirname "$0")/../.."
[ -d web/dist ] || (cd web && npm run build)
pkill -f "trium.jobs.celery_app" 2>/dev/null; pkill -f "uvicorn app.asgi" 2>/dev/null; pkill nginx 2>/dev/null; true
setsid nohup bash deploy/hf/start.sh > /tmp/triumedits.log 2>&1 < /dev/null &
for _ in $(seq 1 60); do
  if curl -fs http://127.0.0.1:7860/api/v2/health > /dev/null; then
    echo "TriumEdits pronto na porta 7860."
    exit 0
  fi
  sleep 2
done
echo "TriumEdits ainda não respondeu; veja /tmp/triumedits.log" >&2
