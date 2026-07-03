#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(
  cd "$(dirname "${BASH_SOURCE[0]}")/.." \
  && pwd
)"

cd "$ROOT_DIR"

GATEWAY_URL="${GATEWAY_URL:-http://localhost:8098}"
OPENSEARCH_URL="${OPENSEARCH_URL:-http://localhost:9200}"

RAW_INDEX="${RAW_INDEX:-sec-raw-events-000001}"
EVENT_INDEX="${EVENT_INDEX:-sec-events-000001}"
ALERT_INDEX="${ALERT_INDEX:-sec-alerts-000001}"
DLQ_INDEX="${DLQ_INDEX:-sec-dlq-000001}"

TMP_DIR="$(mktemp -d)"

cleanup() {
  rm -rf "$TMP_DIR"
}

trap cleanup EXIT

echo "== Collector Gateway validation =="

echo
echo "-- Static validation --"

python3 - <<'PY'
from pathlib import Path

path = Path("services/collector-gateway/app.py")

compile(
    path.read_text(encoding="utf-8"),
    str(path),
    "exec",
)

print(f"PASS syntax: {path}")
PY

docker compose --profile ingestion config \
  >"$TMP_DIR/compose.yml"

git diff --check

echo
echo "-- Health validation --"

curl -fsS "$GATEWAY_URL/health" \
  >"$TMP_DIR/health.json"

python3 - "$TMP_DIR/health.json" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    payload = json.load(handle)

if payload.get("status") != "healthy":
    raise SystemExit(
        f"ERROR: Gateway health is {payload.get('status')!r}"
    )

dependencies = payload.get("dependencies", {})

expected = {
    "kafka": "reachable",
    "opensearch": "reachable",
    "raw_index": "ready",
}

for field, expected_value in expected.items():
    actual = dependencies.get(field)

    if actual != expected_value:
        raise SystemExit(
            f"ERROR: dependency {field} expected "
            f"{expected_value!r}, received {actual!r}"
        )

print(json.dumps(payload, indent=2))
print("PASS: Gateway dependencies are healthy")
PY

curl -fsS "$GATEWAY_URL/stats" \
  >"$TMP_DIR/stats-before.json"

echo
echo "-- Accepted event validation --"

TEST_TIMESTAMP="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
TEST_SUFFIX="$(date -u +%Y%m%dT%H%M%SZ)-${RANDOM}"

cat >"$TMP_DIR/valid-event.json" <<JSON
{
  "@timestamp": "$TEST_TIMESTAMP",
  "host_name": "CGW-VALIDATION-01",
  "user_name": "validation.user",
  "source_ip": "10.255.255.10",
  "event_dataset": "system",
  "event_action": "heartbeat",
  "event_outcome": "success",
  "message": "Collector Gateway validation $TEST_SUFFIX"
}
JSON

VALID_HTTP_CODE="$(
  curl -sS \
    -o "$TMP_DIR/valid-response.json" \
    -w '%{http_code}' \
    -X POST \
    -H 'Content-Type: application/json' \
    --data-binary @"$TMP_DIR/valid-event.json" \
    "$GATEWAY_URL/v1/ingest/raw"
)"

echo "Accepted-event HTTP status: $VALID_HTTP_CODE"

python3 -m json.tool \
  "$TMP_DIR/valid-response.json"

if [ "$VALID_HTTP_CODE" != "202" ]; then
  echo "ERROR: Expected HTTP 202 for accepted event."
  exit 1
fi

INGESTION_ID="$(
  python3 - "$TMP_DIR/valid-response.json" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    payload = json.load(handle)

print(payload["ingestion_id"])
PY
)"

EVENT_ID="$(
  python3 - "$TMP_DIR/valid-response.json" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    payload = json.load(handle)

print(payload["event_id"])
PY
)"

echo "Ingestion ID: $INGESTION_ID"
echo "Event ID:     $EVENT_ID"

echo
echo "-- Raw preservation validation --"

curl -fsS \
  "$OPENSEARCH_URL/$RAW_INDEX/_doc/$INGESTION_ID" \
  >"$TMP_DIR/raw-document.json"

python3 - "$TMP_DIR/raw-document.json" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    result = json.load(handle)

if result.get("found") is not True:
    raise SystemExit("ERROR: Raw document was not found.")

source = result["_source"]

expected = {
    "delivery_state": "published",
    "publish_status": "published",
    "replay_eligible": False,
    "data_origin": "external",
    "source_type": "external",
}

for field, expected_value in expected.items():
    actual = source.get(field)

    if actual != expected_value:
        raise SystemExit(
            f"ERROR: {field} expected {expected_value!r}, "
            f"received {actual!r}"
        )

event_id = source.get("event_id", "")
demo_run_id = source.get("demo_run_id", "")
correlation_id = source.get("correlation_id", "")
lineage_id = source.get("lineage_id", "")

if not event_id.startswith("EVT-"):
    raise SystemExit("ERROR: event_id was not generated correctly.")

if not demo_run_id.startswith("external-"):
    raise SystemExit(
        "ERROR: demo_run_id compatibility value was not generated."
    )

if correlation_id != f"corr-{event_id}":
    raise SystemExit(
        "ERROR: correlation_id compatibility value is incorrect."
    )

if lineage_id != f"lin-{event_id}":
    raise SystemExit(
        "ERROR: lineage_id compatibility value is incorrect."
    )

envelope = json.loads(
    source["published_envelope_json"]
)

for field in (
    "event_id",
    "demo_run_id",
    "data_origin",
    "correlation_id",
    "lineage_id",
    "source_type",
):
    if envelope.get(field) != source.get(field):
        raise SystemExit(
            f"ERROR: Published envelope field {field} "
            "does not match preserved metadata."
        )

print(
    json.dumps(
        {
            "ingestion_id": source.get("ingestion_id"),
            "event_id": event_id,
            "demo_run_id": demo_run_id,
            "data_origin": source.get("data_origin"),
            "source_type": source.get("source_type"),
            "delivery_state": source.get("delivery_state"),
            "publish_status": source.get("publish_status"),
            "replay_eligible": source.get("replay_eligible"),
            "kafka_partition": source.get("kafka_partition"),
            "kafka_offset": source.get("kafka_offset"),
        },
        indent=2,
    )
)

print("PASS: Raw event and compatible envelope preserved")
PY

echo
echo "-- Existing pipeline validation --"

PIPELINE_FOUND=0

for attempt in $(seq 1 30); do
  cat >"$TMP_DIR/event-search.json" <<JSON
{
  "size": 5,
  "query": {
    "bool": {
      "should": [
        {
          "term": {
            "event_id.keyword": "$EVENT_ID"
          }
        },
        {
          "match_phrase": {
            "event_id": "$EVENT_ID"
          }
        }
      ],
      "minimum_should_match": 1
    }
  }
}
JSON

  HITS="$(
    curl -fsS \
      -H 'Content-Type: application/json' \
      -X POST \
      --data-binary @"$TMP_DIR/event-search.json" \
      "$OPENSEARCH_URL/$EVENT_INDEX/_search" \
      | python3 -c \
        'import json,sys; print(json.load(sys.stdin)["hits"]["total"]["value"])'
  )"

  echo "Attempt $attempt: sec-events hits=$HITS"

  if [ "$HITS" -ge 1 ]; then
    PIPELINE_FOUND=1
    break
  fi

  sleep 2
done

if [ "$PIPELINE_FOUND" -ne 1 ]; then
  echo "ERROR: Event did not reach $EVENT_INDEX."
  exit 1
fi

echo "PASS: Existing normalization/enrichment pipeline processed event"

echo
echo "-- Benign-event false-positive check --"

sleep 3

cat >"$TMP_DIR/alert-search.json" <<JSON
{
  "size": 0,
  "query": {
    "bool": {
      "should": [
        {
          "term": {
            "event_id.keyword": "$EVENT_ID"
          }
        },
        {
          "match_phrase": {
            "event_id": "$EVENT_ID"
          }
        }
      ],
      "minimum_should_match": 1
    }
  }
}
JSON

ALERT_HITS="$(
  curl -fsS \
    -H 'Content-Type: application/json' \
    -X POST \
    --data-binary @"$TMP_DIR/alert-search.json" \
    "$OPENSEARCH_URL/$ALERT_INDEX/_search" \
    | python3 -c \
      'import json,sys; print(json.load(sys.stdin)["hits"]["total"]["value"])'
)"

echo "Alerts for benign heartbeat: $ALERT_HITS"

if [ "$ALERT_HITS" -ne 0 ]; then
  echo "ERROR: Benign gateway heartbeat created an alert."
  exit 1
fi

echo "PASS: Benign validation event created no alert"

echo
echo "-- Rejected-event and DLQ validation --"

INVALID_HTTP_CODE="$(
  curl -sS \
    -o "$TMP_DIR/invalid-response.json" \
    -w '%{http_code}' \
    -X POST \
    -H 'Content-Type: application/json' \
    --data-binary '{}' \
    "$GATEWAY_URL/v1/ingest/raw"
)"

echo "Rejected-event HTTP status: $INVALID_HTTP_CODE"

python3 -m json.tool \
  "$TMP_DIR/invalid-response.json"

if [ "$INVALID_HTTP_CODE" != "422" ]; then
  echo "ERROR: Expected HTTP 422 for empty event."
  exit 1
fi

REJECTION_ID="$(
  python3 - "$TMP_DIR/invalid-response.json" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    payload = json.load(handle)

if payload.get("dlq_recorded") is not True:
    raise SystemExit(
        "ERROR: Rejected event was not recorded in DLQ."
    )

print(payload["rejection_id"])
PY
)"

curl -fsS \
  "$OPENSEARCH_URL/$DLQ_INDEX/_doc/$REJECTION_ID" \
  >"$TMP_DIR/dlq-document.json"

python3 - "$TMP_DIR/dlq-document.json" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    result = json.load(handle)

if result.get("found") is not True:
    raise SystemExit("ERROR: DLQ document was not found.")

source = result["_source"]

if source.get("delivery_state") != "rejected":
    raise SystemExit(
        "ERROR: DLQ delivery_state is incorrect."
    )

if source.get("error_code") != "invalid_event_object":
    raise SystemExit(
        "ERROR: DLQ error_code is incorrect."
    )

service_name = (
    source.get("service", {}).get("name")
)

if service_name != "collector-gateway":
    raise SystemExit(
        "ERROR: DLQ service.name is incorrect."
    )

print(
    json.dumps(
        {
            "rejection_id": source.get("rejection_id"),
            "service": source.get("service"),
            "delivery_state": source.get("delivery_state"),
            "error_code": source.get("error_code"),
            "raw_body_size": source.get("raw_body_size"),
            "raw_body_sha256": source.get("raw_body_sha256"),
        },
        indent=2,
    )
)

print("PASS: Rejected event persisted in DLQ")
PY

echo
echo "-- Statistics delta validation --"

curl -fsS "$GATEWAY_URL/stats" \
  >"$TMP_DIR/stats-after.json"

python3 - \
  "$TMP_DIR/stats-before.json" \
  "$TMP_DIR/stats-after.json" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    before = json.load(handle)["counters"]

with open(sys.argv[2], encoding="utf-8") as handle:
    after_payload = json.load(handle)

after = after_payload["counters"]

minimum_deltas = {
    "received": 2,
    "validated": 1,
    "raw_indexed": 1,
    "published": 1,
    "rejected": 1,
}

for field, minimum in minimum_deltas.items():
    delta = after.get(field, 0) - before.get(field, 0)

    if delta < minimum:
        raise SystemExit(
            f"ERROR: {field} delta expected at least "
            f"{minimum}, received {delta}"
        )

publish_failed_delta = (
    after.get("publish_failed", 0)
    - before.get("publish_failed", 0)
)

if publish_failed_delta != 0:
    raise SystemExit(
        "ERROR: publish_failed increased during healthy validation."
    )

print(json.dumps(after_payload, indent=2))
print("PASS: Collector statistics changed correctly")
PY

echo
echo "PASS: Collector Gateway end-to-end validation completed"
