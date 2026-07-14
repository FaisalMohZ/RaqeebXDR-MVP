#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

docker compose \
  -f docker-compose.yml \
  -f docker-compose.storage-response.yml \
  run --rm \
  --entrypoint python \
  archive-worker \
  /app/archive_artifacts.py governance
