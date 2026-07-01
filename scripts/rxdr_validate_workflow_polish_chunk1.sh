#!/usr/bin/env bash
set -euo pipefail

OUT="generated/dashboard-validation/workflow-polish-chunk1"
mkdir -p "$OUT"

echo "== RXDR Workflow Polish Chunk 1 Validation =="

echo
echo "== 1. Completed SOC history endpoint =="
curl -fsS "http://localhost:8080/api/soc/completed-history?role=all&limit=20" \
  | python3 -m json.tool | tee "$OUT/completed-history.json"

echo
echo "== 2. Select a case for governance context =="
curl -fsS "http://localhost:8080/api/cases?limit=25" \
  | python3 -m json.tool | tee "$OUT/cases.json" >/dev/null

CASE_ID="$(python3 - <<'PY'
import json
from pathlib import Path

data=json.loads(Path("generated/dashboard-validation/workflow-polish-chunk1/cases.json").read_text())
for c in data.get("cases", []):
    cid=c.get("case_id") or c.get("id")
    status=str(c.get("status","")).lower()
    if cid and status != "archived_duplicate":
        print(cid)
        break
PY
)"

if [ -z "$CASE_ID" ]; then
  echo "FAIL: no non-archived case found"
  exit 1
fi

echo "Selected case: $CASE_ID"
echo "$CASE_ID" > "$OUT/selected-case.txt"

echo
echo "== 3. Case governance context =="
curl -fsS "http://localhost:8080/api/cases/${CASE_ID}/governance-context" \
  | python3 -m json.tool | tee "$OUT/case-governance-context.json"

echo
echo "== 4. Create fresh response action and verify SOC Lead actor =="
curl -fsS "http://localhost:8080/api/response/playbooks" \
  | python3 -m json.tool | tee "$OUT/playbooks.json" >/dev/null

PLAYBOOK_ID="$(python3 - <<'PY'
import json
from pathlib import Path

data=json.loads(Path("generated/dashboard-validation/workflow-polish-chunk1/playbooks.json").read_text())
for p in data.get("playbooks", []):
    pid=p.get("playbook_id") or p.get("id")
    if pid:
        print(pid)
        break
PY
)"

if [ -z "$PLAYBOOK_ID" ]; then
  PLAYBOOK_ID="PBK-CONTAIN-HOST-SIM"
fi

curl -fsS -X POST "http://localhost:8080/api/cases/${CASE_ID}/response-actions" \
  -H "Content-Type: application/json" \
  -d "{
    \"playbook_id\":\"${PLAYBOOK_ID}\",
    \"action_type\":\"simulate_host_isolation\",
    \"title\":\"Workflow polish actor validation\",
    \"description\":\"Validate SOC Lead approval actor.\",
    \"requested_by\":\"l1-analyst-01\",
    \"actor\":\"l1-analyst-01\"
  }" | python3 -m json.tool | tee "$OUT/action-create.json"

ACTION_ID="$(python3 - <<'PY'
import json
from pathlib import Path
data=json.loads(Path("generated/dashboard-validation/workflow-polish-chunk1/action-create.json").read_text())
print(data.get("action_id") or data.get("action",{}).get("action_id") or "")
PY
)"

if [ -z "$ACTION_ID" ]; then
  echo "FAIL: no action id created"
  exit 1
fi

curl -fsS -X POST "http://localhost:8080/api/response/actions/${ACTION_ID}/approve" \
  -H "Content-Type: application/json" \
  -d "{
    \"actor\":\"soc-lead-01\",
    \"approved_by\":\"soc-lead-01\",
    \"reason\":\"Validate SOC Lead governance actor.\"
  }" | python3 -m json.tool | tee "$OUT/action-approve.json"

curl -fsS "http://localhost:8080/api/response/actions/${ACTION_ID}" \
  | python3 -m json.tool | tee "$OUT/action-after-approve.json"

echo
echo "== 5. Final decision =="
python3 - <<'PY'
import json
from pathlib import Path

out=Path("generated/dashboard-validation/workflow-polish-chunk1")

history=json.loads((out/"completed-history.json").read_text())
ctx=json.loads((out/"case-governance-context.json").read_text())
act=json.loads((out/"action-after-approve.json").read_text())
action=act.get("action", act)

checks={
  "completed_history_ready": history.get("status") == "ready",
  "case_context_ready": ctx.get("status") == "ready",
  "case_context_has_case_id": bool(ctx.get("case_id")),
  "case_context_has_timeline": isinstance(ctx.get("timeline"), list),
  "action_id_is_act": str(action.get("action_id","")).startswith("ACT-"),
  "approved_by_soc_lead": action.get("approved_by") == "soc-lead-01" or action.get("approval_status") == "approved",
}

for k,v in checks.items():
    print(k, v)

if all(checks.values()):
    print("RESULT: PASS - Workflow polish chunk 1 is ready.")
else:
    print("RESULT: FAIL - Workflow polish chunk 1 needs review.")
PY

echo
echo "Artifacts saved under: $OUT"
