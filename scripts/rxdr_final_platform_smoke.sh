#!/usr/bin/env bash
set -euo pipefail

OUT="generated/dashboard-validation/final-platform-smoke"
mkdir -p "$OUT"

echo "== RXDR Final Platform Smoke Validation =="

echo
echo "== 1. Docker services =="
docker compose ps | tee "$OUT/docker-compose-ps.txt"

echo
echo "== 2. Core health =="
curl -fsS http://localhost:8080/health | python3 -m json.tool | tee "$OUT/api-health.json"
curl -fsS http://localhost:3000 >/tmp/rxdr_final_ui.html
echo "dashboard-ui OK" | tee "$OUT/ui-health.txt"

echo
echo "== 3. Pipeline service health =="
for port in 8081 8082 8083 8084 8085 8086 8087; do
  echo "--- port $port ---"
  curl -fsS "http://localhost:${port}/health" 2>/dev/null | python3 -m json.tool || echo "WARN: health endpoint unavailable on port $port"
done | tee "$OUT/layer-health.txt"

echo
echo "== 4. SOC role queues =="
for role in soc_l1 soc_l2 soc_lead; do
  echo "--- $role ---"
  curl -fsS "http://localhost:8080/api/soc/role-workflow/queue?role=$role" \
    | python3 -m json.tool | tee "$OUT/${role}-queue.json" | head -60
done

echo
echo "== 5. SOC Lead resolved view =="
curl -fsS "http://localhost:8080/api/soc/lead/resolved" \
  | python3 -m json.tool | tee "$OUT/soc-lead-resolved.json"

echo
echo "== 6. Select latest resolved alert with case =="
ALERT_ID="$(python3 - <<'PY'
import json
from pathlib import Path

data=json.loads(Path("generated/dashboard-validation/final-platform-smoke/soc-lead-resolved.json").read_text())
for r in data.get("resolved", []):
    if r.get("case_id"):
        print(r["alert_id"])
        break
PY
)"

if [ -z "$ALERT_ID" ]; then
  echo "FAIL: no resolved alert with linked case found"
  exit 1
fi

echo "$ALERT_ID" | tee "$OUT/selected-alert.txt"
echo "Selected alert: $ALERT_ID"

echo
echo "== 7. Case, evidence, selected context, and response governance =="
curl -fsS "http://localhost:8080/api/cases/by-alert/${ALERT_ID}" \
  | python3 -m json.tool | tee "$OUT/case-by-alert.json"

curl -fsS "http://localhost:8080/api/selected-alert/context?alert_id=${ALERT_ID}" \
  | python3 -m json.tool | tee "$OUT/selected-alert-context.json"

curl -fsS "http://localhost:8080/api/response/recommendations/by-alert/${ALERT_ID}" \
  | python3 -m json.tool | tee "$OUT/response-recommendations.json"

echo
echo "== 8. OpenSearch index counts =="
for idx in sec-events-000001 sec-detections-000001 sec-alerts-000001 sec-risk-000001 sec-ti-matches-000001 sec-ml-000001 sec-xai-000001 sec-evidence-000001; do
  count="$(curl -fsS "http://localhost:9200/${idx}/_count" 2>/dev/null | python3 -c 'import sys,json; print(json.load(sys.stdin).get("count",0))' || echo 0)"
  printf "%-28s %s\n" "$idx" "$count"
done | tee "$OUT/opensearch-counts.txt"

echo
echo "== 9. PostgreSQL governance counts =="
docker compose exec -T postgres psql -U raqeeb -d raqeebxdr -c "
SELECT 'case_workflow_state' AS table_name, COUNT(*) FROM case_workflow_state
UNION ALL SELECT 'case_alerts', COUNT(*) FROM case_alerts
UNION ALL SELECT 'case_evidence_registry', COUNT(*) FROM case_evidence_registry
UNION ALL SELECT 'soc_lead_reviews', COUNT(*) FROM soc_lead_reviews
UNION ALL SELECT 'ml_feedback_queue', COUNT(*) FROM ml_feedback_queue
UNION ALL SELECT 'suppression_candidates', COUNT(*) FROM suppression_candidates
UNION ALL SELECT 'soc_lead_return_notes', COUNT(*) FROM soc_lead_return_notes;
" | tee "$OUT/postgres-governance-counts.txt"

echo
echo "== 10. Final smoke decision =="
python3 - <<'PY'
import json
from pathlib import Path

out=Path("generated/dashboard-validation/final-platform-smoke")

case=json.loads((out/"case-by-alert.json").read_text())
ctx=json.loads((out/"selected-alert-context.json").read_text())
resp=json.loads((out/"response-recommendations.json").read_text())
lead=json.loads((out/"soc-lead-resolved.json").read_text())

checks={
    "case_exists": case.get("case_exists") is True,
    "evidence_visible": int(case.get("evidence_count", 0)) >= 1,
    "selected_context_ready": ctx.get("status") == "ready",
    "response_playbooks_available": resp.get("case_exists") is True and len(resp.get("recommended_playbooks", [])) >= 1,
    "soc_lead_resolved_ready": lead.get("status") == "ready",
    "soc_lead_resolved_count_present": int(lead.get("total_resolved", 0)) >= 1,
}

for k,v in checks.items():
    print(k, v)

if all(checks.values()):
    print("RESULT: PASS - Final platform smoke validation passed.")
else:
    print("RESULT: FAIL - Final platform smoke validation failed.")
PY

echo
echo "Artifacts saved under: $OUT"
