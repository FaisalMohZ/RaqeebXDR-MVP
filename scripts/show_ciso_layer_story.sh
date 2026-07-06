#!/usr/bin/env bash
set -euo pipefail

API_HOST="${API_HOST:-localhost}"
API_BASE="${API_BASE:-http://${API_HOST}:8080}"
OS_URL="${OS_URL:-http://localhost:9200}"

echo "============================================================"
echo "Raqeeb XDR CISO Layer-by-Layer Evidence Story"
echo "============================================================"
echo "API_BASE=${API_BASE}"
echo "OS_URL=${OS_URL}"
echo "============================================================"
echo

echo "LAYER 0 - Platform health"
echo "Purpose: prove the control plane API is reachable."
curl -fsS "${API_BASE}/health" | python3 -m json.tool
echo

echo "LAYER 1 - Collector Gateway"
echo "Purpose: prove gateway is healthy, raw index is ready, Kafka is reachable, and raw telemetry preservation is enabled."
curl -fsS "${API_BASE}/api/pass4b/collector-gateway/visibility" | python3 -m json.tool
echo

echo "LAYER 2 - Kafka Stream Visibility"
echo "Purpose: prove raw, normalized, enriched, alert, DLQ, and ML topics exist."
curl -fsS "${API_BASE}/api/pass4b/kafka/topic-visibility" | python3 -m json.tool
echo

echo "LAYER 3 - Layer 1 Normalization Service"
echo "Purpose: prove raw events were seen, valid events normalized, and malformed events rejected to DLQ."
curl -fsS "http://localhost:8081/stats" | python3 -m json.tool || true
echo

echo "LAYER 4 - Layer 2 Enrichment Service"
echo "Purpose: prove normalized events were enriched and routed forward."
curl -fsS "http://localhost:8082/stats" | python3 -m json.tool || true
echo

echo "LAYER 5 - Layer 2 Threat Intelligence Service"
echo "Purpose: prove threat intel matching is active or reachable."
curl -fsS "http://localhost:8083/stats" | python3 -m json.tool || true
echo

echo "LAYER 6 - Layer 3 Detection Service"
echo "Purpose: prove enriched events generated detections and alerts."
curl -fsS "http://localhost:8084/stats" | python3 -m json.tool || true
echo

echo "LAYER 7 - Layer 3 Risk Service"
echo "Purpose: prove alerts were risk-scored and XAI evidence was generated."
curl -fsS "http://localhost:8085/stats" | python3 -m json.tool || true
echo

echo "LAYER 8 - Evidence Store Counts"
echo "Purpose: prove OpenSearch contains current searchable evidence for raw, events, alerts, detections, risk, XAI, TI, and DLQ."
curl -fsS "${API_BASE}/api/pass4b/opensearch/evidence-counts" | python3 -m json.tool
echo

echo "LAYER 9 - Ingestion Funnel"
echo "Purpose: prove end-to-end conversion from raw telemetry to normalized events, alerts, SOC intake, and DLQ."
curl -fsS "${API_BASE}/api/pass4b/ingestion/funnel" | python3 -m json.tool
echo

echo "LAYER 10 - SOC Queue Reconciliation"
echo "Purpose: prove generated alerts enter SOC L1 without changing legacy SOC workflow logic."
curl -fsS "${API_BASE}/api/pass4b/soc/queue-reconciliation" | python3 -m json.tool
echo

echo "LAYER 11 - Latest Alerts"
echo "Purpose: show real generated alerts, MITRE mapping, risk, host/user/source, and rule IDs."
curl -fsS -X POST "${OS_URL}/sec-alerts-000001/_search" \
  -H 'Content-Type: application/json' \
  -d '{
    "size": 8,
    "_source": [
      "@timestamp",
      "alert_id",
      "display_id",
      "rule_id",
      "rule_name",
      "severity",
      "risk_score",
      "risk_band",
      "priority",
      "mitre",
      "host",
      "user",
      "source",
      "event_count",
      "data_origin"
    ],
    "sort": [
      { "@timestamp": { "order": "desc", "unmapped_type": "date" }}
    ]
  }' | python3 -m json.tool
echo

echo "LAYER 12 - Kafka DLQ Message Details"
echo "Purpose: prove malformed records exist in Kafka DLQ with rejection reason and raw preview."
bash scripts/show_kafka_dlq_messages.sh
echo

echo "LAYER 13 - OpenSearch DLQ Evidence"
echo "Purpose: prove the same rejected telemetry is searchable for analyst investigation and audit."
curl -fsS -X POST "${OS_URL}/sec-dlq-000001/_search" \
  -H 'Content-Type: application/json' \
  -d '{
    "size": 5,
    "_source": [
      "@timestamp",
      "event_id",
      "demo_run_id",
      "data_origin",
      "pipeline_stage",
      "source_type",
      "status",
      "reason",
      "raw_preview"
    ],
    "sort": [
      { "@timestamp": { "order": "desc", "unmapped_type": "date" }}
    ]
  }' | python3 -m json.tool
echo

echo "============================================================"
echo "CISO evidence story completed."
echo "Dashboard: http://${API_HOST}:3000"
echo "============================================================"
