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
from .alert_risk import compute_alert_risk_profile
from .structured_matcher import match_structured_rule

app = FastAPI(title="Raqeeb XDR Layer 3 Detection", version="0.4.1")

KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
OPENSEARCH_URL = os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
RULES_PATH = Path(os.getenv("RULES_PATH", "/configs/detections/rules.yaml"))

INPUT_TOPIC = "enriched.security"
ALERTS_TOPIC = "alerts.security"

stats = {
    "service": "layer3-detection",
    "phase": "phase04-pass2b",
    "status": "starting",
    "enriched_seen": 0,
    "detections_written": 0,
    "detections_updated": 0,
    "alerts_written": 0,
    "alerts_updated": 0,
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


def nested_str(value, *path):
    cur = value
    for part in path:
        if not isinstance(cur, dict):
            return ""
        cur = cur.get(part)
    return str(cur or "")


def rule_matches(rule, event):
    if str(rule.get("match_mode") or "").lower() == "structured":
        return match_structured_rule(rule, event)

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


def correlation_scope(rule, event):
    """
    PASS2B:
    Demo events from the same scenario run must correlate into one detection/alert.

    For demo/scenario runs, group by:
      demo_run_id + rule_id + host.name + user.name + source.ip + event.dataset

    For non-demo events without a demo_run_id, preserve safer per-event behavior by
    falling back to event_id. This avoids accidental broad grouping of real data.
    """
    rule_id = str(rule.get("rule_id") or "unknown-rule")
    demo_run_id = str(event.get("demo_run_id") or "").strip()
    event_id = str(event.get("event_id") or "").strip()

    host_name = nested_str(event, "host", "name") or "unknown-host"
    user_name = nested_str(event, "user", "name") or "unknown-user"
    src_ip = nested_str(event, "source", "ip") or "unknown-source"
    dataset = nested_str(event, "event", "dataset") or "unknown-dataset"

    if demo_run_id:
        scope_id = f"demo_run:{demo_run_id}"
        scope_type = "demo_run"
    else:
        scope_id = f"event:{event_id or event.get('correlation_id') or now_iso()}"
        scope_type = "single_event"

    dedupe_key = "|".join([
        scope_id,
        rule_id,
        host_name,
        user_name,
        src_ip,
        dataset,
    ])

    return {
        "scope_type": scope_type,
        "scope_id": scope_id,
        "dedupe_key": dedupe_key,
        "rule_id": rule_id,
        "demo_run_id": demo_run_id or None,
        "host_name": host_name,
        "user_name": user_name,
        "source_ip": src_ip,
        "event_dataset": dataset,
    }


def detection_doc_id(rule, event):
    scope = correlation_scope(rule, event)
    return "det-" + str(uuid5(NAMESPACE_DNS, "detection:" + scope["dedupe_key"]))


def alert_doc_id(rule, event):
    scope = correlation_scope(rule, event)
    return "rxdr-alert-" + str(uuid5(NAMESPACE_DNS, "alert:" + scope["dedupe_key"]))


def merge_event_ids(existing, event):
    event_id = str(event.get("event_id") or "").strip()
    prior = []

    if isinstance(existing, dict):
        if isinstance(existing.get("event_ids"), list):
            prior.extend(str(x) for x in existing.get("event_ids") if x)
        elif existing.get("event_id"):
            prior.append(str(existing.get("event_id")))

    structured_event_ids = event.get(
        "_structured_event_ids"
    )

    if isinstance(structured_event_ids, list):
        prior.extend(
            str(item)
            for item in structured_event_ids
            if item
        )

    if event_id:
        prior.append(event_id)

    out = []
    seen = set()
    for item in prior:
        if item not in seen:
            out.append(item)
            seen.add(item)
    return out


def make_detection(rule, event, reason, existing=None):
    existing = existing or {}
    scope = correlation_scope(rule, event)
    event_ids = merge_event_ids(existing, event)
    event_id = existing.get("event_id") or (event_ids[0] if event_ids else event.get("event_id"))
    latest_event_id = event.get("event_id")
    created_at = existing.get("@timestamp") or now_iso()

    match_reason = reason
    if len(event_ids) > 1:
        match_reason = f"correlated {len(event_ids)} events in {scope['scope_type']} scope"

    return {
        "schema_version": "raqeeb.detection.v1",
        "@timestamp": created_at,
        "updated_at": now_iso(),
        "detection_id": detection_doc_id(rule, event),
        "event_id": event_id,
        "latest_event_id": latest_event_id,
        "event_ids": event_ids,
        "event_count": len(event_ids),
        "demo_run_id": event.get("demo_run_id"),
        "data_origin": event.get("data_origin"),
        "correlation_id": event.get("correlation_id"),
        "lineage_id": event.get("lineage_id"),
        "dedupe_key": scope["dedupe_key"],
        "correlation_scope": scope,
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
        "match_reason": match_reason,
        "matched_fields": {
            "group_by": [
                "demo_run_id",
                "rule_id",
                "host.name",
                "user.name",
                "source.ip",
                "event.dataset"
            ],
            "event_count": len(event_ids),
            "latest_event_id": latest_event_id,
            "scope_type": scope["scope_type"]
        },
        "host": event.get("host", {}),
        "user": event.get("user", {}),
        "source": event.get("source", {}),
        "event": event.get("event", {}),
        "processing_timestamp": now_iso()
    }


def make_alert(rule, event, detection, existing=None):
    existing = existing or {}
    alert_id = alert_doc_id(rule, event)
    display_suffix = alert_id[-8:].upper()
    event_ids = detection.get("event_ids") or []
    event_id = existing.get("event_id") or detection.get("event_id")
    created_at = existing.get("@timestamp") or now_iso()

    base_alert = {
        "schema_version": "raqeeb.alert.v1",
        "@timestamp": created_at,
        "updated_at": now_iso(),
        "alert_id": alert_id,
        "display_id": "RXDR-ALERT-" + display_suffix,
        "event_id": event_id,
        "latest_event_id": event.get("event_id"),
        "event_ids": event_ids,
        "event_count": len(event_ids),
        "detection_id": detection.get("detection_id"),
        "demo_run_id": event.get("demo_run_id"),
        "data_origin": event.get("data_origin"),
        "correlation_id": event.get("correlation_id"),
        "lineage_id": event.get("lineage_id"),
        "dedupe_key": detection.get("dedupe_key"),
        "correlation_scope": detection.get("correlation_scope"),
        "pipeline_stage": "layer3.alert",
        "source_type": event.get("source_type"),
        "service": {"name": "layer3-detection"},
        "rule_id": rule.get("rule_id"),
        "rule_name": rule.get("rule_name"),
        "severity": rule.get("severity"),
        "status": existing.get("status") or "new",
        "mitre": detection.get("mitre"),
        "host": event.get("host", {}),
        "user": event.get("user", {}),
        "source": event.get("source", {}),
        "event": event.get("event", {}),
        "asset_criticality_score": int(event.get("asset_criticality_score", 0)),
        "user_privilege_score": int(event.get("user_privilege_score", 0)),
        "processing_timestamp": now_iso()
    }

    base_alert.update(compute_alert_risk_profile(base_alert))

    if existing.get("status"):
        base_alert["status"] = existing.get("status")

    return base_alert


def get_doc(index, doc_id):
    url = f"{OPENSEARCH_URL}/{index}/_doc/{doc_id}"
    r = requests.get(url, timeout=5)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    payload = r.json()
    if not payload.get("found"):
        return None
    return payload.get("_source") or {}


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
            stats["last_error"] = None

            for msg in consumer:
                stats["enriched_seen"] += 1
                event = msg.value

                for rule in load_rules():
                    matched, reason = rule_matches(rule, event)
                    if not matched:
                        continue

                    det_id = detection_doc_id(rule, event)
                    al_id = alert_doc_id(rule, event)

                    existing_detection = get_doc("sec-detections-000001", det_id)
                    existing_alert = get_doc("sec-alerts-000001", al_id)

                    detection = make_detection(rule, event, reason, existing_detection)
                    alert = make_alert(rule, event, detection, existing_alert)

                    index_doc("sec-detections-000001", detection["detection_id"], detection)
                    index_doc("sec-alerts-000001", alert["alert_id"], alert)

                    producer.send(ALERTS_TOPIC, alert)
                    producer.flush()

                    if existing_detection:
                        stats["detections_updated"] += 1
                    else:
                        stats["detections_written"] += 1

                    if existing_alert:
                        stats["alerts_updated"] += 1
                    else:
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
        "phase": "phase04-pass2b",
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
