from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

import requests
from fastapi import FastAPI, HTTPException
from kafka import KafkaConsumer, KafkaProducer
from kafka.errors import KafkaError, NoBrokersAvailable

from score_iforest import load_artifact, score_event


SERVICE_NAME = "layer3-ml"
PHASE = "phase05"
SCHEMA_VERSION = "raqeeb.ml.service_health.v1"

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
INPUT_TOPIC = os.getenv("ML_INPUT_TOPIC", "enriched.security")
OUTPUT_TOPIC = os.getenv("ML_OUTPUT_TOPIC", "ml.findings")
OPENSEARCH_URL = os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
ML_INDEX = os.getenv("ML_INDEX", "sec-ml-000001")
CONSUMER_GROUP = os.getenv("ML_CONSUMER_GROUP", "raqeeb-layer3-ml-phase05")
POLL_SECONDS = float(os.getenv("ML_POLL_SECONDS", "1.0"))

REPO_ROOT = Path(os.getenv("RAQEEB_REPO_ROOT", "/work"))
MODEL_CARD_PATH = Path(os.getenv("MODEL_CARD_PATH", str(REPO_ROOT / "generated/model-cards/raqeeb_iforest_v0_5.json")))
MODEL_CARD_FALLBACK_PATH = Path(os.getenv("MODEL_CARD_FALLBACK_PATH", str(REPO_ROOT / "configs/ml/model_card.json")))

app = FastAPI(title="Raqeeb XDR Layer3 ML", version="0.5.0")

state: dict[str, Any] = {
    "service": SERVICE_NAME,
    "phase": PHASE,
    "status": "starting",
    "model_loaded": False,
    "model_name": None,
    "model_version": None,
    "input_topic": INPUT_TOPIC,
    "output_topic": OUTPUT_TOPIC,
    "opensearch_index": ML_INDEX,
    "enriched_seen": 0,
    "findings_written": 0,
    "findings_published": 0,
    "last_finding_id": None,
    "last_error": None,
}

artifact: dict[str, Any] | None = None
recent_findings: list[dict[str, Any]] = []


def _json_serializer(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, default=str).encode("utf-8")


def _json_deserializer(value: bytes) -> Any:
    return json.loads(value.decode("utf-8"))


def _opensearch_preflight() -> None:
    health = requests.get(f"{OPENSEARCH_URL}/_cluster/health", timeout=10)
    health.raise_for_status()

    index = requests.get(f"{OPENSEARCH_URL}/{ML_INDEX}", timeout=10)
    if index.status_code == 404:
        raise RuntimeError(
            f"OpenSearch index {ML_INDEX} is missing. Run scripts/create_indices.sh before starting {SERVICE_NAME}."
        )
    index.raise_for_status()


def _index_finding(finding: dict[str, Any]) -> None:
    finding_id = finding["finding_id"]
    response = requests.put(
        f"{OPENSEARCH_URL}/{ML_INDEX}/_doc/{finding_id}",
        json=finding,
        timeout=15,
    )
    response.raise_for_status()


def _remember(finding: dict[str, Any]) -> None:
    recent_findings.insert(0, finding)
    del recent_findings[25:]


def _consumer_loop() -> None:
    global artifact

    try:
        artifact = load_artifact(REPO_ROOT)
        state["model_loaded"] = True
        state["model_name"] = artifact["model_name"]
        state["model_version"] = artifact["model_version"]
        _opensearch_preflight()

        producer = KafkaProducer(
            bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
            value_serializer=_json_serializer,
            key_serializer=lambda value: str(value).encode("utf-8"),
            retries=5,
        )

        consumer = KafkaConsumer(
            INPUT_TOPIC,
            bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
            group_id=CONSUMER_GROUP,
            auto_offset_reset="earliest",
            enable_auto_commit=True,
            value_deserializer=_json_deserializer,
            consumer_timeout_ms=1000,
        )

        state["status"] = "healthy"

        while True:
            for message in consumer:
                try:
                    event = message.value
                    if not isinstance(event, dict):
                        raise ValueError("Kafka event is not a JSON object")

                    state["enriched_seen"] += 1
                    finding = score_event(event, artifact)

                    _index_finding(finding)
                    state["findings_written"] += 1

                    producer.send(
                        OUTPUT_TOPIC,
                        key=finding["finding_id"],
                        value=finding,
                    )
                    producer.flush(timeout=10)
                    state["findings_published"] += 1

                    state["last_finding_id"] = finding["finding_id"]
                    state["last_error"] = None
                    _remember(finding)

                except Exception as exc:
                    state["status"] = "degraded"
                    state["last_error"] = str(exc)

            time.sleep(POLL_SECONDS)

    except (NoBrokersAvailable, KafkaError, Exception) as exc:
        state["status"] = "unhealthy"
        state["last_error"] = str(exc)


@app.on_event("startup")
def startup() -> None:
    thread = threading.Thread(target=_consumer_loop, daemon=True)
    thread.start()


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        **state,
    }


def _load_model_card() -> dict[str, Any]:
    errors: list[str] = []

    for path in [MODEL_CARD_PATH, MODEL_CARD_FALLBACK_PATH]:
        try:
            if not path.exists():
                errors.append(f"{path}: not found")
                continue

            payload = json.loads(path.read_text())

            if payload.get("schema_version") != "raqeeb.model_card.v1":
                errors.append(f"{path}: invalid schema_version")
                continue

            return {
                "schema_version": "raqeeb.ml.model_card_response.v1",
                "service": SERVICE_NAME,
                "phase": PHASE,
                "status": "available",
                "source_path": str(path),
                "is_runtime_generated": "generated/model-cards" in str(path),
                "model_loaded": bool(state.get("model_loaded")),
                "model_name": payload.get("model_name"),
                "model_version": payload.get("model_version"),
                "model_type": payload.get("model_type"),
                "model_card": payload,
            }

        except Exception as exc:
            errors.append(f"{path}: {exc}")

    raise HTTPException(
        status_code=503,
        detail={
            "schema_version": "raqeeb.ml.model_card_error.v1",
            "service": SERVICE_NAME,
            "phase": PHASE,
            "status": "unavailable",
            "errors": errors,
        },
    )


@app.get("/model-card")
def model_card() -> dict[str, Any]:
    return _load_model_card()


@app.get("/api/ml/model-card")
def model_card_alias() -> dict[str, Any]:
    return _load_model_card()


@app.get("/findings/recent")
def findings_recent(limit: int = 10) -> dict[str, Any]:
    safe_limit = max(1, min(limit, 25))
    return {
        "schema_version": "raqeeb.ml.recent_findings.v1",
        "service": SERVICE_NAME,
        "phase": PHASE,
        "count": len(recent_findings[:safe_limit]),
        "findings": recent_findings[:safe_limit],
    }


@app.post("/score")
def score_single(event: dict[str, Any]) -> dict[str, Any]:
    if artifact is None:
        local_artifact = load_artifact(REPO_ROOT)
    else:
        local_artifact = artifact

    finding = score_event(event, local_artifact)
    _index_finding(finding)
    _remember(finding)
    state["findings_written"] += 1
    state["last_finding_id"] = finding["finding_id"]
    return finding
