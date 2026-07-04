#!/usr/bin/env bash
set -euo pipefail

GATEWAY_URL="${GATEWAY_URL:-http://localhost:8098}"
RUN_ID="${RUN_ID:-gateway-endpoint-fleet-$(date -u +%Y%m%dT%H%M%SZ)}"
TOTAL_SENT=0
TOTAL_FAILED=0

echo "============================================================"
echo "Raqeeb XDR Gateway Endpoint Fleet Demo"
echo "============================================================"
echo "This simulates real endpoint agents sending logs to:"
echo "  ${GATEWAY_URL}/v1/ingest/raw"
echo
echo "Pathway:"
echo "  endpoints -> collector-gateway -> raw.endpoint -> layer1/2/3 -> alerts -> SOC L1"
echo
echo "Run ID: ${RUN_ID}"
echo "============================================================"
echo

post_event() {
  local payload="$1"
  local code

  code="$(curl -s -o /tmp/rxdr_gateway_fleet_response.json -w "%{http_code}" \
    -X POST "${GATEWAY_URL}/v1/ingest/raw" \
    -H "Content-Type: application/json" \
    -d "${payload}")"

  if [ "${code}" = "200" ] || [ "${code}" = "201" ] || [ "${code}" = "202" ]; then
    TOTAL_SENT=$((TOTAL_SENT + 1))
  else
    TOTAL_FAILED=$((TOTAL_FAILED + 1))
    echo "FAILED http=${code}"
    cat /tmp/rxdr_gateway_fleet_response.json || true
    echo
  fi
}

emit_event() {
  local endpoint_id="$1"
  local host_name="$2"
  local ip="$3"
  local user="$4"
  local department="$5"
  local criticality="$6"
  local seq="$7"
  local dataset="$8"
  local action="$9"
  local outcome="${10}"
  local message="${11}"
  local source_value="${12}"
  local priority="${13}"
  local tactic="${14}"
  local technique="${15}"

  local ts
  ts="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"

  local event_id
  event_id="EVT-FLEET-${endpoint_id}-${seq}-${RANDOM}"

  local payload
  payload="$(cat <<JSON
{
  "schema_version": "raqeeb.endpoint.telemetry.v1",
  "@timestamp": "${ts}",
  "event_id": "${event_id}",
  "demo_run_id": "${RUN_ID}",
  "data_origin": "gateway-endpoint-fleet-demo",
  "source_type": "endpoint",
  "correlation_id": "corr-${RUN_ID}-${endpoint_id}",
  "lineage_id": "lin-${RUN_ID}-${endpoint_id}-${seq}",

  "endpoint": {
    "id": "${endpoint_id}",
    "hostname": "${host_name}",
    "ip": "${ip}",
    "department": "${department}",
    "criticality": "${criticality}",
    "agent_status": "online",
    "agent_type": "simulated-fluentbit-compatible"
  },

  "agent": {
    "id": "agent-${endpoint_id}",
    "type": "endpoint-agent-simulator",
    "version": "0.1.0"
  },

  "host": {
    "name": "${host_name}",
    "ip": "${ip}"
  },

  "user": {
    "name": "${user}"
  },

  "source": {
    "ip": "${ip}"
  },

  "event": {
    "dataset": "${dataset}",
    "module": "endpoint",
    "action": "${action}",
    "outcome": "${outcome}",
    "sequence": ${seq}
  },

  "event_dataset": "${dataset}",
  "event_action": "${action}",
  "event_outcome": "${outcome}",

  "message": "${message}",

  "gateway_metadata": {
    "source_value_class": "${source_value}",
    "ingestion_priority": "${priority}",
    "routing_policy": "single-topic-mvp",
    "kafka_topic": "raw.endpoint",
    "alert_decision": "downstream_detection_engine",
    "policy_note": "Gateway classifies telemetry; detection engine decides alert-worthiness."
  },

  "mitre_hint": {
    "tactic": "${tactic}",
    "technique": "${technique}"
  }
}
JSON
)"

  post_event "${payload}"
}

emit_endpoint_normal_mix() {
  local endpoint_id="$1"
  local host_name="$2"
  local ip="$3"
  local user="$4"
  local department="$5"
  local criticality="$6"

  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 1  "system"  "heartbeat"       "success" "endpoint heartbeat normal"                         "low"    "low"    "None"              "None"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 2  "app"     "app_access"      "success" "normal business application access"                "medium" "normal" "None"              "None"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 3  "dns"     "dns_query"       "success" "normal DNS query to business service"              "medium" "normal" "Command and Control" "T1071"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 4  "process" "process_start"   "success" "normal office application process started"          "medium" "normal" "Execution"          "T1059"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 5  "auth"    "login"           "success" "normal successful login"                            "high"   "normal" "Initial Access"     "Valid Account"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 6  "system"  "debug"           "success" "debug trace verbose non-security event"             "low"    "low"    "None"              "None"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 7  "network" "connection"      "success" "standard outbound TLS connection"                   "medium" "normal" "Command and Control" "T1071"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 8  "file"    "file_read"       "success" "normal user document access"                        "medium" "normal" "Collection"         "T1005"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 9  "app"     "api_request"     "success" "normal API request from endpoint application"       "medium" "normal" "None"              "None"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 10 "system"  "health_check"    "success" "health check passed"                                "low"    "low"    "None"              "None"
}

emit_finance_attack_mix() {
  # This endpoint intentionally uses source.ip 10.10.10.5 and auth messages
  # matching RXDR-RULE-0001 so the downstream detection engine can create alerts.
  local endpoint_id="fin-001"
  local host_name="FINANCE-WS-01"
  local ip="10.10.10.5"
  local user="finance.user"
  local department="Finance"
  local criticality="high"

  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 1  "system"  "heartbeat"      "success" "endpoint heartbeat normal"                                      "low"    "low"    "None"              "None"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 2  "auth"    "login"          "failure" "multiple failed logins observed for finance.user"               "high"   "high"   "Credential Access" "T1110"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 3  "auth"    "login"          "failure" "failed login count threshold exceeded for finance.user"         "high"   "high"   "Credential Access" "T1110"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 4  "auth"    "login"          "failure" "multiple failed logins from suspicious source"                  "high"   "high"   "Credential Access" "T1110"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 5  "auth"    "login"          "success" "brute force success after failed login count for finance.user"  "high"   "high"   "Credential Access" "T1110"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 6  "process" "process_start"  "success" "suspicious powershell process after successful login"           "high"   "high"   "Execution"         "T1059"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 7  "dns"     "dns_query"      "success" "beacon-like DNS query pattern observed"                         "high"   "high"   "Command and Control" "T1071"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 8  "file"    "file_write"     "success" "data staging activity in finance export folder"                 "high"   "high"   "Collection"        "T1005"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 9  "network" "connection"     "success" "unusual outbound connection following brute force success"      "high"   "high"   "Exfiltration"      "T1041"
  emit_event "$endpoint_id" "$host_name" "$ip" "$user" "$department" "$criticality" 10 "app"     "app_access"     "success" "normal finance application access after investigation context"  "medium" "normal" "None"              "None"
}

echo "[1/6] Checking Collector Gateway health"
curl -s "${GATEWAY_URL}/health" | python3 -m json.tool || true
echo

echo "[2/6] Checking Collector Gateway stats before"
curl -s "${GATEWAY_URL}/stats" | python3 -m json.tool || true
echo

echo "[3/6] Sending endpoint fleet telemetry"

emit_finance_attack_mix
emit_endpoint_normal_mix "hr-002"        "HR-WS-02"        "10.10.20.12" "hr.user"        "HR"        "medium"
emit_endpoint_normal_mix "itadmin-003"   "IT-ADMIN-01"     "10.10.30.10" "admin.user"     "IT"        "high"
emit_endpoint_normal_mix "dev-004"       "DEV-LAPTOP-03"   "10.10.40.23" "developer.user" "Engineering" "medium"
emit_endpoint_normal_mix "reception-005" "RECEPTION-PC-01" "10.10.50.8"  "frontdesk.user" "Operations"  "low"

echo
echo "[4/6] Gateway send summary"
echo "sent=${TOTAL_SENT}"
echo "failed=${TOTAL_FAILED}"
echo

echo "[5/6] Checking Collector Gateway stats after"
curl -s "${GATEWAY_URL}/stats" | python3 -m json.tool || true
echo

echo "[6/6] Suggested validation after 20-30 seconds"
cat <<EOF
sleep 25

curl -s http://localhost:8080/api/pass4b/collector-gateway/visibility | python3 -m json.tool
curl -s http://localhost:8080/api/pass4b/ingestion/funnel | python3 -m json.tool
curl -s http://localhost:8080/api/pass4b/source-value-classification | python3 -m json.tool
curl -s "http://localhost:8080/api/soc/role-workflow/queue?role=soc_l1" | python3 -m json.tool | head -160
EOF

echo
echo "Gateway Endpoint Fleet Demo completed."
