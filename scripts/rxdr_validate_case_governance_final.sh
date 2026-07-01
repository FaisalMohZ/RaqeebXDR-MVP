#!/usr/bin/env bash
set -euo pipefail

OUT="generated/dashboard-validation/case-governance-final-rerun"
mkdir -p "$OUT"

echo "== RXDR Final Case Governance Validation =="

echo
echo "== 1. Health checks =="
curl -fsS http://localhost:8080/health | python3 -m json.tool | tee "$OUT/api-health.json" >/dev/null
curl -fsS http://localhost:3000 >/tmp/rxdr_ui_health.html
echo "PASS: API and UI reachable"

echo
echo "== 2. Get L1 queue =="
curl -fsS "http://localhost:8080/api/soc/role-workflow/queue?role=soc_l1" \
  | python3 -m json.tool | tee "$OUT/l1-queue.json" >/dev/null

ALERT_ID="$(python3 - <<'PY'
import json
from pathlib import Path

data=json.loads(Path("generated/dashboard-validation/case-governance-final-rerun/l1-queue.json").read_text())
for a in data.get("queue", []):
    status=str(a.get("status","")).lower()
    assigned=str(a.get("assigned_to","")).lower()
    if not a.get("submitted_to_lead") and status in ["new", "investigating", "returned_to_investigation"] and not assigned.startswith("l2"):
        print(a["alert_id"])
        break
PY
)"

if [ -z "$ALERT_ID" ]; then
  echo "No eligible L1 alert found. Trying to generate a fresh demo alert..."
  curl -fsS -X POST "http://localhost:8080/api/demo/run-scenario" \
    -H "Content-Type: application/json" \
    -d '{"scenario":"brute_force_success"}' >/tmp/rxdr_demo_run.json || true

  sleep 5

  curl -fsS "http://localhost:8080/api/soc/role-workflow/queue?role=soc_l1" \
    | python3 -m json.tool | tee "$OUT/l1-queue-after-demo.json" >/dev/null

  ALERT_ID="$(python3 - <<'PY'
import json
from pathlib import Path

path=Path("generated/dashboard-validation/case-governance-final-rerun/l1-queue-after-demo.json")
data=json.loads(path.read_text())
for a in data.get("queue", []):
    status=str(a.get("status","")).lower()
    assigned=str(a.get("assigned_to","")).lower()
    if not a.get("submitted_to_lead") and status in ["new", "investigating", "returned_to_investigation"] and not assigned.startswith("l2"):
        print(a["alert_id"])
        break
PY
)"
fi

if [ -z "$ALERT_ID" ]; then
  echo "FAIL: still no eligible L1 alert found."
  echo "Run the demo reset/scenario first, then rerun this validation."
  exit 1
fi

echo "Selected alert: $ALERT_ID"
echo "$ALERT_ID" > "$OUT/selected-alert.txt"

echo
echo "== 3. Case state before submission =="
curl -fsS "http://localhost:8080/api/cases/by-alert/${ALERT_ID}" \
  | python3 -m json.tool | tee "$OUT/case-before-submit.json"

echo
echo "== 4. Response governance before submission =="
curl -fsS "http://localhost:8080/api/response/recommendations/by-alert/${ALERT_ID}" \
  | python3 -m json.tool | tee "$OUT/response-before-submit.json"

echo
echo "== 5. L1 submits resolved to SOC Lead =="
curl -fsS -X POST "http://localhost:8080/api/soc/role-workflow/alerts/${ALERT_ID}/action" \
  -H "Content-Type: application/json" \
  -d "{
    \"role\":\"soc_l1\",
    \"action\":\"submit_resolved\",
    \"requested_by\":\"l1-analyst-01\",
    \"note\":\"L1 investigation completed. Submitting to SOC Lead with baseline evidence.\",
    \"reason\":\"investigation_complete\",
    \"rule_id\":\"RXDR-RULE-0001\"
  }" | python3 -m json.tool | tee "$OUT/l1-submit-resolved.json"

sleep 1

echo
echo "== 6. Case must exist and evidence must be attached =="
curl -fsS "http://localhost:8080/api/cases/by-alert/${ALERT_ID}" \
  | python3 -m json.tool | tee "$OUT/case-after-submit.json"

echo
echo "== 7. Response governance must now show playbooks =="
curl -fsS "http://localhost:8080/api/response/recommendations/by-alert/${ALERT_ID}" \
  | python3 -m json.tool | tee "$OUT/response-after-submit.json"

echo
echo "== 8. Selected-alert context must be ready =="
curl -fsS "http://localhost:8080/api/selected-alert/context?alert_id=${ALERT_ID}" \
  | python3 -m json.tool | tee "$OUT/selected-alert-context.json"

echo
echo "== 9. SOC Lead pending queue =="
curl -fsS "http://localhost:8080/api/soc/role-workflow/queue?role=soc_lead" \
  | python3 -m json.tool | tee "$OUT/lead-pending-queue.json"

echo
echo "== 10. SOC Lead approves closure =="
curl -fsS -X POST "http://localhost:8080/api/soc/role-workflow/alerts/${ALERT_ID}/action" \
  -H "Content-Type: application/json" \
  -d "{
    \"role\":\"soc_lead\",
    \"action\":\"lead_approve_closure\",
    \"reviewed_by\":\"soc-lead-01\",
    \"note\":\"SOC Lead approved closure as true positive after reviewing linked case evidence.\",
    \"reason\":\"validated_true_positive\",
    \"rule_id\":\"RXDR-RULE-0001\"
  }" | python3 -m json.tool | tee "$OUT/lead-approve-closure.json"

sleep 1

echo
echo "== 11. SOC Lead resolved / approved view =="
curl -fsS "http://localhost:8080/api/soc/lead/resolved" \
  | python3 -m json.tool | tee "$OUT/lead-resolved.json"

echo
echo "== 12. Case after SOC Lead approval =="
curl -fsS "http://localhost:8080/api/cases/by-alert/${ALERT_ID}" \
  | python3 -m json.tool | tee "$OUT/case-after-approval.json"

echo
echo "== 13. PostgreSQL counts =="
docker compose exec -T postgres psql -U raqeeb -d raqeebxdr -c "
SELECT 'case_workflow_state' AS table_name, COUNT(*) FROM case_workflow_state
UNION ALL SELECT 'case_alerts', COUNT(*) FROM case_alerts
UNION ALL SELECT 'case_evidence_registry', COUNT(*) FROM case_evidence_registry
UNION ALL SELECT 'case_evidence', COUNT(*) FROM case_evidence
UNION ALL SELECT 'soc_lead_reviews', COUNT(*) FROM soc_lead_reviews
UNION ALL SELECT 'ml_feedback_queue', COUNT(*) FROM ml_feedback_queue
UNION ALL SELECT 'soc_lead_return_notes', COUNT(*) FROM soc_lead_return_notes;
" | tee "$OUT/pg-counts.txt"

echo
echo "== 14. Final validation decision =="
python3 - <<'PY'
import json
from pathlib import Path

out=Path("generated/dashboard-validation/case-governance-final-rerun")
alert_id=(out/"selected-alert.txt").read_text().strip()

case_after=json.loads((out/"case-after-submit.json").read_text())
resp_after=json.loads((out/"response-after-submit.json").read_text())
ctx=json.loads((out/"selected-alert-context.json").read_text())
lead_resolved=json.loads((out/"lead-resolved.json").read_text())
case_approved=json.loads((out/"case-after-approval.json").read_text())

resolved_rows=lead_resolved.get("resolved", [])
resolved_for_alert=[r for r in resolved_rows if r.get("alert_id")==alert_id and r.get("review_status")=="approved"]

checks={
  "case_exists_after_submit": case_after.get("case_exists") is True,
  "evidence_attached_after_submit": int(case_after.get("evidence_count", 0)) >= 1,
  "response_playbooks_available": resp_after.get("case_exists") is True and len(resp_after.get("recommended_playbooks", [])) >= 1,
  "selected_alert_context_ready": ctx.get("status") == "ready",
  "lead_resolved_ready": lead_resolved.get("status") == "ready",
  "approved_row_exists_for_selected_alert": len(resolved_for_alert) >= 1,
  "case_still_linked_after_approval": case_approved.get("case_exists") is True,
  "case_evidence_visible_after_approval": int(case_approved.get("evidence_count", 0)) >= 1,
}

for k,v in checks.items():
    print(k, v)

if all(checks.values()):
    print("RESULT: PASS - End-to-end case governance workflow is locked.")
else:
    print("RESULT: FAIL - one or more end-to-end checks failed.")
PY

echo
echo "Validation artifacts saved under: $OUT"
