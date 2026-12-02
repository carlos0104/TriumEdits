#!/usr/bin/env bash
# Starts (or restarts) TriumEdits in the background. Log: /tmp/triumedits.log
set -uo pipefail
cd "$(dirname "$0")/../.."
# Build the web app if it is missing or older than its source (after a git pull).
if [ ! -f web/dist/index.html ] || [ -n "$(find web/src web/index.html -newer web/dist/index.html -print -quit)" ]; then
  (cd web && npm run build)
fi

# Stop a previous run and wait until it is really gone, so the new one does not
# find the ports busy (and the health check below does not answer from the old one).
stop_old() { pkill "$@" -f "deploy/hf/start.sh"; pkill "$@" -f "trium.jobs.celery_app"; pkill "$@" -f "uvicorn app.asgi"; pkill "$@" -x nginx; }
stop_old 2>/dev/null
for i in $(seq 1 30); do
  pgrep -f "uvicorn app.asgi|trium.jobs.celery_app" > /dev/null || pgrep -x nginx > /dev/null || break
  [ "$i" = 15 ] && stop_old -9 2>/dev/null
  sleep 1
done

setsid nohup bash deploy/hf/start.sh > /tmp/triumedits.log 2>&1 < /dev/null &
for _ in $(seq 1 90); do
  if curl -fs http://127.0.0.1:7860/api/v2/health > /dev/null; then
    origin="$(sed -n 's/^== endereço aceito: //p' /tmp/triumedits.log | tail -1)"
    # A login with a wrong password must answer 401 (not 403) for the browser's address.
    # Test both the public address and the one the Codespaces proxy rewrites it to.
    code=401
    for o in "$origin" "https://localhost:7860"; do
      c="$(curl -s -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:7860/api/v2/auth/login \
        -H "Origin: $o" -H "x-trium-csrf: 1" -H 'content-type: application/json' \
        -d '{"email":"teste@teste.invalid","password":"senha-errada-de-teste"}')"
      [ "$c" = 401 ] || code="$c"
    done
    echo "Endereço do app: $origin"
    if [ "$code" = 401 ]; then
      echo "TriumEdits pronto na porta 7860. Login liberado para esse endereço."
    else
      echo "TriumEdits subiu, mas o teste de login respondeu $code. Veja /tmp/triumedits.log" >&2
    fi
    exit 0
  fi
  sleep 2
done
echo "TriumEdits ainda não respondeu; veja /tmp/triumedits.log" >&2
exit 1
