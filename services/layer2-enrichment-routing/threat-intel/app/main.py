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

app = FastAPI(title="Raqeeb XDR Layer 2 Threat Intel", version="0.3.0")

KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
OPENSEARCH_URL = os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
INPUT_TOPIC = "enriched.security"
IOCS_PATH = Path(os.getenv("IOCS_PATH", "/configs/threat-intel/iocs.json"))

stats = {
    "service": "layer2-threat-intel",
    "phase": "phase03",
    "status": "starting",
    "enriched_seen": 0,
    "matches_written": 0,
    "last_error": None
}


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def load_iocs():
    try:
        return json.loads(IOCS_PATH.read_text()).get("iocs", [])
    except Exception:
        return []


def observables(event):
    values = []
    src_ip = event.get("source", {}).get("ip")
    if src_ip:
        values.append(("ip", src_ip))
    msg = str(event.get("message", ""))
    for token in msg.replace(",", " ").split():
        if "." in token:
            values.append(("domain", token.strip().lower()))
    return values


def match_event(event):
    active_iocs = load_iocs()
    obs = observables(event)
    matches = []

    for ioc in active_iocs:
        for obs_type, obs_value in obs:
            if ioc.get("type") == obs_type and str(ioc.get("value")).lower() == str(obs_value).lower():
                match_key = f"{event.get('event_id')}:{ioc.get('ioc_id')}"
                matches.append({
                    "schema_version": "raqeeb.ti.match.v1",
                    "@timestamp": now_iso(),
                    "event_id": event.get("event_id"),
                    "demo_run_id": event.get("demo_run_id"),
                    "data_origin": event.get("data_origin"),
                    "correlation_id": event.get("correlation_id"),
                    "lineage_id": event.get("lineage_id"),
                    "pipeline_stage": "layer2.threat_intel",
                    "source_type": event.get("source_type"),
                    "service": {"name": "layer2-threat-intel"},
                    "match_id": "ti-" + str(uuid5(NAMESPACE_DNS, match_key)),
                    "ioc_id": ioc.get("ioc_id"),
                    "ioc_type": ioc.get("type"),
                    "ioc_value": ioc.get("value"),
                    "ti_source": ioc.get("source"),
                    "confidence": int(ioc.get("confidence", 0)),
                    "severity": ioc.get("severity", "unknown"),
                    "description": ioc.get("description", ""),
                    "processing_timestamp": now_iso()
                })
    return matches


def index_match(match):
    url = f"{OPENSEARCH_URL}/sec-ti-matches-000001/_doc/{match['match_id']}"
    requests.put(url, json=match, timeout=5)


def loop():
    while True:
        try:
            consumer = KafkaConsumer(
                INPUT_TOPIC,
                bootstrap_servers=KAFKA_BOOTSTRAP,
                auto_offset_reset="earliest",
                enable_auto_commit=True,
                group_id="layer2-threat-intel",
                value_deserializer=lambda b: json.loads(b.decode("utf-8")),
            )
            stats["status"] = "healthy"
            for msg in consumer:
                stats["enriched_seen"] += 1
                for match in match_event(msg.value):
                    index_match(match)
                    stats["matches_written"] += 1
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


@app.get("/stats")
def get_stats():
    return stats
