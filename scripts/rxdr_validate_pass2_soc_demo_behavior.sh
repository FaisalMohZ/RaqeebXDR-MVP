#!/usr/bin/env sh
set -eu

API="${RXDR_API_BASE:-http://localhost:8080}"
OS="${RXDR_OPENSEARCH_URL:-http://localhost:9200}"
OUT="/tmp/raqeebxdr-validation"
mkdir -p "$OUT"

echo "== RXDR PASS2: SOC demo behavior validation =="

sh scripts/rxdr_validate_pass2_route_contracts.sh

curl -fsS -X POST "$API/api/demo/run-scenario" \
  -H 'Content-Type: application/json' \
  -d '{"scenario_id":"brute_force_success","scenario":"brute_force_success"}' \
  > "$OUT/pass2-final-scenario.json"

DEMO_RUN_ID="$(python3 - <<'PY'
import json
data=json.load(open("/tmp/raqeebxdr-validation/pass2-final-scenario.json"))
print(data["demo_run_id"])
PY
)"

echo "DEMO_RUN_ID=$DEMO_RUN_ID"

sleep 12

curl -fsS "$OS/sec-detections-000001/_search" \
  -H 'Content-Type: application/json' \
  -d "{
    \"size\": 20,
    \"query\": {\"term\": {\"demo_run_id.keyword\": \"$DEMO_RUN_ID\"}},
    \"_source\": [\"detection_id\",\"demo_run_id\",\"event_ids\",\"event_count\",\"dedupe_key\"]
  }" > "$OUT/pass2-final-detections.json"

curl -fsS "$OS/sec-alerts-000001/_search" \
  -H 'Content-Type: application/json' \
  -d "{
    \"size\": 20,
    \"query\": {\"term\": {\"demo_run_id.keyword\": \"$DEMO_RUN_ID\"}},
    \"_source\": [\"alert_id\",\"display_id\",\"demo_run_id\",\"event_ids\",\"event_count\",\"dedupe_key\"]
  }" > "$OUT/pass2-final-alerts.json"

curl -fsS "$API/api/soc/role-workflow/queue?role=soc_l1" \
  > "$OUT/pass2-final-l1-queue.json"

python3 - <<'PY'
import json

OUT="/tmp/raqeebxdr-validation"

scenario=json.load(open(f"{OUT}/pass2-final-scenario.json"))
demo_run_id=scenario["demo_run_id"]

def sources(path):
    data=json.load(open(path))
    return [h.get("_source", {}) for h in data.get("hits", {}).get("hits", [])]

detections=sources(f"{OUT}/pass2-final-detections.json")
alerts=sources(f"{OUT}/pass2-final-alerts.json")
q=json.load(open(f"{OUT}/pass2-final-l1-queue.json"))
rows=q.get("rows") or q.get("queue") or []
matched=[r for r in rows if r.get("demo_run_id") == demo_run_id]

print("detections_for_run:", len(detections))
print("alerts_for_run:", len(alerts))
print("soc_l1_rows_for_run:", len(matched))

if len(detections) != 1:
    raise SystemExit(f"FAIL: expected 1 correlated detection, got {len(detections)}")

if len(alerts) != 1:
    raise SystemExit(f"FAIL: expected 1 correlated alert, got {len(alerts)}")

if len(matched) != 1:
    raise SystemExit(f"FAIL: expected 1 SOC L1 row, got {len(matched)}")

d=detections[0]
a=alerts[0]
r=matched[0]

for label, obj in [("detection", d), ("alert", a), ("soc_row", r)]:
    if int(obj.get("event_count") or 0) != 3:
        raise SystemExit(f"FAIL: {label} event_count expected 3, got {obj.get('event_count')}")
    if not isinstance(obj.get("event_ids"), list) or len(obj.get("event_ids")) != 3:
        raise SystemExit(f"FAIL: {label} event_ids expected 3 values")
    if not obj.get("dedupe_key"):
        raise SystemExit(f"FAIL: {label} missing dedupe_key")

if not r.get("display_id"):
    raise SystemExit("FAIL: SOC row missing display_id")

if (r.get("queue") or r.get("owner_queue")) != "soc_l1":
    raise SystemExit("FAIL: SOC row not routed to soc_l1")

print("PASS: Pass 2 SOC demo behavior is stable")
PY

echo "PASS rxdr_validate_pass2_soc_demo_behavior"
