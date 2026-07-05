#!/usr/bin/env bash
set -euo pipefail

API_HOST="${API_HOST:-localhost}"
API_BASE="${API_BASE:-http://${API_HOST}:8080}"
DLQ_RUN_ID="${DLQ_RUN_ID:-dlq-proof-$(date -u +%Y%m%dT%H%M%SZ)}"

echo "Raqeeb XDR Controlled DLQ Proof"
echo "API_BASE=${API_BASE}"
echo "DLQ_RUN_ID=${DLQ_RUN_ID}"
echo

echo "== Baseline: Kafka dlq.invalid =="
BASE_KAFKA_DLQ="$(
  curl -fsS "${API_BASE}/api/pass4b/kafka/topic-visibility" \
  | python3 -c 'import sys,json
j=json.load(sys.stdin)
for t in j.get("topics", []):
    if t.get("name")=="dlq.invalid":
        print(t.get("message_count_estimate", 0))
'
)"
echo "Kafka dlq.invalid baseline=${BASE_KAFKA_DLQ}"

echo
echo "== Baseline: OpenSearch sec-dlq-000001 =="
BASE_OS_DLQ="$(
  curl -fsS "${API_BASE}/api/pass4b/opensearch/evidence-counts" \
  | python3 -c 'import sys,json
j=json.load(sys.stdin)
print(j.get("counts", {}).get("sec-dlq-000001", 0))
'
)"
echo "OpenSearch sec-dlq-000001 baseline=${BASE_OS_DLQ}"

echo
echo "== Injecting 3 controlled schema-invalid records into raw.endpoint =="
docker compose exec -T -e DLQ_RUN_ID="${DLQ_RUN_ID}" dashboard-api python - <<'PY'
import json
import os
from datetime import datetime, timezone
from confluent_kafka import Producer

run_id = os.environ["DLQ_RUN_ID"]

producer = Producer({
    "bootstrap.servers": "kafka:9092",
    "client.id": "raqeeb-dlq-proof-producer",
})

records = [
    {
        "proof_run_id": run_id,
        "data_origin": "dlq-proof",
        "source_type": "endpoint",
        "reason": "missing_event_id_demo_run_id_correlation_id_lineage_id",
        "message": "controlled schema-invalid DLQ proof record 1",
        "@timestamp": datetime.now(timezone.utc).isoformat(),
    },
    {
        "proof_run_id": run_id,
        "event_id": "",
        "demo_run_id": run_id,
        "data_origin": "dlq-proof",
        "source_type": "endpoint",
        "reason": "empty_event_id_missing_correlation_id_lineage_id",
        "message": "controlled schema-invalid DLQ proof record 2",
        "@timestamp": datetime.now(timezone.utc).isoformat(),
    },
    {
        "proof_run_id": run_id,
        "event_id": None,
        "demo_run_id": run_id,
        "data_origin": "dlq-proof",
        "correlation_id": "",
        "lineage_id": "",
        "source_type": "endpoint",
        "reason": "null_event_id_empty_correlation_lineage",
        "message": "controlled schema-invalid DLQ proof record 3",
        "@timestamp": datetime.now(timezone.utc).isoformat(),
    },
]

delivered = []

def cb(err, msg):
    if err:
        raise RuntimeError(str(err))
    delivered.append({
        "topic": msg.topic(),
        "partition": msg.partition(),
        "offset": msg.offset(),
    })

for record in records:
    producer.produce(
        "raw.endpoint",
        key=record.get("proof_run_id"),
        value=json.dumps(record).encode("utf-8"),
        callback=cb,
    )

producer.flush(10)

print(json.dumps({
    "status": "published",
    "topic": "raw.endpoint",
    "proof_run_id": run_id,
    "records_sent": len(records),
    "delivery": delivered,
}, indent=2))
PY

echo
echo "Waiting for Layer 1 normalizer..."
sleep 10

echo
echo "== Layer 1 stats =="
curl -fsS "http://localhost:8081/stats" | python3 -m json.tool || true

echo
echo "== After: Kafka dlq.invalid =="
FINAL_KAFKA_DLQ="$(
  curl -fsS "${API_BASE}/api/pass4b/kafka/topic-visibility" \
  | python3 -c 'import sys,json
j=json.load(sys.stdin)
for t in j.get("topics", []):
    if t.get("name")=="dlq.invalid":
        print(t.get("message_count_estimate", 0))
'
)"
echo "Kafka dlq.invalid final=${FINAL_KAFKA_DLQ}"
echo "Kafka dlq.invalid delta=$((FINAL_KAFKA_DLQ - BASE_KAFKA_DLQ))"

echo
echo "== After: OpenSearch sec-dlq-000001 =="
FINAL_OS_DLQ="$(
  curl -fsS "${API_BASE}/api/pass4b/opensearch/evidence-counts" \
  | python3 -c 'import sys,json
j=json.load(sys.stdin)
print(j.get("counts", {}).get("sec-dlq-000001", 0))
'
)"
echo "OpenSearch sec-dlq-000001 final=${FINAL_OS_DLQ}"
echo "OpenSearch sec-dlq-000001 delta=$((FINAL_OS_DLQ - BASE_OS_DLQ))"

echo
echo "== DLQ evidence sample =="
curl -fsS -X POST "http://localhost:9200/sec-dlq-000001/_search" \
  -H 'Content-Type: application/json' \
  -d '{
    "size": 5,
    "query": {
      "match_phrase": {
        "data_origin": "dlq-proof"
      }
    },
    "sort": [
      { "@timestamp": { "order": "desc", "unmapped_type": "date" }}
    ]
  }' | python3 -m json.tool

echo
if [ "$((FINAL_KAFKA_DLQ - BASE_KAFKA_DLQ))" -lt 3 ]; then
  echo "FAIL: Kafka DLQ did not increase by at least 3."
  exit 1
fi

if [ "$((FINAL_OS_DLQ - BASE_OS_DLQ))" -lt 3 ]; then
  echo "FAIL: OpenSearch DLQ did not increase by at least 3."
  exit 1
fi

echo "PASS: Controlled DLQ proof completed."
echo "Refresh dashboard at: http://${API_HOST}:3000"
