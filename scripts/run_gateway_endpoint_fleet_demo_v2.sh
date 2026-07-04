#!/usr/bin/env bash
set -euo pipefail

GATEWAY_URL="${GATEWAY_URL:-http://localhost:8098}"
RUN_ID="gateway-endpoint-fleet-v2-$(date -u +%Y%m%dT%H%M%SZ)"
DATA_ORIGIN="gateway-endpoint-fleet-demo"
OUT_DIR="/tmp/raqeebxdr-validation"

mkdir -p "$OUT_DIR"
export GATEWAY_URL RUN_ID DATA_ORIGIN OUT_DIR

echo "============================================================"
echo "Raqeeb XDR Gateway Endpoint Fleet Demo V2"
echo "============================================================"
echo "Goal: 100 endpoint logs -> gateway -> Kafka -> events -> multi-rule alerts -> SOC L1"
echo "Gateway: $GATEWAY_URL/v1/ingest/raw"
echo "Run ID : $RUN_ID"
echo "Origin : $DATA_ORIGIN"
echo "============================================================"

curl -fsS "$GATEWAY_URL/health" | python3 -m json.tool

python3 - <<'PY'
import json
import os
import random
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

gateway = os.environ["GATEWAY_URL"].rstrip("/")
run_id = os.environ["RUN_ID"]
data_origin = os.environ["DATA_ORIGIN"]
out_dir = Path(os.environ["OUT_DIR"])

random.seed()

endpoints = {
    "finance": {
        "id": "finance-001",
        "hostname": "FINANCE-WS-01",
        "ip": "10.10.10.5",
        "department": "Finance",
        "criticality": "high",
        "user": "finance.user",
    },
    "itadmin": {
        "id": "itadmin-002",
        "hostname": "IT-ADMIN-01",
        "ip": "10.10.20.15",
        "department": "IT",
        "criticality": "critical",
        "user": "admin.user",
    },
    "dev": {
        "id": "dev-003",
        "hostname": "DEV-LAPTOP-03",
        "ip": "10.10.30.25",
        "department": "Engineering",
        "criticality": "medium",
        "user": "dev.user",
    },
    "hr": {
        "id": "hr-004",
        "hostname": "HR-WS-02",
        "ip": "10.10.40.11",
        "department": "HR",
        "criticality": "high",
        "user": "hr.user",
    },
    "reception": {
        "id": "reception-005",
        "hostname": "RECEPTION-PC-01",
        "ip": "10.10.50.8",
        "department": "Operations",
        "criticality": "low",
        "user": "frontdesk.user",
    },
}

events = []

def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

def make_event(ep_key, seq, dataset, action, outcome, message, severity="info", source_ip=None, user=None, source_value_class="medium"):
    ep = endpoints[ep_key]
    source_ip = source_ip or ep["ip"]
    user = user or ep["user"]
    event_id = f"EVT-FLEET2-{ep['id']}-{seq:03d}-{random.randint(1000, 99999)}"

    return {
        "@timestamp": now_iso(),
        "schema_version": "raqeeb.endpoint.telemetry.v1",
        "event_id": event_id,
        "demo_run_id": run_id,
        "data_origin": data_origin,
        "source_type": "endpoint",
        "correlation_id": f"corr-{run_id}-{ep['id']}",
        "lineage_id": f"lin-{run_id}-{ep['id']}-{seq:03d}",
        "agent": {
            "id": f"agent-{ep['id']}",
            "type": "endpoint-agent-simulator",
            "version": "0.2.0"
        },
        "endpoint": {
            "id": ep["id"],
            "hostname": ep["hostname"],
            "ip": ep["ip"],
            "department": ep["department"],
            "criticality": ep["criticality"],
            "agent_type": "simulated-fluentbit-compatible",
            "agent_status": "online"
        },
        "host": {
            "name": ep["hostname"],
            "ip": ep["ip"]
        },
        "user": {
            "name": user
        },
        "source": {
            "ip": source_ip
        },
        "source_ip": source_ip,
        "event": {
            "module": "endpoint",
            "dataset": dataset,
            "action": action,
            "outcome": outcome,
            "sequence": seq
        },
        "event_dataset": dataset,
        "event_action": action,
        "event_outcome": outcome,
        "severity": severity,
        "message": message,
        "gateway_metadata": {
            "source_value_class": source_value_class,
            "ingestion_priority": source_value_class,
            "routing_policy": "single-topic-mvp",
            "kafka_topic": "raw.endpoint",
            "alert_decision": "downstream_detection_engine",
            "policy_note": "Gateway classifies telemetry; detection engine decides alert-worthiness."
        }
    }

# RXDR-RULE-0001
events += [
    make_event("finance", 1, "auth", "login", "failure", "multiple failed logins observed for finance.user", "high", "10.10.10.5", "finance.user", "high"),
    make_event("finance", 2, "auth", "login", "failure", "failed login count threshold exceeded for finance.user", "high", "10.10.10.5", "finance.user", "high"),
    make_event("finance", 3, "auth", "login", "failure", "multiple failed logins observed from source 10.10.10.5", "high", "10.10.10.5", "finance.user", "high"),
    make_event("finance", 4, "auth", "login", "success", "brute force success after failed login count for finance.user", "high", "10.10.10.5", "finance.user", "high"),
]

# RXDR-RULE-0002
events += [
    make_event("itadmin", 1, "process", "process_start", "success", "suspicious powershell encoded command post login execution observed", "high", "10.10.20.15", "admin.user", "high"),
    make_event("itadmin", 2, "process", "process_start", "success", "encoded command launched by powershell on critical endpoint", "high", "10.10.20.15", "admin.user", "high"),
]

# RXDR-RULE-0005
events += [
    make_event("itadmin", 3, "auth", "login", "success", "privileged admin login unusual admin login off-hours admin login", "high", "10.10.20.15", "admin.user", "high"),
]

# RXDR-RULE-0003
events += [
    make_event("dev", 1, "dns", "query", "success", "beacon-like DNS command and control pattern repeated external DNS observed", "high", "10.10.30.25", "dev.user", "high"),
    make_event("dev", 2, "dns", "query", "success", "repeated external DNS request frequency indicates beacon-like DNS", "high", "10.10.30.25", "dev.user", "high"),
]

# RXDR-RULE-0004 and RXDR-RULE-0006
events += [
    make_event("hr", 1, "file", "archive_create", "success", "data staging sensitive archive export folder created", "high", "10.10.40.11", "hr.user", "high"),
    make_event("hr", 2, "file", "file_write", "success", "sensitive archive written into export folder for data staging", "high", "10.10.40.11", "hr.user", "high"),
    make_event("hr", 3, "app", "access_denied", "failure", "repeated sensitive app access failure denied payroll access unauthorized application access", "medium", "10.10.40.11", "hr.user", "high"),
]

normal_templates = [
    ("system", "health_check", "success", "health check passed", "info", "low"),
    ("app", "business_access", "success", "business application access completed", "info", "medium"),
    ("network", "connection", "success", "normal outbound connection allowed", "info", "medium"),
    ("file", "file_read", "success", "normal document read operation", "info", "medium"),
    ("auth", "login", "success", "normal successful login", "info", "medium"),
]

counts = {ep["id"]: 0 for ep in endpoints.values()}
for item in events:
    counts[item["endpoint"]["id"]] += 1

reverse = {ep["id"]: key for key, ep in endpoints.items()}

for endpoint_id in list(counts.keys()):
    ep_key = reverse[endpoint_id]
    seq = counts[endpoint_id] + 1
    while counts[endpoint_id] < 20:
        dataset, action, outcome, message, severity, cls = normal_templates[(seq + counts[endpoint_id]) % len(normal_templates)]
        events.append(make_event(ep_key, seq, dataset, action, outcome, message, severity, endpoints[ep_key]["ip"], endpoints[ep_key]["user"], cls))
        counts[endpoint_id] += 1
        seq += 1

if len(events) != 100:
    raise SystemExit(f"expected 100 events, got {len(events)}")

sent = 0
failed = 0
failures = []

for payload in events:
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    req = urllib.request.Request(
        f"{gateway}/v1/ingest/raw",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            response = json.loads(res.read().decode("utf-8"))
        if response.get("delivery_state") == "published":
            sent += 1
        else:
            failed += 1
            failures.append({"event_id": payload["event_id"], "response": response})
    except Exception as exc:
        failed += 1
        failures.append({"event_id": payload["event_id"], "error": str(exc)})

    time.sleep(0.02)

summary = {
    "run_id": run_id,
    "data_origin": data_origin,
    "events_expected": 100,
    "events_sent": sent,
    "events_failed": failed,
    "per_endpoint_counts": counts,
    "expected_alert_rules": [
        "RXDR-RULE-0001",
        "RXDR-RULE-0002",
        "RXDR-RULE-0003",
        "RXDR-RULE-0004",
        "RXDR-RULE-0005",
        "RXDR-RULE-0006"
    ],
    "failures": failures[:10]
}

(out_dir / "pass4c_v2_run_summary.json").write_text(json.dumps(summary, indent=2))
(out_dir / "pass4c_v2_run_id.txt").write_text(run_id)

print(json.dumps(summary, indent=2))

if failed:
    raise SystemExit(1)
PY

echo
echo "Waiting for pipeline consumers..."
sleep 35

echo
echo "Gateway visibility:"
curl -fsS http://localhost:8080/api/pass4b/collector-gateway/visibility | python3 -m json.tool | head -120

echo
echo "Ingestion funnel:"
curl -fsS http://localhost:8080/api/pass4b/ingestion/funnel | python3 -m json.tool

echo
echo "Demo V2 completed."
echo "Run summary: /tmp/raqeebxdr-validation/pass4c_v2_run_summary.json"
echo "Run id     : /tmp/raqeebxdr-validation/pass4c_v2_run_id.txt"
