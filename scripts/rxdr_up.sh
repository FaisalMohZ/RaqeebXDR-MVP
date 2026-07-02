#!/usr/bin/env sh
set -eu

# Raqeeb XDR bootstrap helper.
# Usage:
#   sh scripts/rxdr_up.sh
# Optional:
#   RXDR_PROJECT=raqeebxdr_github_test sh scripts/rxdr_up.sh

compose() {
  if [ -n "${RXDR_PROJECT:-}" ]; then
    docker compose -p "$RXDR_PROJECT" "$@"
  else
    docker compose "$@"
  fi
}

echo "== Starting Raqeeb XDR stack =="
compose up -d --build

echo
echo "== Waiting briefly for core services =="
sleep 8

echo
echo "== Creating Kafka topics =="
RXDR_PROJECT="${RXDR_PROJECT:-}" sh scripts/create_topics.sh

echo
echo "== Stack status =="
compose ps

echo
echo "== API health =="
curl -fsS http://localhost:8080/health || true

echo
echo
echo "Raqeeb XDR UI:"
echo "  http://localhost:3000"
echo
echo "If running on a server, open:"
echo "  http://SERVER-IP:3000"
