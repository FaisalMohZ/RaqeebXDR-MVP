import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid5, NAMESPACE_DNS

import requests
import yaml
from fastapi import FastAPI
from kafka import KafkaConsumer, KafkaProducer

app = FastAPI(title="Raqeeb XDR Layer 3 Detection", version="0.4.0")

KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
OPENSEARCH_URL = os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
RULES_PATH = Path(os.getenv("RULES_PATH", "/configs/detections/rules.yaml"))

INPUT_TOPIC = "enriched.security"
ALERTS_TOPIC = "alerts.security"

stats = {
    "service": "layer3-detection",
    "phase": "phase04",
    "status": "starting",
    "enriched_seen": 0,
    "detections_written": 0,
    "alerts_written": 0,
    "last_error": None
}


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def load_rules():
    data = yaml.safe_load(RULES_PATH.read_text()) or {}
    return [r for r in data.get("rules", []) if r.get("enabled") is True]


def event_message(event):
    return str(event.get("message", "")).lower()


def event_dataset(event):
    return str(event.get("event", {}).get("dataset", "")).lower()


def source_ip(event):
    return str(event.get("source", {}).get("ip", ""))


def rule_matches(rule, event):
    conditions = rule.get("conditions", {})
    wanted_dataset = str(conditions.get("event_dataset", "")).lower()
    if wanted_dataset and wanted_dataset != event_dataset(event):
        return False, "event dataset did not match"

    msg = event_message(event)
    terms = [str(x).lower() for x in conditions.get("message_contains_any", [])]
    ip_list = [str(x) for x in conditions.get("source_ip_in", [])]

    message_match = any(term in msg for term in terms) if terms else True
    ip_match = source_ip(event) in ip_list if ip_list else True

    if message_match and ip_match:
        return True, "message and source_ip matched"
    if message_match:
        return True, "message matched"
    if ip_match:
        return True, "source_ip matched"

    return False, "no rule condition matched"


def make_detection(rule, event, reason):
    event_id = event.get("event_id")
    detection_id = "det-" + str(uuid5(NAMESPACE_DNS, f"{rule['rule_id']}:{event_id}"))
    return {
        "schema_version": "raqeeb.detection.v1",
        "@timestamp": now_iso(),
        "detection_id": detection_id,
        "event_id": event_id,
        "demo_run_id": event.get("demo_run_id"),
        "data_origin": event.get("data_origin"),
        "correlation_id": event.get("correlation_id"),
        "lineage_id": event.get("lineage_id"),
        "pipeline_stage": "layer3.detection",
        "source_type": event.get("source_type"),
        "service": {"name": "layer3-detection"},
        "rule_id": rule.get("rule_id"),
        "rule_name": rule.get("rule_name"),
        "rule_version": str(rule.get("version")),
        "severity": rule.get("severity"),
        "mitre": {
            "tactic": rule.get("mitre_tactic"),
            "technique": rule.get("mitre_technique"),
            "name": rule.get("mitre_name")
        },
        "match_reason": reason,
        "host": event.get("host", {}),
        "user": event.get("user", {}),
        "source": event.get("source", {}),
        "event": event.get("event", {}),
        "processing_timestamp": now_iso()
    }


def make_alert(rule, event, detection):
    alert_id = "rxdr-alert-" + str(uuid5(NAMESPACE_DNS, f"alert:{rule['rule_id']}:{event.get('event_id')}"))
    display_suffix = alert_id[-8:].upper()
    return {
        "schema_version": "raqeeb.alert.v1",
        "@timestamp": now_iso(),
        "alert_id": alert_id,
        "display_id": "RXDR-ALERT-" + display_suffix,
        "event_id": event.get("event_id"),
        "detection_id": detection.get("detection_id"),
        "demo_run_id": event.get("demo_run_id"),
        "data_origin": event.get("data_origin"),
        "correlation_id": event.get("correlation_id"),
        "lineage_id": event.get("lineage_id"),
        "pipeline_stage": "layer3.alert",
        "source_type": event.get("source_type"),
        "service": {"name": "layer3-detection"},
        "rule_id": rule.get("rule_id"),
        "rule_name": rule.get("rule_name"),
        "severity": rule.get("severity"),
        "status": "new",
        "mitre": detection.get("mitre"),
        "host": event.get("host", {}),
        "user": event.get("user", {}),
        "source": event.get("source", {}),
        "event": event.get("event", {}),
        "asset_criticality_score": int(event.get("asset_criticality_score", 0)),
        "user_privilege_score": int(event.get("user_privilege_score", 0)),
        "risk_score": 0,
        "processing_timestamp": now_iso()
    }


def index_doc(index, doc_id, doc):
    url = f"{OPENSEARCH_URL}/{index}/_doc/{doc_id}"
    r = requests.put(url, json=doc, timeout=5)
    r.raise_for_status()


def loop():
    while True:
        try:
            producer = KafkaProducer(
                bootstrap_servers=KAFKA_BOOTSTRAP,
                value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            )
            consumer = KafkaConsumer(
                INPUT_TOPIC,
                bootstrap_servers=KAFKA_BOOTSTRAP,
                auto_offset_reset="earliest",
                enable_auto_commit=True,
                group_id="layer3-detection",
                value_deserializer=lambda b: json.loads(b.decode("utf-8")),
            )
            stats["status"] = "healthy"
            for msg in consumer:
                stats["enriched_seen"] += 1
                event = msg.value
                for rule in load_rules():
                    matched, reason = rule_matches(rule, event)
                    if not matched:
                        continue

                    detection = make_detection(rule, event, reason)
                    alert = make_alert(rule, event, detection)

                    index_doc("sec-detections-000001", detection["detection_id"], detection)
                    index_doc("sec-alerts-000001", alert["alert_id"], alert)
                    producer.send(ALERTS_TOPIC, alert)
                    producer.flush()

                    stats["detections_written"] += 1
                    stats["alerts_written"] += 1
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


@app.get("/coverage")
def coverage():
    rules = load_rules()
    return {
        "schema_version": "raqeeb.mitre.coverage.v1",
        "phase": "phase04",
        "techniques": [
            {
                "technique": rule.get("mitre_technique"),
                "name": rule.get("mitre_name"),
                "covered_by_rule": rule.get("rule_id"),
                "status": "covered" if rule.get("enabled") else "disabled"
            }
            for rule in rules
        ]
    }
