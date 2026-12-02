# syntax=docker/dockerfile:1
# TriumEdits in one container, for a free Hugging Face Space (Docker SDK, CPU basic).
# The Space holds only this file and README.md; the code is cloned from GitHub at build time.
# If the GitHub repo is private, add a Space secret GITHUB_TOKEN (read-only token for the repo).
# Database, queue, API, worker and web server all run here (see start.sh).
# To pick up new code: Space settings > "Factory rebuild".

FROM node:22-bookworm-slim AS web
ARG REPO=https://github.com/carlos0104/TriumEdits.git
ARG REF=main
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
RUN --mount=type=secret,id=GITHUB_TOKEN,mode=0444,required=false \
    if [ -s /run/secrets/GITHUB_TOKEN ]; then \
      REPO="https://x-access-token:$(cat /run/secrets/GITHUB_TOKEN)@${REPO#https://}"; \
    fi; \
    git clone --depth 1 --branch "$REF" "$REPO" /src && rm -rf /src/.git
WORKDIR /src/web
RUN npm ci && npm run build

FROM python:3.11-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg fonts-inter fonts-dejavu-core postgresql redis-server nginx-light ca-certificates \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12.12 /uv /usr/local/bin/uv

# Hugging Face runs the container as user 1000.
RUN useradd -m -u 1000 user
COPY --from=web --chown=user /src/backend /app/backend
COPY --from=web --chown=user /src/deploy/hf /app/deploy
COPY --from=web --chown=user /src/web/dist /app/web
WORKDIR /app/backend
RUN uv pip install --system --no-cache --overrides requirements-security.txt -r requirements.txt

USER user
ENV PATH="/usr/lib/postgresql/15/bin:$PATH" \
    PYTHONPATH=/app/backend \
    PYTHONUNBUFFERED=1 \
    TRIUM_DATA=/tmp/trium \
    TRIUM_COOKIE_SECURE=true \
    TRIUM_COOKIE_SAMESITE=none \
    TRIUM_WHISPER_MODEL=base
EXPOSE 7860
CMD ["bash", "/app/deploy/start.sh"]
