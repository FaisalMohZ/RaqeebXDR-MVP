#!/usr/bin/env bash
set -euo pipefail

API="${API:-http://localhost:8080}"
GW="${GW:-http://localhost:8098}"
OS="${OS:-http://localhost:9200}"
OUT_DIR="/tmp/raqeebxdr-validation"
OUT_JSON="${OUT_DIR}/pass4c_backend_truth.json"

mkdir -p "$OUT_DIR"

echo "== RXDR PASS 4C.0: Gateway Pipeline Truth Validation =="
echo "API: $API"
echo "GW : $GW"
echo "OS : $OS"
echo

python3 - <<'PY'
import json
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

API = "http://localhost:8080"
GW = "http://localhost:8098"
OS = "http://localhost:9200"
OUT = Path("/tmp/raqeebxdr-validation/pass4c_backend_truth.json")

def get_json(url, timeout=10):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def post_json(url, body, timeout=20):
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def os_search(index, body, timeout=20):
    return post_json(f"{OS}/{index}/_search", body, timeout=timeout)

def os_count(index, body=None, timeout=20):
    if body is None:
        body = {"query": {"match_all": {}}}
    return post_json(f"{OS}/{index}/_count", body, timeout=timeout)

def src(hit):
    return hit.get("_source", {}) or {}

def safe_get(d, *paths):
    for path in paths:
        cur = d
        ok = True
        for p in path.split("."):
            if isinstance(cur, dict) and p in cur:
                cur = cur[p]
            else:
                ok = False
                break
        if ok and cur not in (None, ""):
            return cur
    return None

report = {
    "schema_version": "raqeeb.validation.pass4c.backend_truth.v1",
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "status": "unknown",
    "checks": {},
    "counts": {},
    "notes": [],
    "failures": [],
}

# 1. Collector Gateway
try:
    health = get_json(f"{GW}/health")
    stats = get_json(f"{GW}/stats")
    report["checks"]["collector_gateway_health"] = health
    report["checks"]["collector_gateway_stats"] = stats
    if health.get("status") != "healthy":
        report["failures"].append("collector gateway is not healthy")
except Exception as e:
    report["failures"].append(f"collector gateway check failed: {e}")

# 2. Pass4B visibility APIs
for name, path in {
    "collector_gateway_visibility": "/api/pass4b/collector-gateway/visibility",
    "ingestion_funnel": "/api/pass4b/ingestion/funnel",
    "source_value_classification": "/api/pass4b/source-value-classification",
    "soc_queue_reconciliation": "/api/pass4b/soc/queue-reconciliation",
}.items():
    try:
        report["checks"][name] = get_json(API + path)
    except Exception as e:
        report["failures"].append(f"{name} failed: {e}")

# 3. Raw event source-based truth count
try:
    raw = os_search("sec-raw-events-000001", {
        "size": 10000,
        "query": {"match_all": {}},
        "sort": [{"@timestamp": {"order": "desc"}}]
    })
    raw_docs = [src(h) for h in raw.get("hits", {}).get("hits", [])]
    fleet_raw = [
        d for d in raw_docs
        if d.get("data_origin") == "gateway-endpoint-fleet-demo"
    ]
    fleet_raw_published = [
        d for d in fleet_raw
        if d.get("delivery_state") == "published" and d.get("publish_status") == "published"
    ]

    report["counts"]["raw_total_docs"] = raw.get("hits", {}).get("total", {}).get("value", len(raw_docs))
    report["counts"]["raw_gateway_endpoint_fleet_docs_source_count"] = len(fleet_raw)
    report["counts"]["raw_gateway_endpoint_fleet_published_source_count"] = len(fleet_raw_published)

    if fleet_raw:
        latest = fleet_raw[0]
        report["checks"]["latest_raw_gateway_doc_shape"] = {
            "schema_version": latest.get("schema_version"),
            "ingestion_id": latest.get("ingestion_id"),
            "event_id": latest.get("event_id"),
            "demo_run_id": latest.get("demo_run_id"),
            "data_origin": latest.get("data_origin"),
            "source_type": latest.get("source_type"),
            "collector_service": latest.get("collector_service"),
            "raw_topic": latest.get("raw_topic"),
            "delivery_state": latest.get("delivery_state"),
            "publish_status": latest.get("publish_status"),
            "replay_eligible": latest.get("replay_eligible"),
            "has_raw_event_json": bool(latest.get("raw_event_json")),
            "has_published_envelope_json": bool(latest.get("published_envelope_json")),
            "has_raw_event_sha256": bool(latest.get("raw_event_sha256")),
            "kafka_partition": latest.get("kafka_partition"),
            "kafka_offset": latest.get("kafka_offset"),
            "last_error_code": latest.get("last_error_code"),
        }
    else:
        report["failures"].append("no raw docs found for gateway-endpoint-fleet-demo")

except Exception as e:
    report["failures"].append(f"raw source-count validation failed: {e}")

# 4. Raw indexed-query check — this is expected to expose mapping/filterability issue if zero
try:
    indexed_count = os_count("sec-raw-events-000001", {
        "query": {
            "bool": {
                "must": [
                    {"match_phrase": {"data_origin": "gateway-endpoint-fleet-demo"}},
                    {"match_phrase": {"delivery_state": "published"}}
                ]
            }
        }
    })
    report["counts"]["raw_gateway_endpoint_fleet_published_indexed_query_count"] = indexed_count.get("count")
    if indexed_count.get("count") == 0 and report["counts"].get("raw_gateway_endpoint_fleet_published_source_count", 0) > 0:
        report["notes"].append(
            "Raw documents exist in _source but indexed filtering returned zero. This indicates raw index mapping/filterability gap, not ingestion failure."
        )
except Exception as e:
    report["failures"].append(f"raw indexed-query validation failed: {e}")

# 5. Normalized/enriched event count
try:
    events = os_count("sec-events-000001", {
        "query": {"match_phrase": {"data_origin": "gateway-endpoint-fleet-demo"}}
    })
    report["counts"]["sec_events_gateway_endpoint_fleet_count"] = events.get("count")
except Exception as e:
    report["failures"].append(f"sec-events count failed: {e}")

# 6. Alerts
try:
    alerts = os_search("sec-alerts-000001", {
        "size": 100,
        "query": {"match_phrase": {"data_origin": "gateway-endpoint-fleet-demo"}},
        "sort": [{"@timestamp": {"order": "desc"}}]
    })
    alert_docs = [src(h) for h in alerts.get("hits", {}).get("hits", [])]
    report["counts"]["sec_alerts_gateway_endpoint_fleet_count"] = len(alert_docs)
    report["checks"]["alerts_summary"] = [
        {
            "display_id": a.get("display_id"),
            "alert_id": a.get("alert_id"),
            "rule_id": a.get("rule_id"),
            "rule_name": a.get("rule_name"),
            "severity": a.get("severity"),
            "risk_score": a.get("risk_score"),
            "priority": a.get("priority"),
            "event_count": a.get("event_count"),
            "host": safe_get(a, "host.name"),
            "user": safe_get(a, "user.name"),
            "source_ip": safe_get(a, "source.ip"),
            "mitre": a.get("mitre"),
            "has_ml": bool(a.get("ml")),
            "has_xai_summary": bool(a.get("xai_summary")),
            "has_risk_explanation": bool(a.get("risk_explanation")),
        }
        for a in alert_docs
    ]
except Exception as e:
    report["failures"].append(f"alert validation failed: {e}")

# 7. DLQ
try:
    dlq = os_search("sec-dlq-000001", {
        "size": 20,
        "query": {"match_all": {}},
        "sort": [{"@timestamp": {"order": "desc"}}]
    })
    dlq_docs = [src(h) for h in dlq.get("hits", {}).get("hits", [])]
    report["counts"]["sec_dlq_count"] = dlq.get("hits", {}).get("total", {}).get("value", len(dlq_docs))
    report["checks"]["latest_dlq_records"] = [
        {
            "rejection_id": d.get("rejection_id"),
            "schema_version": d.get("schema_version"),
            "delivery_state": d.get("delivery_state"),
            "error_code": d.get("error_code"),
            "raw_body_size": d.get("raw_body_size"),
            "raw_body_preview": d.get("raw_body_preview"),
        }
        for d in dlq_docs[:5]
    ]
except Exception as e:
    report["failures"].append(f"DLQ validation failed: {e}")

# 8. SOC L1 queue
try:
    soc_l1 = get_json(f"{API}/api/soc/role-workflow/queue?role=soc_l1")
    q = soc_l1.get("queue") or soc_l1.get("rows") or []
    report["counts"]["soc_l1_queue_count"] = len(q)
    report["checks"]["soc_l1_first_rows"] = [
        {
            "alert_id": r.get("display_id") or r.get("alert_id"),
            "workflow_status": r.get("workflow_status") or r.get("status"),
            "owner_queue": r.get("owner_queue") or r.get("queue"),
            "assigned_to": r.get("assigned_to") or r.get("assignee"),
            "action_state": r.get("action_state"),
        }
        for r in q[:5]
    ]
except Exception as e:
    report["failures"].append(f"SOC L1 validation failed: {e}")

# Final status
report["status"] = "pass" if not report["failures"] else "fail"

OUT.write_text(json.dumps(report, indent=2, sort_keys=True))
print(json.dumps({
    "status": report["status"],
    "output": str(OUT),
    "counts": report["counts"],
    "failures": report["failures"],
    "notes": report["notes"],
}, indent=2))
PY

echo
echo "Validation artifact:"
echo "$OUT_JSON"
echo
echo "Preview:"
python3 -m json.tool "$OUT_JSON" | head -220
