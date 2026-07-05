#!/usr/bin/env bash
set -euo pipefail

API_HOST="${API_HOST:-localhost}"
API_BASE="${API_BASE:-http://${API_HOST}:8080}"

echo "Raqeeb XDR Pass4B Verification"
echo "API_BASE=${API_BASE}"
echo

echo "== Dashboard API health =="
curl -fsS "${API_BASE}/health" | python3 -m json.tool
echo

echo "== Kafka Topic Visibility =="
curl -fsS "${API_BASE}/api/pass4b/kafka/topic-visibility" | python3 -m json.tool
echo

echo "== OpenSearch Evidence Counts =="
curl -fsS "${API_BASE}/api/pass4b/opensearch/evidence-counts" | python3 -m json.tool
echo

echo "== Collector Gateway Visibility =="
curl -fsS "${API_BASE}/api/pass4b/collector-gateway/visibility" | python3 -m json.tool
echo

echo "== Ingestion Funnel =="
curl -fsS "${API_BASE}/api/pass4b/ingestion/funnel" | python3 -m json.tool
echo

echo "== SOC Queue Reconciliation =="
curl -fsS "${API_BASE}/api/pass4b/soc/queue-reconciliation" | python3 -m json.tool
echo

echo "Verification complete."
