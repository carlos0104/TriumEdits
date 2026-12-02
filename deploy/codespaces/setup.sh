#!/usr/bin/env bash
# First-time setup of the Codespace: Python packages and the built web app.
set -euo pipefail
cd "$(dirname "$0")/../.."
uv venv /home/vscode/.venv --python 3.11
VIRTUAL_ENV=/home/vscode/.venv uv pip install --overrides backend/requirements-security.txt -r backend/requirements.txt
(cd web && npm ci && npm run build)
