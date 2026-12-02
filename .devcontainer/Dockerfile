# Codespace for running TriumEdits (database, queue, FFmpeg and web server in one machine).
FROM mcr.microsoft.com/devcontainers/python:1-3.11-bookworm
# The base image ships a Yarn apt source whose signing key can expire and break apt-get update.
RUN rm -f /etc/apt/sources.list.d/yarn.list \
 && apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg fonts-inter fonts-dejavu-core postgresql redis-server nginx-light \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12.12 /uv /usr/local/bin/uv
ENV PATH="/usr/lib/postgresql/15/bin:/home/vscode/.venv/bin:$PATH"
