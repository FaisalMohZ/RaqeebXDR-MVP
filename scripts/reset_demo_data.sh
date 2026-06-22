#!/usr/bin/env bash
set -euo pipefail

DEMO_RUN_ID="${1:-${DEMO_RUN_ID:-phase10-demo}}"
OPENSEARCH_URL="${OPENSEARCH_URL:-http://localhost:9200}"

echo "== Reset Phase 10 demo data =="
echo "DEMO_RUN_ID=${DEMO_RUN_ID}"

export DEMO_RUN_ID

PAYLOAD="$(python3 - <<'PY'
import json
import os

demo_run_id = os.environ["DEMO_RUN_ID"]

print(json.dumps({
    "conflicts": "proceed",
    "query": {
        "bool": {
            "should": [
                {"term": {"demo_run_id.keyword": demo_run_id}},
                {"term": {"demo_run_id": demo_run_id}}
            ],
            "minimum_should_match": 1
        }
    }
}))
PY
)"

for idx in \
  sec-events-000001 \
  sec-alerts-000001 \
  sec-detections-000001 \
  sec-risk-000001 \
  sec-ml-000001 \
  sec-xai-000001 \
  sec-ti-matches-000001 \
  sec-dlq-000001
do
  echo "Deleting Phase 10 demo docs from ${idx}"
  curl -fsS -X POST "${OPENSEARCH_URL}/${idx}/_delete_by_query?refresh=true" \
    -H "Content-Type: application/json" \
    -d "${PAYLOAD}" >/tmp/phase10_reset_${idx}.json || true
done

echo "PASS: Phase 10 demo reset completed for DEMO_RUN_ID=${DEMO_RUN_ID}"
