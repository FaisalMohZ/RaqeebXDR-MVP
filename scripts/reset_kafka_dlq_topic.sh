#!/usr/bin/env bash
set -euo pipefail

TOPIC="${TOPIC:-dlq.invalid}"
PARTITIONS="${PARTITIONS:-1}"
REPLICATION_FACTOR="${REPLICATION_FACTOR:-1}"

CONFIRM="false"

usage() {
  cat <<USAGE
Raqeeb XDR Kafka DLQ Topic Reset

Usage:
  $0 --confirm

Environment:
  TOPIC               Default: dlq.invalid
  PARTITIONS          Default: 1
  REPLICATION_FACTOR  Default: 1

This resets only the Kafka DLQ topic.
It does not delete OpenSearch indices.
It does not reset dashboard evidence.
It does not touch SOC workflow logic.
USAGE
}

if [ "$#" -eq 0 ]; then
  usage
  exit 1
fi

for arg in "$@"; do
  case "$arg" in
    --confirm)
      CONFIRM="true"
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $arg"
      usage
      exit 1
      ;;
  esac
done

if [ "${CONFIRM}" != "true" ]; then
  echo "Aborted. Use --confirm."
  exit 1
fi

echo "============================================================"
echo "Raqeeb XDR Kafka DLQ Topic Reset"
echo "============================================================"
echo "TOPIC=${TOPIC}"
echo "PARTITIONS=${PARTITIONS}"
echo "REPLICATION_FACTOR=${REPLICATION_FACTOR}"
echo "============================================================"
echo

docker compose exec -T \
  -e TOPIC="${TOPIC}" \
  -e PARTITIONS="${PARTITIONS}" \
  -e REPLICATION_FACTOR="${REPLICATION_FACTOR}" \
  dashboard-api python - <<'PY'
import json
import os
import time
from confluent_kafka.admin import AdminClient, NewTopic

topic = os.environ["TOPIC"]
partitions = int(os.environ.get("PARTITIONS", "1"))
replication_factor = int(os.environ.get("REPLICATION_FACTOR", "1"))

admin = AdminClient({"bootstrap.servers": "kafka:9092"})

result = {
    "topic": topic,
    "deleted": False,
    "created": False,
    "partitions": partitions,
    "replication_factor": replication_factor,
    "notes": [],
}

metadata = admin.list_topics(timeout=10)

if topic in metadata.topics:
    futures = admin.delete_topics([topic], operation_timeout=15)
    try:
        futures[topic].result()
        result["deleted"] = True
    except Exception as exc:
        result["notes"].append(f"delete warning: {exc}")

    for _ in range(20):
        time.sleep(1)
        metadata = admin.list_topics(timeout=10)
        if topic not in metadata.topics:
            break
else:
    result["notes"].append("topic did not exist before reset")

futures = admin.create_topics(
    [NewTopic(topic, num_partitions=partitions, replication_factor=replication_factor)],
    operation_timeout=15,
)

try:
    futures[topic].result()
    result["created"] = True
except Exception as exc:
    if "already exists" in str(exc).lower():
        result["created"] = True
        result["notes"].append("topic already existed during create")
    else:
        raise

print(json.dumps(result, indent=2))
PY

echo
echo "Kafka DLQ topic reset completed."
