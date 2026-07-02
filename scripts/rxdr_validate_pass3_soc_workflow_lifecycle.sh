#!/usr/bin/env sh
set -eu

API="${RXDR_API_BASE:-http://localhost:8080}"
OUT="/tmp/raqeebxdr-validation"
mkdir -p "$OUT"

echo "== RXDR PASS3: SOC workflow lifecycle validation =="

curl -fsS "$API/health" >/dev/null

echo "== creating fresh correlated demo alert =="
curl -fsS -X POST "$API/api/demo/run-scenario" \
  -H 'Content-Type: application/json' \
  -d '{"scenario_id":"brute_force_success","scenario":"brute_force_success"}' \
  > "$OUT/pass3-scenario.json"

DEMO_RUN_ID="$(python3 - <<'PY'
import json
data=json.load(open("/tmp/raqeebxdr-validation/pass3-scenario.json"))
print(data["demo_run_id"])
PY
)"

echo "DEMO_RUN_ID=$DEMO_RUN_ID"

sleep 12

fetch_queue() {
  role="$1"
  curl -fsS "$API/api/soc/role-workflow/queue?role=$role" > "$OUT/pass3-$role.json"
}

find_row() {
  role="$1"
  python3 - "$role" "$DEMO_RUN_ID" <<'PY'
import json, sys
role=sys.argv[1]
demo=sys.argv[2]
data=json.load(open(f"/tmp/raqeebxdr-validation/pass3-{role}.json"))
rows=[]
for key in ("queue","rows","pending_reviews","closed_archive"):
    val=data.get(key)
    if isinstance(val, list):
        rows.extend(val)
matched=[r for r in rows if r.get("demo_run_id")==demo]
print(json.dumps(matched[0] if matched else {}, separators=(",",":")))
PY
}

field() {
  python3 - "$1" "$2" <<'PY'
import json, sys
obj=json.loads(sys.argv[1] or "{}")
path=sys.argv[2].split(".")
cur=obj
for p in path:
    if not isinstance(cur, dict):
        print("")
        raise SystemExit
    cur=cur.get(p)
print("" if cur is None else cur)
PY
}

post_action() {
  alert_id="$1"
  role="$2"
  action="$3"
  assigned_to="$4"
  requested_by="$5"
  note="$6"

  echo "== action: role=$role action=$action alert=$alert_id =="

  curl -fsS -X POST "$API/api/soc/role-workflow/alerts/$alert_id/action" \
    -H 'Content-Type: application/json' \
    -d "{
      \"role\":\"$role\",
      \"action\":\"$action\",
      \"actor_role\":\"$role\",
      \"actor\":\"$requested_by\",
      \"requested_by\":\"$requested_by\",
      \"reviewed_by\":\"soc-lead-01\",
      \"assigned_to\":\"$assigned_to\",
      \"note\":\"$note\",
      \"comment\":\"$note\",
      \"reason\":\"investigation_complete\",
      \"review_type\":\"closure\",
      \"rule_id\":\"RXDR-RULE-0001\"
    }" > "$OUT/pass3-action-$action.json"

  python3 - "$OUT/pass3-action-$action.json" <<'PY'
import json, sys
data=json.load(open(sys.argv[1]))
print(json.dumps({
  "status": data.get("status"),
  "action": data.get("action"),
  "alert_id": data.get("alert_id"),
  "workflow": data.get("workflow"),
  "review": data.get("review")
}, indent=2))
if data.get("status") not in ("accepted", "approved", "pending_review", "ready", "ok"):
    raise SystemExit(f"FAIL: action returned unexpected status: {data.get('status')} full={data}")
PY
}

assert_row_field_contains() {
  label="$1"
  row_json="$2"
  field_name="$3"
  expected="$4"

  python3 - "$label" "$row_json" "$field_name" "$expected" <<'PY'
import json, sys
label,row_json,field_name,expected=sys.argv[1:]
row=json.loads(row_json or "{}")
if not row:
    raise SystemExit(f"FAIL: {label}: missing row")
cur=row
for p in field_name.split("."):
    if not isinstance(cur, dict):
        cur=""
        break
    cur=cur.get(p)
actual="" if cur is None else str(cur)
print(f"{label}: {field_name}={actual}")
if expected not in actual:
    raise SystemExit(f"FAIL: {label}: expected {field_name} to contain {expected}, got {actual}")
PY
}

assert_no_active_row() {
  role="$1"
  alert_id="$2"
  python3 - "$role" "$alert_id" <<'PY'
import json, sys

role=sys.argv[1]
alert_id=sys.argv[2]
data=json.load(open(f"/tmp/raqeebxdr-validation/pass3-{role}.json"))
rows=(data.get("queue") or data.get("rows") or [])
matched=[r for r in rows if r.get("alert_id")==alert_id or r.get("display_id")==alert_id]

def val(row, key):
    return str(row.get(key) or "").strip().lower()

def nested(row, *keys):
    cur=row
    for k in keys:
        if not isinstance(cur, dict):
            return ""
        cur=cur.get(k)
    return str(cur or "").strip().lower()

def is_closed(row):
    status=val(row, "status")
    workflow_status=val(row, "workflow_status")
    raw_status=val(row, "raw_status")
    lock=val(row, "lock")
    lock_reason=val(row, "lock_reason")
    review_status=val(row, "review_status")
    decision=val(row, "decision")
    label=val(row, "label")
    aw_status=nested(row, "authoritative_workflow", "status")
    aw_raw=nested(row, "authoritative_workflow", "raw_status")
    aw_lock=nested(row, "authoritative_workflow", "lock")

    closed_terms={
        "resolved",
        "false_positive",
        "closed",
        "closed_approved",
        "closed_false_positive",
        "archived_duplicate",
    }

    if status in closed_terms:
        return True
    if workflow_status in closed_terms:
        return True
    if raw_status in closed_terms:
        return True
    if aw_status in closed_terms:
        return True
    if aw_raw in closed_terms:
        return True
    if "closed archive" in lock or "closed archive" in lock_reason or "closed archive" in aw_lock:
        return True
    if review_status == "approved":
        return True
    if decision in {"closure_approved", "false_positive_approved"}:
        return True
    if label in {"true_positive", "false_positive"}:
        return True

    return False

active=[r for r in matched if not is_closed(r)]
closed=[r for r in matched if is_closed(r)]

print(f"{role} rows_for_alert:", len(matched))
print(f"{role} active_open_rows_for_alert:", len(active))
print(f"{role} closed_or_archive_rows_for_alert:", len(closed))

if active:
    raise SystemExit(f"FAIL: expected no active open {role} row for {alert_id}, got {active[:1]}")
PY
}


assert_in_closed_archive() {
  role="$1"
  alert_id="$2"
  python3 - "$role" "$alert_id" <<'PY'
import json, sys
role=sys.argv[1]
alert_id=sys.argv[2]
data=json.load(open(f"/tmp/raqeebxdr-validation/pass3-{role}.json"))
rows=data.get("closed_archive") or []
matched=[r for r in rows if r.get("alert_id")==alert_id or r.get("display_id")==alert_id]
print(f"{role} closed_archive_rows_for_alert:", len(matched))
if not matched:
    raise SystemExit(f"FAIL: expected {alert_id} in {role} closed_archive")
print(json.dumps(matched[0], indent=2))
PY
}

echo "== verify fresh alert is visible to SOC L1 =="
fetch_queue soc_l1
L1_ROW="$(find_row soc_l1)"
echo "$L1_ROW" | python3 -m json.tool

ALERT_ID="$(field "$L1_ROW" alert_id)"
if [ -z "$ALERT_ID" ]; then
  echo "FAIL: no L1 alert_id found for demo run"
  exit 1
fi

echo "ALERT_ID=$ALERT_ID"

assert_row_field_contains "initial_l1" "$L1_ROW" "queue" "soc_l1"
assert_row_field_contains "initial_l1" "$L1_ROW" "workflow_status" "new"

post_action "$ALERT_ID" "soc_l1" "set_investigating" "l1-analyst-01" "l1-analyst-01" "L1 started investigation."

sleep 3
fetch_queue soc_l1
L1_ROW="$(find_row soc_l1)"
echo "$L1_ROW" | python3 -m json.tool
assert_row_field_contains "after_l1_investigating" "$L1_ROW" "queue" "soc_l1"
assert_row_field_contains "after_l1_investigating" "$L1_ROW" "workflow_status" "investigating"

post_action "$ALERT_ID" "soc_l1" "escalate_to_l2" "l2-analyst-01" "l1-analyst-01" "Escalating to L2 for deeper investigation."

sleep 3
fetch_queue soc_l1
fetch_queue soc_l2

L2_ROW="$(find_row soc_l2)"
echo "$L2_ROW" | python3 -m json.tool
assert_row_field_contains "after_escalate_l2" "$L2_ROW" "queue" "soc_l2"
assert_row_field_contains "after_escalate_l2" "$L2_ROW" "assigned_to" "l2-analyst-01"

post_action "$ALERT_ID" "soc_l2" "set_investigating" "l2-analyst-01" "l2-analyst-01" "L2 started investigation."

sleep 3
fetch_queue soc_l2
L2_ROW="$(find_row soc_l2)"
echo "$L2_ROW" | python3 -m json.tool
assert_row_field_contains "after_l2_investigating" "$L2_ROW" "queue" "soc_l2"
assert_row_field_contains "after_l2_investigating" "$L2_ROW" "workflow_status" "investigating"

post_action "$ALERT_ID" "soc_l2" "submit_resolved" "l2-analyst-01" "l2-analyst-01" "L2 confirms true positive and submits to SOC Lead."

sleep 3
fetch_queue soc_lead

python3 - "$ALERT_ID" <<'PY'
import json, sys
alert_id=sys.argv[1]
data=json.load(open("/tmp/raqeebxdr-validation/pass3-soc_lead.json"))
pending=data.get("pending_reviews") or []
matched=[r for r in pending if r.get("alert_id")==alert_id or r.get("display_id")==alert_id]
print("lead_pending_reviews_for_alert:", len(matched))
print(json.dumps(matched[:1], indent=2))
if not matched:
    raise SystemExit(f"FAIL: expected {alert_id} in SOC Lead pending_reviews")
PY

post_action "$ALERT_ID" "soc_lead" "lead_approve_closure" "l2-analyst-01" "l2-analyst-01" "SOC Lead approves true positive closure."

sleep 4
fetch_queue soc_l1
fetch_queue soc_l2
fetch_queue soc_lead

assert_no_active_row soc_l1 "$ALERT_ID"
assert_no_active_row soc_l2 "$ALERT_ID"
assert_in_closed_archive soc_lead "$ALERT_ID"

echo "PASS: Pass 3 SOC workflow lifecycle is stable"
