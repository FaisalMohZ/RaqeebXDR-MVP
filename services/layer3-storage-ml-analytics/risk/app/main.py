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
from .risk_profile import compute_risk_profile

app = FastAPI(title="Raqeeb XDR Layer 3 Risk", version="0.4.0")

KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
OPENSEARCH_URL = os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
IOCS_PATH = Path(os.getenv("IOCS_PATH", "/configs/threat-intel/iocs.json"))

INPUT_TOPIC = "alerts.security"
RISK_INDEX = "sec-risk-000001"
XAI_INDEX = "sec-xai-000001"
ALERT_INDEX = "sec-alerts-000001"

stats = {
    "service": "layer3-risk",
    "phase": "phase04",
    "status": "starting",
    "alerts_seen": 0,
    "risk_written": 0,
    "xai_written": 0,
    "alerts_patched": 0,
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


def enrich_alert_for_risk(alert):
    enriched = dict(alert or {})
    ti_conf = ti_confidence_for_alert(enriched)

    if ti_conf:
        enriched["threat_intel_confidence"] = ti_conf
        enriched["threat_intel_confidence_raw"] = ti_conf
        enriched["ioc_match"] = True

    return enriched


def make_risk_and_xai(alert):
    enriched = enrich_alert_for_risk(alert)
    profile = compute_risk_profile(enriched)

    alert_id = enriched.get("alert_id")
    risk_id = "risk-" + str(uuid5(NAMESPACE_DNS, f"risk:{alert_id}"))
    xai_id = "xai-" + str(uuid5(NAMESPACE_DNS, f"xai:{alert_id}"))

    common = {
        "@timestamp": now_iso(),
        "alert_id": alert_id,
        "display_id": enriched.get("display_id"),
        "event_id": enriched.get("event_id"),
        "latest_event_id": enriched.get("latest_event_id"),
        "event_ids": enriched.get("event_ids", []),
        "event_count": enriched.get("event_count"),
        "detection_id": enriched.get("detection_id"),
        "demo_run_id": enriched.get("demo_run_id"),
        "data_origin": enriched.get("data_origin"),
        "correlation_id": enriched.get("correlation_id"),
        "lineage_id": enriched.get("lineage_id"),
        "dedupe_key": enriched.get("dedupe_key"),
        "correlation_scope": enriched.get("correlation_scope"),
        "pipeline_stage": "layer3.risk",
        "source_type": enriched.get("source_type"),
        "service": {"name": "layer3-risk"},
        "rule_id": enriched.get("rule_id"),
        "rule_name": enriched.get("rule_name"),
        "mitre": enriched.get("mitre"),
        "host": enriched.get("host", {}),
        "user": enriched.get("user", {}),
        "source": enriched.get("source", {}),
        "event": enriched.get("event", {}),
        "processing_timestamp": now_iso()
    }

    risk_doc = {
        "schema_version": "raqeeb.risk.v1",
        "risk_id": risk_id,
        **common,
        **profile,
        "components": profile.get("risk_components", {})
    }

    xai_doc = {
        "schema_version": "raqeeb.xai.alert_explanation.v1",
        "xai_id": xai_id,
        **common,
        "pipeline_stage": "layer3.xai",
        "risk_score": profile.get("risk_score"),
        "risk_band": profile.get("risk_band"),
        "risk_level": profile.get("risk_level"),
        "severity": profile.get("severity"),
        "priority": profile.get("priority"),
        "risk_formula_version": profile.get("risk_formula_version"),
        "risk_components": profile.get("risk_components", {}),
        "ml": profile.get("ml", {}),
        "xai_summary": profile.get("xai_summary"),
        "risk_explanation": profile.get("risk_explanation", []),
        "top_risk_drivers": profile.get("top_risk_drivers", [])
    }

    return profile, risk_doc, xai_doc


def index_doc(index, doc_id, doc):
    url = f"{OPENSEARCH_URL}/{index}/_doc/{doc_id}"
    r = requests.put(url, json=doc, timeout=5)
    r.raise_for_status()


def patch_alert(alert_id, profile):
    if not alert_id:
        return

    patch_doc = {
        "risk_score": profile.get("risk_score"),
        "risk_band": profile.get("risk_band"),
        "risk_level": profile.get("risk_level"),
        "severity": profile.get("severity"),
        "priority": profile.get("priority"),
        "risk_formula_version": profile.get("risk_formula_version"),
        "risk_components": profile.get("risk_components", {}),
        "ml": profile.get("ml", {}),
        "xai_summary": profile.get("xai_summary"),
        "risk_explanation": profile.get("risk_explanation", []),
        "top_risk_drivers": profile.get("top_risk_drivers", [])
    }

    url = f"{OPENSEARCH_URL}/{ALERT_INDEX}/_update/{alert_id}"
    r = requests.post(url, json={"doc": patch_doc}, timeout=5)
    r.raise_for_status()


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
                profile, risk_doc, xai_doc = make_risk_and_xai(alert)

                index_doc(RISK_INDEX, risk_doc["risk_id"], risk_doc)
                stats["risk_written"] += 1

                index_doc(XAI_INDEX, xai_doc["xai_id"], xai_doc)
                stats["xai_written"] += 1

                patch_alert(alert.get("alert_id"), profile)
                stats["alerts_patched"] += 1
                stats["last_error"] = None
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
