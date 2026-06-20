from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any

import requests
from fastapi import FastAPI
from kafka import KafkaConsumer
from kafka.errors import KafkaError, NoBrokersAvailable


SERVICE_NAME = "layer3-xai"
PHASE = "phase05"
HEALTH_SCHEMA_VERSION = "raqeeb.xai.service_health.v1"

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
INPUT_TOPIC = os.getenv("XAI_INPUT_TOPIC", "ml.findings")
OPENSEARCH_URL = os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
XAI_INDEX = os.getenv("XAI_INDEX", "sec-xai-000001")
CONSUMER_GROUP = os.getenv("XAI_CONSUMER_GROUP", "raqeeb-layer3-xai-phase05")
POLL_SECONDS = float(os.getenv("XAI_POLL_SECONDS", "1.0"))

app = FastAPI(title="Raqeeb XDR Layer3 XAI", version="0.5.0")

state: dict[str, Any] = {
    "service": SERVICE_NAME,
    "phase": PHASE,
    "status": "starting",
    "input_topic": INPUT_TOPIC,
    "opensearch_index": XAI_INDEX,
    "ml_findings_seen": 0,
    "explanations_written": 0,
    "last_explanation_id": None,
    "last_finding_id": None,
    "last_error": None,
}

recent_explanations: list[dict[str, Any]] = []


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def stable_id(prefix: str, parts: list[Any]) -> str:
    material = "|".join(str(x) for x in parts if x is not None)
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}-{digest}"


def _json_deserializer(value: bytes) -> Any:
    return json.loads(value.decode("utf-8"))


def _opensearch_preflight() -> None:
    health = requests.get(f"{OPENSEARCH_URL}/_cluster/health", timeout=10)
    health.raise_for_status()

    index = requests.get(f"{OPENSEARCH_URL}/{XAI_INDEX}", timeout=10)
    if index.status_code == 404:
        raise RuntimeError(
            f"OpenSearch index {XAI_INDEX} is missing. Run scripts/create_indices.sh before starting {SERVICE_NAME}."
        )
    index.raise_for_status()


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _feature_explanations(ml_finding: dict[str, Any]) -> list[dict[str, Any]]:
    feature_vector = ml_finding.get("feature_vector", {})
    top_drivers = ml_finding.get("top_feature_drivers", [])

    explanations: list[dict[str, Any]] = []

    if isinstance(top_drivers, list) and top_drivers:
        for driver in top_drivers[:5]:
            if not isinstance(driver, dict):
                continue

            feature = str(driver.get("feature", "unknown_feature"))
            value = _to_float(driver.get("value", feature_vector.get(feature, 0.0)))
            direction = str(driver.get("direction", "high" if value >= 0 else "low"))

            explanations.append(
                {
                    "feature": feature,
                    "value": value,
                    "direction": direction,
                    "contribution_type": "primary_driver",
                    "explanation": (
                        f"{feature} contributed to the model assessment because it was among "
                        f"the largest absolute feature values for this finding."
                    ),
                }
            )

    if not explanations and isinstance(feature_vector, dict):
        ranked = sorted(
            [(name, _to_float(value)) for name, value in feature_vector.items()],
            key=lambda item: abs(item[1]),
            reverse=True,
        )

        for feature, value in ranked[:5]:
            explanations.append(
                {
                    "feature": feature,
                    "value": value,
                    "direction": "high" if value >= 0 else "low",
                    "contribution_type": "fallback_driver",
                    "explanation": (
                        f"{feature} was selected by deterministic fallback ranking because "
                        f"top_feature_drivers was not available."
                    ),
                }
            )

    return explanations


def build_explanation(ml_finding: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(ml_finding, dict):
        raise ValueError("ML finding must be a JSON object")

    finding_id = ml_finding.get("finding_id")
    if not finding_id:
        raise ValueError("ML finding missing finding_id")

    model_name = ml_finding.get("model_name", "")
    model_version = ml_finding.get("model_version", "")
    model_type = ml_finding.get("model_type", "")

    anomaly_score = _to_float(ml_finding.get("anomaly_score"))
    anomaly_label = str(ml_finding.get("anomaly_label", "unknown"))

    explanation_id = stable_id(
        "XAI",
        [
            finding_id,
            model_name,
            model_version,
            ml_finding.get("correlation_id"),
            ml_finding.get("lineage_id"),
        ],
    )

    feature_explanations = _feature_explanations(ml_finding)

    if feature_explanations:
        top_features = ", ".join(item["feature"] for item in feature_explanations[:3])
        explanation_summary = (
            f"Isolation Forest finding {finding_id} was labelled '{anomaly_label}'. "
            f"The strongest deterministic feature drivers were: {top_features}."
        )
    else:
        explanation_summary = (
            f"Isolation Forest finding {finding_id} was labelled '{anomaly_label}', "
            "but no feature drivers were available."
        )

    now = utc_now()

    return {
        "schema_version": "raqeeb.xai.explanation.v1",
        "@timestamp": now,
        "processing_timestamp": now,
        "explanation_id": explanation_id,
        "finding_id": finding_id,
        "event_id": ml_finding.get("event_id", ""),
        "model_name": model_name,
        "model_version": model_version,
        "model_type": model_type,
        "anomaly_score": anomaly_score,
        "anomaly_label": anomaly_label,
        "is_anomaly": bool(ml_finding.get("is_anomaly", False)),
        "explanation_type": "feature_driver",
        "explanation_method": "deterministic_feature_driver_summary",
        "explanation_summary": explanation_summary,
        "feature_explanations": feature_explanations,
        "feature_vector_size": len(ml_finding.get("feature_vector", {}))
        if isinstance(ml_finding.get("feature_vector", {}), dict)
        else 0,
        "demo_run_id": ml_finding.get("demo_run_id", ""),
        "data_origin": ml_finding.get("data_origin", ""),
        "correlation_id": ml_finding.get("correlation_id", ""),
        "lineage_id": ml_finding.get("lineage_id", ""),
        "pipeline_stage": "layer3_xai",
        "source_type": ml_finding.get("source_type", ""),
        "host": ml_finding.get("host", {}),
        "user": ml_finding.get("user", {}),
        "source": ml_finding.get("source", {}),
        "event": ml_finding.get("event", {}),
        "service": {"name": SERVICE_NAME},
        "input": {
            "ml_schema_version": ml_finding.get("schema_version", ""),
            "ml_service_name": ml_finding.get("service", {}).get("name", "")
            if isinstance(ml_finding.get("service", {}), dict)
            else "",
        },
    }


def _index_explanation(explanation: dict[str, Any]) -> None:
    explanation_id = explanation["explanation_id"]
    response = requests.put(
        f"{OPENSEARCH_URL}/{XAI_INDEX}/_doc/{explanation_id}",
        json=explanation,
        timeout=15,
    )
    response.raise_for_status()


def _remember(explanation: dict[str, Any]) -> None:
    recent_explanations.insert(0, explanation)
    del recent_explanations[25:]


def _consumer_loop() -> None:
    try:
        _opensearch_preflight()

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
                    ml_finding = message.value
                    state["ml_findings_seen"] += 1

                    explanation = build_explanation(ml_finding)
                    _index_explanation(explanation)

                    state["explanations_written"] += 1
                    state["last_explanation_id"] = explanation["explanation_id"]
                    state["last_finding_id"] = explanation["finding_id"]
                    state["last_error"] = None

                    _remember(explanation)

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
        "schema_version": HEALTH_SCHEMA_VERSION,
        **state,
    }


@app.get("/explanations/recent")
def explanations_recent(limit: int = 10) -> dict[str, Any]:
    safe_limit = max(1, min(limit, 25))
    return {
        "schema_version": "raqeeb.xai.recent_explanations.v1",
        "service": SERVICE_NAME,
        "phase": PHASE,
        "count": len(recent_explanations[:safe_limit]),
        "explanations": recent_explanations[:safe_limit],
    }
