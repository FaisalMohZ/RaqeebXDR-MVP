#!/usr/bin/env sh
set -eu

OS_URL="${OPENSEARCH_URL:-http://localhost:9200}"

echo "Waiting for OpenSearch at $OS_URL"
until curl -fsS "$OS_URL/_cluster/health" >/dev/null 2>&1; do
  sleep 2
done

ISM_POLICY=$(cat <<JSON
{
  "policy": {
    "description": "Raqeeb XDR basic hot phase policy",
    "default_state": "hot",
    "states": [
      {
        "name": "hot",
        "actions": [],
        "transitions": []
      }
    ]
  }
}
JSON
)

curl -sS -o /tmp/raqeeb_ism_response.txt -w "%{http_code}" -X PUT "$OS_URL/_plugins/_ism/policies/raqeeb-hot-basic" \
  -H "Content-Type: application/json" \
  -d "$ISM_POLICY" | grep -Eq "200|201|409"

INDEX_TEMPLATE=$(cat <<JSON
{
  "index_patterns": ["sec-*"],
  "priority": 100,
  "template": {
    "settings": {
      "index.number_of_shards": "1",
      "index.number_of_replicas": "0",
      "plugins.index_state_management.policy_id": "raqeeb-hot-basic"
    },
    "mappings": {
      "dynamic": "false",
      "properties": {
        "@timestamp": {"type": "date"},
        "processing_timestamp": {"type": "date"},
        "schema_version": {"type": "keyword"},
        "event_id": {"type": "keyword"},
        "alert_id": {"type": "keyword"},
        "case_id": {"type": "keyword"},
        "demo_run_id": {"type": "keyword"},
        "data_origin": {"type": "keyword"},
        "correlation_id": {"type": "keyword"},
        "lineage_id": {"type": "keyword"},
        "pipeline_stage": {"type": "keyword"},
        "source_type": {"type": "keyword"},
        "ingestion_id": {"type": "keyword"},
        "delivery_state": {"type": "keyword"},
        "publish_status": {"type": "keyword"},
        "raw_topic": {"type": "keyword"},
        "collector_service": {"type": "keyword"},
        "source_address": {"type": "keyword"},
        "replay_eligible": {"type": "boolean"},
        "raw_event_sha256": {"type": "keyword"},
        "raw_event_size": {"type": "long"},
        "raw_event_json": {"type": "text", "index": false},
        "published_envelope_json": {"type": "text", "index": false},
        "received_at": {"type": "date"},
        "updated_at": {"type": "date"},
        "published_at": {"type": "date"},
        "kafka_partition": {"type": "integer"},
        "kafka_offset": {"type": "long"},
        "last_error_code": {"type": "keyword"},
        "service": {"properties": {"name": {"type": "keyword"}}},
        "host": {"properties": {"name": {"type": "keyword"}}},
        "user": {"properties": {"name": {"type": "keyword"}}},
        "source": {"properties": {"ip": {"type": "ip"}}},
        "event": {"properties": {"dataset": {"type": "keyword"}}},
        "status": {"type": "keyword"},
        "severity": {"type": "keyword"},
        "rule_id": {"type": "keyword"},
        "risk_score": {"type": "float"}
      }
    }
  }
}
JSON
)

curl -fsS -X PUT "$OS_URL/_index_template/raqeeb-sec-template" \
  -H "Content-Type: application/json" \
  -d "$INDEX_TEMPLATE" >/dev/null

INDICES="
sec-raw-events-000001
sec-events-000001
sec-alerts-000001
sec-detections-000001
sec-risk-000001
sec-ml-000001
sec-nlp-000001
sec-xai-000001
sec-ti-matches-000001
sec-cases-000001
sec-actions-000001
sec-approvals-000001
sec-evidence-000001
sec-audit-000001
sec-governance-000001
sec-compliance-000001
sec-lifecycle-000001
sec-dlq-000001
sec-workflow-000001
sec-ml-feedback-000001
sec-suppressions-000001
sec-suppressed-000001
sec-reports-000001
sec-source-health-000001
"

for idx in $INDICES; do
  if curl -fsS -I "$OS_URL/$idx" >/dev/null 2>&1; then
    echo "OK existing $idx"
  else
    curl -fsS -X PUT "$OS_URL/$idx" >/dev/null
    echo "OK created $idx"
  fi
done

RAW_EVENTS_MAPPING=$(cat <<JSON
{
  "properties": {
    "ingestion_id": {"type": "keyword"},
    "delivery_state": {"type": "keyword"},
    "publish_status": {"type": "keyword"},
    "raw_topic": {"type": "keyword"},
    "collector_service": {"type": "keyword"},
    "source_address": {"type": "keyword"},
    "replay_eligible": {"type": "boolean"},
    "raw_event_sha256": {"type": "keyword"},
    "raw_event_size": {"type": "long"},
    "raw_event_json": {"type": "text", "index": false},
    "published_envelope_json": {"type": "text", "index": false},
    "received_at": {"type": "date"},
    "updated_at": {"type": "date"},
    "published_at": {"type": "date"},
    "kafka_partition": {"type": "integer"},
    "kafka_offset": {"type": "long"},
    "last_error_code": {"type": "keyword"}
  }
}
JSON
)

curl -fsS -X PUT "$OS_URL/sec-raw-events-000001/_mapping" \
  -H "Content-Type: application/json" \
  -d "$RAW_EVENTS_MAPPING" >/dev/null
echo "OK mapped sec-raw-events-000001 raw gateway fields"

curl -fsS "$OS_URL/_index_template/raqeeb-sec-template" >/dev/null
curl -fsS "$OS_URL/_cat/indices/sec-*?v"
