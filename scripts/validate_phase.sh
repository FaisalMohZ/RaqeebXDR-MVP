#!/usr/bin/env bash
set -euo pipefail

DEMO_RUN_ID="${1:-${DEMO_RUN_ID:-}}"

if [ -z "${DEMO_RUN_ID}" ]; then
  if [ -f /tmp/raqeeb_phase10_demo_run_id.txt ]; then
    DEMO_RUN_ID="$(cat /tmp/raqeeb_phase10_demo_run_id.txt)"
  else
    echo "FAIL: DEMO_RUN_ID not supplied and /tmp/raqeeb_phase10_demo_run_id.txt not found"
    exit 1
  fi
fi

echo "== Validate Phase 10 demo =="
echo "DEMO_RUN_ID=${DEMO_RUN_ID}"

echo "== 1. Validate services =="
curl -fsS http://localhost:8080/health | python3 -m json.tool >/tmp/phase10_validate_dashboard_api_health.json
curl -fsS http://localhost:8096/health | python3 -m json.tool | tee /tmp/phase10_validate_endpoint_health.json
curl -fsS http://localhost:3000/ >/tmp/phase10_validate_dashboard.html

grep -q "Raqeeb XDR" /tmp/phase10_validate_dashboard.html
grep -q "Executive Command Center" /tmp/phase10_validate_dashboard.html
grep -q "Product Capability Overview" /tmp/phase10_validate_dashboard.html

python3 - <<'PY'
import json
from pathlib import Path

health = json.loads(Path("/tmp/phase10_validate_endpoint_health.json").read_text())
assert health["schema_version"] == "raqeeb.health.v1", health
assert health["service"] == "endpoint-simulator", health
assert health["status"] == "healthy", health
assert health["phase"] == "phase10", health
assert health["raw_endpoint_topic"] == "raw.endpoint", health

print("PASS: endpoint-simulator health valid")
PY

echo "== 2. Validate scenario catalog =="
curl -fsS http://localhost:8096/scenarios | python3 -m json.tool | tee /tmp/phase10_validate_scenarios.json

python3 - <<'PY'
import json
from pathlib import Path

data = json.loads(Path("/tmp/phase10_validate_scenarios.json").read_text())
ids = {item["scenario_id"] for item in data["scenarios"]}

required = {
    "brute_force_success",
    "suspicious_powershell",
    "data_staging",
}

assert data["schema_version"] == "raqeeb.demo.scenarios.v1", data
assert data["phase"] == "phase10", data
assert data["count"] >= 3, data
missing = required - ids
assert not missing, {"missing": sorted(missing), "ids": sorted(ids)}

print("PASS: scenario catalog valid")
PY

echo "== 3. Locate Kafka CLI tools =="
KAFKA_TOPICS_BIN="$(docker compose exec -T kafka sh -lc '
for candidate in /opt/kafka/bin/kafka-topics.sh /usr/bin/kafka-topics.sh /bin/kafka-topics.sh; do
  if [ -x "$candidate" ]; then
    echo "$candidate"
    exit 0
  fi
done
exit 1
')"

KAFKA_CONSUMER_BIN="$(docker compose exec -T kafka sh -lc '
for candidate in /opt/kafka/bin/kafka-console-consumer.sh /usr/bin/kafka-console-consumer.sh /bin/kafka-console-consumer.sh; do
  if [ -x "$candidate" ]; then
    echo "$candidate"
    exit 0
  fi
done
exit 1
')"

echo "Kafka topics bin: ${KAFKA_TOPICS_BIN}"
echo "Kafka consumer bin: ${KAFKA_CONSUMER_BIN}"

echo "== 4. Validate required Kafka topics =="
docker compose exec -T kafka "${KAFKA_TOPICS_BIN}" \
  --bootstrap-server kafka:9092 \
  --list \
  | sort \
  | tee /tmp/phase10_validate_topics.txt

grep -q '^raw.endpoint$' /tmp/phase10_validate_topics.txt
grep -q '^normalized.security$' /tmp/phase10_validate_topics.txt
grep -q '^enriched.security$' /tmp/phase10_validate_topics.txt
grep -q '^alerts.security$' /tmp/phase10_validate_topics.txt

echo "== 5. Validate emitted demo_run_id exists on raw.endpoint =="
RAW_SAMPLE="/tmp/phase10_validate_raw_endpoint_sample.jsonl"
rm -f "${RAW_SAMPLE}"

set +e
docker compose exec -T kafka "${KAFKA_CONSUMER_BIN}" \
  --bootstrap-server kafka:9092 \
  --topic raw.endpoint \
  --from-beginning \
  --timeout-ms 8000 \
  --max-messages 200 >"${RAW_SAMPLE}" 2>/tmp/phase10_validate_raw_consumer.err
CONSUMER_STATUS=$?
set -e

if [ "${CONSUMER_STATUS}" -ne 0 ]; then
  echo "INFO: kafka-console-consumer exited with status ${CONSUMER_STATUS}; checking captured output anyway"
fi

grep -q "\"demo_run_id\": \"${DEMO_RUN_ID}\"" "${RAW_SAMPLE}"

echo "PASS: raw.endpoint contains DEMO_RUN_ID=${DEMO_RUN_ID}"

echo "== 6. Validate dashboard APIs still available =="
curl -fsS "http://localhost:8080/api/compliance/summary?limit=5" >/tmp/phase10_validate_compliance.json
curl -fsS "http://localhost:8080/api/lifecycle/summary?limit=5" >/tmp/phase10_validate_lifecycle.json
curl -fsS "http://localhost:8080/api/cases?limit=10" >/tmp/phase10_validate_cases.json
curl -fsS "http://localhost:8080/api/response/actions?limit=25" >/tmp/phase10_validate_actions.json

python3 - <<'PY'
import json
from pathlib import Path

checks = {
    "compliance": ("raqeeb.compliance.summary.v1", "/tmp/phase10_validate_compliance.json"),
    "lifecycle": ("raqeeb.lifecycle.summary.v1", "/tmp/phase10_validate_lifecycle.json"),
    "cases": ("raqeeb.case.list.v1", "/tmp/phase10_validate_cases.json"),
    "actions": ("raqeeb.response.action_list.v1", "/tmp/phase10_validate_actions.json"),
}

for name, (schema, path) in checks.items():
    data = json.loads(Path(path).read_text())
    assert data["schema_version"] == schema, {name: data}

print("PASS: dashboard APIs remain valid")
PY

echo "PASS: Phase 10 demo validation completed for DEMO_RUN_ID=${DEMO_RUN_ID}"
