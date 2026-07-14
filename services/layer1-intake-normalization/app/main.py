import json
import os
import threading
import time
from datetime import datetime, timezone
from uuid import uuid4

import requests
from fastapi import FastAPI
from kafka import KafkaConsumer, KafkaProducer

app = FastAPI(title="Raqeeb XDR Layer 1 Normalizer", version="0.2.0")

KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
OPENSEARCH_URL = os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")

RAW_TOPIC = "raw.endpoint"
NORMALIZED_TOPIC = "normalized.security"
DLQ_TOPIC = "dlq.invalid"

stats = {
    "service": "layer1-normalizer",
    "phase": "phase02",
    "status": "starting",
    "raw_seen": 0,
    "normalized_written": 0,
    "dlq_written": 0,
    "last_error": None,
}


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def validate_raw(event):
    required = ["event_id", "demo_run_id", "data_origin", "correlation_id", "lineage_id", "source_type"]
    missing = [field for field in required if not event.get(field)]
    if missing:
        return False, "missing required fields: " + ",".join(missing)
    return True, "valid"


def normalize(event):
    # PASS5_PREALERT_FIELD_CONTRACT
    #
    # Preserve structured telemetry required by pre-alert analytics.
    # This function does not assign risk, severity, anomaly status,
    # alert status, XAI conclusions or playbook eligibility.

    raw_host = event.get("host")
    host = dict(raw_host) if isinstance(raw_host, dict) else {}
    host.setdefault(
        "name",
        event.get("host_name", "unknown"),
    )

    raw_user = event.get("user")
    user = dict(raw_user) if isinstance(raw_user, dict) else {}
    user.setdefault(
        "name",
        event.get("user_name", "unknown"),
    )

    raw_source = event.get("source")
    source = (
        dict(raw_source)
        if isinstance(raw_source, dict)
        else {}
    )
    source.setdefault(
        "ip",
        event.get("source_ip", "0.0.0.0"),
    )

    raw_event = event.get("event")
    original_event = (
        raw_event
        if isinstance(raw_event, dict)
        else {}
    )

    normalized_event = {
        "dataset": original_event.get(
            "dataset",
            event.get("event_dataset", "endpoint"),
        )
    }

    for field_name in (
        "action",
        "outcome",
        "category",
        "type",
        "kind",
        "code",
        "sequence",
    ):
        if field_name in original_event:
            normalized_event[field_name] = (
                original_event.get(field_name)
            )

    normalized = {
        "schema_version": "raqeeb.event.v1",
        "@timestamp": event.get("@timestamp") or now_iso(),
        "event_id": event["event_id"],
        "demo_run_id": event["demo_run_id"],
        "data_origin": event["data_origin"],
        "correlation_id": event["correlation_id"],
        "lineage_id": event["lineage_id"],
        "pipeline_stage": "layer1.normalized",
        "source_type": event["source_type"],
        "host": host,
        "user": user,
        "source": source,
        "event": normalized_event,
        "service": {"name": "layer1-normalizer"},
        "message": str(event.get("message", ""))[:500],
        "processing_timestamp": now_iso(),
    }

    for field_name in (
        "simulation_profile",
        "source_value_class",
        "tenant_id",
        "source_id",
        "collector_id",
    ):
        if field_name in event:
            normalized[field_name] = event.get(field_name)

    for field_name in (
        "destination",
        "process",
        "dns",
        "network",
        "file",
        "asset",
        "labels",
        "observer",
        "url",
        "http",
    ):
        field_value = event.get(field_name)

        if isinstance(field_value, dict):
            normalized[field_name] = field_value

    return normalized


def dlq_record(raw_payload, reason):
    return {
        "schema_version": "raqeeb.dlq.v1",
        "@timestamp": now_iso(),
        "event_id": raw_payload.get("event_id") or "dlq-" + str(uuid4()),
        "demo_run_id": raw_payload.get("demo_run_id", "unknown"),
        "data_origin": raw_payload.get("data_origin", "unknown"),
        "correlation_id": raw_payload.get("correlation_id", "unknown"),
        "lineage_id": raw_payload.get("lineage_id", "unknown"),
        "pipeline_stage": "layer1.dlq",
        "source_type": raw_payload.get("source_type", "unknown"),
        "service": {"name": "layer1-normalizer"},
        "status": "rejected",
        "reason": reason,
        "raw_preview": json.dumps(raw_payload)[:1000],
        "processing_timestamp": now_iso(),
    }


def index_dlq(record):
    url = f"{OPENSEARCH_URL}/sec-dlq-000001/_doc/{record['event_id']}"
    requests.put(url, json=record, timeout=5)


def loop():
    while True:
        try:
            producer = KafkaProducer(
                bootstrap_servers=KAFKA_BOOTSTRAP,
                value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            )
            consumer = KafkaConsumer(
                RAW_TOPIC,
                bootstrap_servers=KAFKA_BOOTSTRAP,
                auto_offset_reset="earliest",
                enable_auto_commit=True,
                group_id="layer1-normalizer",
                value_deserializer=lambda b: json.loads(b.decode("utf-8")),
            )
            stats["status"] = "healthy"
            for msg in consumer:
                stats["raw_seen"] += 1
                raw = msg.value
                ok, reason = validate_raw(raw)
                if ok:
                    producer.send(NORMALIZED_TOPIC, normalize(raw))
                    producer.flush()
                    stats["normalized_written"] += 1
                else:
                    rec = dlq_record(raw, reason)
                    producer.send(DLQ_TOPIC, rec)
                    producer.flush()
                    index_dlq(rec)
                    stats["dlq_written"] += 1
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
