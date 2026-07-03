#!/usr/bin/env bash
set -euo pipefail

API="${API:-http://localhost:8080}"
OS="${OS:-http://localhost:9200}"

echo "== RXDR PASS4: risk/XAI/context validation =="

echo
echo "== 1. create fresh demo alert =="
curl -fsS -X POST "$API/api/demo/run-scenario" \
  -H 'Content-Type: application/json' \
  -d '{"scenario_id":"brute_force_success","scenario":"brute_force_success"}' \
  > /tmp/rxdr_pass4_demo.json

DEMO_RUN_ID="$(python3 - <<'PY'
import json
with open("/tmp/rxdr_pass4_demo.json", "r", encoding="utf-8") as f:
    data = json.load(f)
print(data["demo_run_id"])
PY
)"

echo "DEMO_RUN_ID=$DEMO_RUN_ID"

echo
echo "== 2. wait for fresh SOC L1 alert =="
ALERT_ID=""

for i in $(seq 1 30); do
  curl -fsS "$API/api/soc/role-workflow/queue?role=soc_l1" > /tmp/rxdr_pass4_l1.json

  ALERT_ID="$(DEMO_RUN_ID="$DEMO_RUN_ID" python3 - <<'PY'
import json
import os

demo = os.environ["DEMO_RUN_ID"]

with open("/tmp/rxdr_pass4_l1.json", "r", encoding="utf-8") as f:
    data = json.load(f)

rows = data.get("queue") or []
matched = [r for r in rows if r.get("demo_run_id") == demo]

if matched:
    print(matched[0].get("alert_id") or matched[0].get("display_id") or "")
PY
)"

  if [ -n "$ALERT_ID" ]; then
    echo "ALERT_ID=$ALERT_ID"
    break
  fi

  sleep 2
done

if [ -z "$ALERT_ID" ]; then
  echo "FAIL: no SOC L1 alert found for demo_run_id=$DEMO_RUN_ID"
  exit 1
fi

echo
echo "== 3. wait for selected-alert context risk/XAI hydration =="

for i in $(seq 1 30); do
  curl -fsS "$API/api/selected-alert/context?alert_id=$ALERT_ID" > /tmp/rxdr_pass4_context.json

  if python3 - <<'PY'
import json
import sys

with open("/tmp/rxdr_pass4_context.json", "r", encoding="utf-8") as f:
    p = json.load(f)

r = p.get("risk_context") or {}
ml = r.get("ml") or {}

ok = (
    r.get("risk_score") not in ("", None)
    and r.get("risk_band") in {"low", "medium", "high", "critical"}
    and r.get("priority") in {"P1", "P2", "P3", "P4"}
    and r.get("risk_formula_version") == "rxdr-risk-v1"
    and ml.get("inference_mode") == "online_shadow_scoring"
    and bool(r.get("xai_summary"))
    and len(r.get("top_risk_drivers") or []) >= 1
    and bool(p.get("risk_document"))
    and bool(p.get("xai_context"))
)

sys.exit(0 if ok else 1)
PY
  then
    echo "PASS context hydrated"
    break
  fi

  if [ "$i" -eq 30 ]; then
    echo "FAIL: selected-alert context did not hydrate risk/XAI"
    python3 -m json.tool /tmp/rxdr_pass4_context.json || true
    exit 1
  fi

  sleep 2
done

python3 - <<'PY'
import json

with open("/tmp/rxdr_pass4_context.json", "r", encoding="utf-8") as f:
    p = json.load(f)

a = p.get("alert") or {}
r = p.get("risk_context") or {}
ml = r.get("ml") or {}

summary = {
    "alert_id": p.get("alert_id"),
    "display_id": a.get("display_id"),
    "raw_alert_id": a.get("alert_id"),
    "risk_score": r.get("risk_score"),
    "risk_band": r.get("risk_band"),
    "priority": r.get("priority"),
    "risk_formula_version": r.get("risk_formula_version"),
    "ml_model_id": ml.get("model_id"),
    "ml_inference_mode": ml.get("inference_mode"),
    "ml_anomaly_score": ml.get("anomaly_score"),
    "xai_summary_present": bool(r.get("xai_summary")),
    "top_risk_drivers_count": len(r.get("top_risk_drivers") or []),
    "risk_document_present": bool(p.get("risk_document")),
    "xai_context_present": bool(p.get("xai_context")),
}

print(json.dumps(summary, indent=2))

assert a.get("display_id"), "missing hydrated alert.display_id"
assert r.get("risk_score") not in ("", None), "missing risk_score"
assert r.get("risk_band") in {"low", "medium", "high", "critical"}, "missing/invalid risk_band"
assert r.get("priority") in {"P1", "P2", "P3", "P4"}, "missing/invalid priority"
assert r.get("risk_formula_version") == "rxdr-risk-v1", "missing risk formula"
assert ml.get("inference_mode") == "online_shadow_scoring", "missing ML shadow mode"
assert r.get("xai_summary"), "missing XAI summary"
assert len(r.get("top_risk_drivers") or []) >= 1, "missing top risk drivers"
assert p.get("risk_document"), "missing sec-risk document"
assert p.get("xai_context"), "missing sec-xai context"
PY

echo
echo "== 4. validate OpenSearch sec-alert/sec-risk/sec-xai backing docs =="
ALERT_ID="$ALERT_ID" OS="$OS" python3 - <<'PY'
import json
import os
import subprocess

alert_id = os.environ["ALERT_ID"]
os_url = os.environ["OS"].rstrip("/")

def os_query(index):
    body = {
        "size": 5,
        "query": {
            "bool": {
                "should": [
                    {"term": {"display_id.keyword": alert_id}},
                    {"term": {"alert_id.keyword": alert_id}},
                    {"term": {"raw_alert_id.keyword": alert_id}},
                    {"ids": {"values": [alert_id]}}
                ],
                "minimum_should_match": 1
            }
        }
    }

    result = subprocess.check_output([
        "curl", "-fsS", f"{os_url}/{index}/_search",
        "-H", "Content-Type: application/json",
        "-d", json.dumps(body)
    ], text=True)

    data = json.loads(result)
    return data.get("hits", {}).get("hits", [])

alerts = os_query("sec-alerts-000001")
risks = os_query("sec-risk-000001")
xais = os_query("sec-xai-000001")

print(json.dumps({
    "sec_alert_hits": len(alerts),
    "sec_risk_hits": len(risks),
    "sec_xai_hits": len(xais),
}, indent=2))

assert alerts, "missing sec-alerts document"
assert risks, "missing sec-risk document"
assert xais, "missing sec-xai document"
PY

echo
echo "== 5. validate L1 escalated-to-L2 counter after escalation =="
curl -fsS "$API/api/soc/role-workflow/queue?role=soc_l1" > /tmp/rxdr_pass4_l1_before.json

BEFORE="$(python3 - <<'PY'
import json
with open("/tmp/rxdr_pass4_l1_before.json", "r", encoding="utf-8") as f:
    data = json.load(f)
print(int((data.get("counts") or {}).get("escalated_to_l2") or 0))
PY
)"

echo "before_escalated_to_l2=$BEFORE"

curl -fsS -X POST "$API/api/soc/role-workflow/alerts/$ALERT_ID/action" \
  -H 'Content-Type: application/json' \
  -d '{"role":"soc_l1","action":"escalate_to_l2","assignee":"l2-analyst-01","comment":"Pass4 validation escalation."}' \
  > /tmp/rxdr_pass4_escalate.json

sleep 2

curl -fsS "$API/api/soc/role-workflow/queue?role=soc_l1" > /tmp/rxdr_pass4_l1_after.json

AFTER="$(python3 - <<'PY'
import json
with open("/tmp/rxdr_pass4_l1_after.json", "r", encoding="utf-8") as f:
    data = json.load(f)
print(int((data.get("counts") or {}).get("escalated_to_l2") or 0))
PY
)"

echo "after_escalated_to_l2=$AFTER"

if [ "$AFTER" -lt "$((BEFORE + 1))" ]; then
  echo "FAIL: escalated_to_l2 did not increase after L1 escalation"
  exit 1
fi

echo
echo "== 6. route contract and lifecycle smoke =="
sh scripts/rxdr_validate_pass2_route_contracts.sh
sh scripts/rxdr_validate_pass3_soc_workflow_lifecycle.sh

echo
echo "PASS RXDR PASS4 risk/XAI/context validation"
