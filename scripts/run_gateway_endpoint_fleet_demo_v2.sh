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
echo "Goal: 100 mixed security logs + 3 malformed raw-stream records -> gateway/Kafka -> events/DLQ -> 15 alerts -> SOC L1"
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
        "destination": {
            "ip": "185.199.110.153" if seq in (6, 7, 8) else None,
            "domain": "c2-demo.test" if seq in (8, 9) else ("evil-login.test" if seq in (2, 3, 4, 5) else None)
        },
        "domain": "evil-login.test" if seq in (2, 3, 4, 5) else ("c2-demo.test" if seq in (8, 9) else None),
        "file": {
            "hash": {
                "md5": "44d88612fea8a8f36de82e1278abb02f" if seq in (8, 9) else None
            }
        },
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
    make_event("finance", 1, "auth", "login", "failure", "multiple failed logins observed for finance.user from suspicious source 10.10.10.5", "high", "10.10.10.5", "finance.user", "high"),
    make_event("finance", 2, "auth", "login", "failure", "failed login count threshold exceeded for finance.user referencing evil-login.test referencing evil-login.test", "high", "10.10.10.5", "finance.user", "high"),
    make_event("finance", 3, "auth", "login", "failure", "multiple failed logins observed from source 10.10.10.5 and phishing domain evil-login.test", "high", "10.10.10.5", "finance.user", "high"),
    make_event("finance", 4, "auth", "login", "success", "brute force success after failed login count for finance.user from evil-login.test from evil-login.test", "high", "10.10.10.5", "finance.user", "high"),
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


# RXDR-RULE-0015
events += [
    make_event("finance", 5, "identity", "login", "success", "impossible travel identity signal suspicious sign-in geography impossible travel login via evil-login.test via evil-login.test", "medium", "10.10.10.5", "finance.user", "high"),
]

# RXDR-RULE-0007, 0008, 0012
events += [
    make_event("itadmin", 4, "process", "task_create", "success", "suspicious scheduled task schtasks persistence scheduled task persistence", "high", "10.10.20.15", "admin.user", "high"),
    make_event("itadmin", 5, "process", "memory_access", "success", "credential dumping lsass memory dump mimikatz-like behavior", "critical", "10.10.20.15", "admin.user", "high"),
    make_event("itadmin", 6, "cloud", "iam_policy_update", "success", "cloud iam policy changed privilege escalation policy attached suspicious iam permission update", "high", "10.10.20.15", "admin.user", "high"),
]

# RXDR-RULE-0013, 0014
events += [
    make_event("dev", 3, "kubernetes", "exec", "success", "kubectl exec suspicious shell exec into pod container shell spawned", "high", "10.10.30.25", "dev.user", "high"),
    make_event("dev", 4, "security", "tamper", "success", "endpoint protection disabled security agent tamper defender service stopped", "critical", "10.10.30.25", "dev.user", "high"),
]

# RXDR-RULE-0009
events += [
    make_event("hr", 4, "network", "upload", "success", "large outbound transfer possible exfiltration unusual upload volume", "high", "10.10.40.11", "hr.user", "high"),
]

# RXDR-RULE-0010, 0011
events += [
    make_event("reception", 1, "process", "process_start", "success", "temp directory execution suspicious executable from temp user-writable path execution", "medium", "10.10.50.8", "frontdesk.user", "medium"),
    make_event("reception", 2, "network", "connection_blocked", "failure", "firewall deny spike repeated blocked outbound connection blocked egress attempts", "medium", "10.10.50.8", "frontdesk.user", "medium"),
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
        "RXDR-RULE-0006",
        "RXDR-RULE-0007",
        "RXDR-RULE-0008",
        "RXDR-RULE-0009",
        "RXDR-RULE-0010",
        "RXDR-RULE-0011",
        "RXDR-RULE-0012",
        "RXDR-RULE-0013",
        "RXDR-RULE-0014",
        "RXDR-RULE-0015"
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


if [ "${INCLUDE_DLQ_MALFUNCTIONS:-true}" = "true" ]; then
  echo
  echo "== Injecting 3 normalization-malfunction records into raw.endpoint =="
  echo "These records represent malformed raw telemetry that reached the raw stream and failed Layer 1 normalization."

  docker compose exec -T \
    -e RUN_ID="${RUN_ID}" \
    -e DATA_ORIGIN="${DATA_ORIGIN}" \
    dashboard-api python - <<'RAQEEB_FLEET_DLQ_PY'
import json
import os
from datetime import datetime, timezone
from confluent_kafka import Producer

run_id = os.environ["RUN_ID"]
data_origin = os.environ["DATA_ORIGIN"]

producer = Producer({
    "bootstrap.servers": "kafka:9092",
    "client.id": "raqeeb-unified-fleet-dlq-producer",
})

records = [
    {
        "proof_run_id": run_id,
        "demo_run_id": run_id,
        "data_origin": data_origin,
        "source_type": "endpoint",
        "scenario": "normalization_malfunction_missing_event_id",
        "message": "malformed endpoint telemetry missing event_id for Layer 1 DLQ demonstration",
        "@timestamp": datetime.now(timezone.utc).isoformat(),
    },
    {
        "proof_run_id": run_id,
        "event_id": "",
        "demo_run_id": run_id,
        "data_origin": data_origin,
        "source_type": "firewall",
        "scenario": "normalization_malfunction_empty_event_id",
        "message": "malformed firewall telemetry empty event_id for Layer 1 DLQ demonstration",
        "@timestamp": datetime.now(timezone.utc).isoformat(),
    },
    {
        "proof_run_id": run_id,
        "event_id": None,
        "demo_run_id": run_id,
        "data_origin": data_origin,
        "correlation_id": "",
        "lineage_id": "",
        "source_type": "cloud",
        "scenario": "normalization_malfunction_null_event_id_empty_lineage",
        "message": "malformed cloud telemetry null event_id and missing lineage for Layer 1 DLQ demonstration",
        "@timestamp": datetime.now(timezone.utc).isoformat(),
    },
]

delivered = []

def cb(err, msg):
    if err:
        raise RuntimeError(str(err))
    delivered.append({
        "topic": msg.topic(),
        "partition": msg.partition(),
        "offset": msg.offset(),
    })

for record in records:
    producer.produce(
        "raw.endpoint",
        key=run_id,
        value=json.dumps(record).encode("utf-8"),
        callback=cb,
    )

producer.flush(10)

print(json.dumps({
    "status": "published",
    "topic": "raw.endpoint",
    "demo_run_id": run_id,
    "data_origin": data_origin,
    "malformed_records_sent": len(records),
    "expected_downstream": {
        "layer1": "reject",
        "kafka_topic": "dlq.invalid",
        "opensearch_index": "sec-dlq-000001"
    },
    "delivery": delivered,
}, indent=2))
RAQEEB_FLEET_DLQ_PY

  echo "Waiting for DLQ processing..."
  sleep 8
else
  echo
  echo "DLQ malfunction injection skipped because INCLUDE_DLQ_MALFUNCTIONS=false"
fi
