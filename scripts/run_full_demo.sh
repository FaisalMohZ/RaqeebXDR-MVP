#!/usr/bin/env bash
set -euo pipefail

DEMO_RUN_ID="${1:-${DEMO_RUN_ID:-demo-$(date -u +%Y%m%dT%H%M%SZ)}}"

echo "== Run Phase 10 full demo =="
echo "DEMO_RUN_ID=${DEMO_RUN_ID}"

echo "${DEMO_RUN_ID}" >/tmp/raqeeb_phase10_demo_run_id.txt

echo "== 1. Ensure topics and indices =="
bash scripts/create_topics.sh
bash scripts/create_indices.sh

echo "== 2. Reset previous artifacts for this demo run =="
DEMO_RUN_ID="${DEMO_RUN_ID}" bash scripts/reset_demo_data.sh "${DEMO_RUN_ID}"

echo "== 3. Start runtime services =="
docker compose up -d --build \
  kafka \
  postgres \
  opensearch \
  minio \
  dashboard-api \
  dashboard-ui \
  endpoint-simulator

echo "== 4. Wait for endpoint simulator health =="
rm -f /tmp/phase10_endpoint_health.json

ENDPOINT_READY=0

for i in $(seq 1 60); do
  if curl -fsS http://localhost:8096/health >/tmp/phase10_endpoint_health.json 2>/tmp/phase10_endpoint_health.err; then
    ENDPOINT_READY=1
    break
  fi
  echo "waiting for endpoint-simulator attempt=${i}"
  sleep 2
done

if [ "${ENDPOINT_READY}" -ne 1 ]; then
  echo "FAIL: endpoint-simulator did not become healthy"
  echo "== endpoint-simulator ps =="
  docker compose ps endpoint-simulator || true
  echo "== endpoint-simulator logs =="
  docker compose logs --tail=200 endpoint-simulator || true
  echo "== last curl error =="
  cat /tmp/phase10_endpoint_health.err || true
  exit 1
fi

python3 -m json.tool /tmp/phase10_endpoint_health.json

echo "== 5. Replay all endpoint scenarios =="
curl -fsS -X POST http://localhost:8096/replay \
  -H "Content-Type: application/json" \
  -d "{\"demo_run_id\":\"${DEMO_RUN_ID}\"}" \
  | python3 -m json.tool \
  | tee /tmp/phase10_replay_result.json

python3 - <<'PY'
import json
from pathlib import Path

data = json.loads(Path("/tmp/phase10_replay_result.json").read_text())
assert data["schema_version"] == "raqeeb.demo.replay.v1", data
assert data["phase"] == "phase10", data
assert data["topic"] == "raw.endpoint", data
assert data["emitted_count"] >= 3, data
assert len(data["event_ids"]) == data["emitted_count"], data

print("PASS: replay emitted endpoint events")
PY

echo "== 6. Validate Phase 10 demo =="
bash scripts/validate_phase.sh "${DEMO_RUN_ID}"

echo "PASS: Phase 10 full demo run completed for DEMO_RUN_ID=${DEMO_RUN_ID}"
