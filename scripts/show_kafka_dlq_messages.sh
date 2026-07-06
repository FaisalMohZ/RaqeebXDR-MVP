#!/usr/bin/env bash
set -euo pipefail

TOPIC="${TOPIC:-dlq.invalid}"
MAX_RECORDS="${MAX_RECORDS:-20}"
POLL_SECONDS="${POLL_SECONDS:-8}"

echo "============================================================"
echo "Raqeeb XDR Kafka DLQ Message Viewer"
echo "============================================================"
echo "TOPIC=${TOPIC}"
echo "MAX_RECORDS=${MAX_RECORDS}"
echo "POLL_SECONDS=${POLL_SECONDS}"
echo "============================================================"
echo

docker compose exec -T \
  -e TOPIC="${TOPIC}" \
  -e MAX_RECORDS="${MAX_RECORDS}" \
  -e POLL_SECONDS="${POLL_SECONDS}" \
  dashboard-api python - <<'PY'
import json
import os
import time
from uuid import uuid4
from confluent_kafka import Consumer, KafkaException

topic = os.environ.get("TOPIC", "dlq.invalid")
max_records = int(os.environ.get("MAX_RECORDS", "20"))
poll_seconds = int(os.environ.get("POLL_SECONDS", "8"))

consumer = Consumer({
    "bootstrap.servers": "kafka:9092",
    "group.id": f"raqeeb-dlq-viewer-{uuid4()}",
    "auto.offset.reset": "earliest",
    "enable.auto.commit": False,
})

consumer.subscribe([topic])

records = []
deadline = time.time() + poll_seconds

try:
    while time.time() < deadline and len(records) < max_records:
        msg = consumer.poll(1.0)
        if msg is None:
            continue
        if msg.error():
            raise KafkaException(msg.error())

        raw = msg.value().decode("utf-8", errors="replace")
        try:
            value = json.loads(raw)
        except Exception:
            value = {"raw": raw}

        records.append({
            "topic": msg.topic(),
            "partition": msg.partition(),
            "offset": msg.offset(),
            "event_id": value.get("event_id"),
            "demo_run_id": value.get("demo_run_id"),
            "data_origin": value.get("data_origin"),
            "pipeline_stage": value.get("pipeline_stage"),
            "source_type": value.get("source_type"),
            "status": value.get("status"),
            "reason": value.get("reason"),
            "raw_preview": value.get("raw_preview"),
        })
finally:
    consumer.close()

print(json.dumps({
    "topic": topic,
    "records_returned": len(records),
    "records": records,
}, indent=2))
PY
