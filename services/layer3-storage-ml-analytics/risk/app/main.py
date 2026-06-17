import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid5, NAMESPACE_DNS

import requests
from fastapi import FastAPI
from kafka import KafkaConsumer

app = FastAPI(title="Raqeeb XDR Layer 3 Risk", version="0.4.0")

KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
OPENSEARCH_URL = os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
IOCS_PATH = Path(os.getenv("IOCS_PATH", "/configs/threat-intel/iocs.json"))

INPUT_TOPIC = "alerts.security"

stats = {
    "service": "layer3-risk",
    "phase": "phase04",
    "status": "starting",
    "alerts_seen": 0,
    "risk_written": 0,
    "last_error": None
}


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def severity_component(severity):
    severity = str(severity).lower()
    return {
        "low": 5,
        "medium": 12,
        "high": 20,
        "critical": 20
    }.get(severity, 5)


def load_iocs():
    try:
        return json.loads(IOCS_PATH.read_text()).get("iocs", [])
    except Exception:
        return []


def ti_confidence_for_alert(alert):
    ip = str(alert.get("source", {}).get("ip", "")).lower()
    best = 0
    for ioc in load_iocs():
        if ioc.get("type") == "ip" and str(ioc.get("value", "")).lower() == ip:
            best = max(best, int(ioc.get("confidence", 0)))
    return best


def risk_level(score):
    if score >= 80:
        return "critical"
    if score >= 60:
        return "high"
    if score >= 30:
        return "medium"
    return "low"


def calculate(alert):
    base = severity_component(alert.get("severity"))
    asset = min(20, int(alert.get("asset_criticality_score", 0)))
    user = min(15, int(alert.get("user_privilege_score", 0)))
    ti_conf = ti_confidence_for_alert(alert)
    ti = min(20, round(ti_conf * 0.2, 2))
    ml = 0
    off_hours = 0

    score = min(100, round(base + asset + user + ti + ml + off_hours, 2))

    return score, {
        "base_rule_severity": base,
        "asset_criticality": asset,
        "user_privilege": user,
        "threat_intel_confidence": ti,
        "threat_intel_confidence_raw": ti_conf,
        "ml_anomaly": ml,
        "off_hours_or_unusual_behavior": off_hours
    }


def make_risk(alert):
    score, components = calculate(alert)
    risk_id = "risk-" + str(uuid5(NAMESPACE_DNS, f"risk:{alert.get('alert_id')}"))
    return {
        "schema_version": "raqeeb.risk.v1",
        "@timestamp": now_iso(),
        "risk_id": risk_id,
        "alert_id": alert.get("alert_id"),
        "display_id": alert.get("display_id"),
        "event_id": alert.get("event_id"),
        "demo_run_id": alert.get("demo_run_id"),
        "data_origin": alert.get("data_origin"),
        "correlation_id": alert.get("correlation_id"),
        "lineage_id": alert.get("lineage_id"),
        "pipeline_stage": "layer3.risk",
        "source_type": alert.get("source_type"),
        "service": {"name": "layer3-risk"},
        "rule_id": alert.get("rule_id"),
        "rule_name": alert.get("rule_name"),
        "severity": alert.get("severity"),
        "mitre": alert.get("mitre"),
        "host": alert.get("host", {}),
        "user": alert.get("user", {}),
        "source": alert.get("source", {}),
        "risk_score": score,
        "risk_level": risk_level(score),
        "components": components,
        "processing_timestamp": now_iso()
    }


def index_doc(index, doc_id, doc):
    url = f"{OPENSEARCH_URL}/{index}/_doc/{doc_id}"
    r = requests.put(url, json=doc, timeout=5)
    r.raise_for_status()


def patch_alert(alert_id, score):
    url = f"{OPENSEARCH_URL}/sec-alerts-000001/_update/{alert_id}"
    requests.post(url, json={"doc": {"risk_score": score}}, timeout=5)


def loop():
    while True:
        try:
            consumer = KafkaConsumer(
                INPUT_TOPIC,
                bootstrap_servers=KAFKA_BOOTSTRAP,
                auto_offset_reset="earliest",
                enable_auto_commit=True,
                group_id="layer3-risk",
                value_deserializer=lambda b: json.loads(b.decode("utf-8")),
            )
            stats["status"] = "healthy"
            for msg in consumer:
                stats["alerts_seen"] += 1
                alert = msg.value
                risk = make_risk(alert)
                index_doc("sec-risk-000001", risk["risk_id"], risk)
                patch_alert(alert.get("alert_id"), risk["risk_score"])
                stats["risk_written"] += 1
        except Exception as exc:
            stats["status"] = "degraded"
            stats["last_error"] = str(exc)
            time.sleep(5)


@app.on_event("startup")
def startup():
    threading.Thread(target=loop, daemon=True).start()


@app.get("/health")
def health():
    return stats
