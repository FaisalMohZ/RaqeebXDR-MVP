import json
import os
import threading
import time
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import requests
from fastapi import FastAPI
from kafka import KafkaConsumer, KafkaProducer

app = FastAPI(title="Raqeeb XDR Layer 2 Enrichment", version="0.3.0")

KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
OPENSEARCH_URL = os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
INPUT_TOPIC = "normalized.security"
OUTPUT_TOPIC = "enriched.security"

ASSETS_PATH = Path(os.getenv("ASSETS_PATH", "/configs/policies/assets.json"))
USERS_PATH = Path(os.getenv("USERS_PATH", "/configs/policies/users.json"))

stats = {
    "service": "layer2-enrichment",
    "phase": "phase03",
    "status": "starting",
    "normalized_seen": 0,
    "enriched_written": 0,
    "indexed_events": 0,
    "last_error": None
}


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def load_json(path):
    try:
        return json.loads(path.read_text())
    except Exception:
        return {}


def context_for_event(event):
    assets = load_json(ASSETS_PATH).get("assets", {})
    users = load_json(USERS_PATH).get("users", {})

    host_name = event.get("host", {}).get("name", "unknown")
    user_name = event.get("user", {}).get("name", "unknown")

    asset = assets.get(host_name) or assets.get("unknown", {})
    user = users.get(user_name) or users.get("unknown", {})

    return asset, user


def enrich(event):
    enriched = deepcopy(event)
    asset, user = context_for_event(event)

    enriched["schema_version"] = "raqeeb.enriched.event.v1"
    enriched["pipeline_stage"] = "layer2.enriched"
    enriched["service"] = {"name": "layer2-enrichment"}
    enriched["asset"] = asset
    enriched["identity"] = user
    enriched["asset_criticality_score"] = int(asset.get("asset_criticality_score", 0))
    enriched["user_privilege_score"] = int(user.get("user_privilege_score", 0))
    enriched["processing_timestamp"] = now_iso()
    return enriched


def index_event(event):
    event_id = event.get("event_id")
    url = f"{OPENSEARCH_URL}/sec-events-000001/_doc/{event_id}"
    requests.put(url, json=event, timeout=5)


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
                group_id="layer2-enrichment",
                value_deserializer=lambda b: json.loads(b.decode("utf-8")),
            )
            stats["status"] = "healthy"
            for msg in consumer:
                stats["normalized_seen"] += 1
                enriched = enrich(msg.value)
                producer.send(OUTPUT_TOPIC, enriched)
                producer.flush()
                stats["enriched_written"] += 1
                index_event(enriched)
                stats["indexed_events"] += 1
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
