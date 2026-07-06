#!/usr/bin/env bash
set -euo pipefail

API_HOST="${API_HOST:-localhost}"
API_BASE="${API_BASE:-http://${API_HOST}:8080}"
GATEWAY_URL="${GATEWAY_URL:-http://localhost:8098}"

RESET_FIRST="${RESET_FIRST:-true}"
INCLUDE_DLQ_MALFUNCTIONS="${INCLUDE_DLQ_MALFUNCTIONS:-true}"

echo "============================================================"
echo "Raqeeb XDR Unified Fleet Demo"
echo "============================================================"
echo "API_BASE=${API_BASE}"
echo "GATEWAY_URL=${GATEWAY_URL}"
echo "RESET_FIRST=${RESET_FIRST}"
echo "INCLUDE_DLQ_MALFUNCTIONS=${INCLUDE_DLQ_MALFUNCTIONS}"
echo
echo "This single demo run covers:"
echo "  1. Valid endpoint fleet telemetry through Collector Gateway"
echo "  2. Kafka layered stream visibility"
echo "  3. OpenSearch evidence counts"
echo "  4. Detection/Risk/XAI/TI evidence"
echo "  5. SOC L1 intake"
echo "  6. Optional normalization-malfunction DLQ proof"
echo "============================================================"
echo

echo "== 1. Ensure platform topics and indices =="
bash scripts/create_topics.sh
bash scripts/create_indices.sh

if [ "${RESET_FIRST}" = "true" ]; then
  echo
  echo "== 2. Reset existing demo state =="
  printf "RESET\n" | bash scripts/reset_demo_state.sh
else
  echo
  echo "== 2. Reset skipped =="
fi

echo
echo "== 3. Start/refresh runtime services =="
docker compose up -d --build \
  kafka \
  postgres \
  opensearch \
  minio \
  collector-gateway \
  layer1-normalizer \
  layer2-enrichment \
  layer2-threat-intel \
  layer3-detection \
  layer3-risk \
  layer3-ml \
  layer3-xai \
  dashboard-api \
  dashboard-ui

echo
echo "== 4. Wait for core APIs =="
for i in $(seq 1 60); do
  if curl -fsS "${API_BASE}/health" >/dev/null 2>&1 && curl -fsS "${GATEWAY_URL}/health" >/dev/null 2>&1; then
    echo "Core APIs are reachable."
    break
  fi

  if [ "$i" -eq 60 ]; then
    echo "FAIL: core APIs did not become reachable."
    docker compose ps
    exit 1
  fi

  echo "waiting for APIs attempt=${i}"
  sleep 2
done

echo
echo "== 5. Run valid endpoint fleet through Collector Gateway =="
GATEWAY_URL="${GATEWAY_URL}" bash scripts/run_gateway_endpoint_fleet_demo_v2.sh

if [ "${INCLUDE_DLQ_MALFUNCTIONS}" = "true" ]; then
  echo
  echo "== 6. Inject normalization-malfunction records for DLQ evidence =="
  echo "Note: this currently injects malformed raw records directly into Kafka raw.endpoint."
  echo "Reason: Collector Gateway may reject malformed payloads before Layer 1 normalization."
  API_HOST="${API_HOST}" API_BASE="${API_BASE}" bash scripts/proof_dlq.sh
else
  echo
  echo "== 6. DLQ malfunction injection skipped =="
fi

echo
echo "== 7. Verify Pass4B evidence =="
API_HOST="${API_HOST}" API_BASE="${API_BASE}" bash scripts/verify_pass4b.sh

echo
echo "============================================================"
echo "Unified fleet demo completed."
echo "Dashboard: http://${API_HOST}:3000"
echo "============================================================"
