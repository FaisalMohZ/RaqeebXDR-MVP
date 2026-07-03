"""Raqeeb XDR Collector Gateway.

Pass 4A Stage 2B implements:

- GET /health
- GET /stats

Raw telemetry ingestion is intentionally deferred to the next stage.

This service does not create detections, alerts, cases, workflow state,
response actions, suppression decisions, or risk/XAI records.
"""

from __future__ import annotations

import logging
import os
import threading
from datetime import datetime, timezone
from time import perf_counter
from typing import Any

import requests
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from kafka import KafkaProducer


SERVICE_NAME = "collector-gateway"

KAFKA_BOOTSTRAP_SERVERS = os.getenv(
    "KAFKA_BOOTSTRAP_SERVERS",
    "kafka:9092",
)

OPENSEARCH_URL = os.getenv(
    "OPENSEARCH_URL",
    "http://opensearch:9200",
).rstrip("/")

RAW_ENDPOINT_TOPIC = os.getenv(
    "RAW_ENDPOINT_TOPIC",
    "raw.endpoint",
)

RAW_EVENTS_INDEX = os.getenv(
    "RAW_EVENTS_INDEX",
    "sec-raw-events-000001",
)

DEPENDENCY_TIMEOUT_SECONDS = float(
    os.getenv(
        "COLLECTOR_DEPENDENCY_TIMEOUT_SECONDS",
        "3",
    )
)

TOKEN_REQUIRED = (
    os.getenv(
        "COLLECTOR_GATEWAY_REQUIRE_TOKEN",
        "false",
    )
    .strip()
    .lower()
    == "true"
)

STARTED_AT = datetime.now(timezone.utc).isoformat()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format=(
        "%(asctime)s "
        "service=collector-gateway "
        "level=%(levelname)s "
        "%(message)s"
    ),
)

LOGGER = logging.getLogger(SERVICE_NAME)

app = FastAPI(
    title="Raqeeb XDR Collector Gateway",
    version="0.1.0",
    docs_url="/docs",
    redoc_url=None,
)

_STATS_LOCK = threading.Lock()

_STATS: dict[str, Any] = {
    "received": 0,
    "validated": 0,
    "raw_indexed": 0,
    "published": 0,
    "publish_failed": 0,
    "rejected": 0,
    "last_event_at": None,
    "last_error_code": None,
}


def utc_now() -> str:
    """Return the current UTC time as an ISO-8601 value."""

    return datetime.now(timezone.utc).isoformat()


def stats_snapshot() -> dict[str, Any]:
    """Return a thread-safe copy of process-local statistics."""

    with _STATS_LOCK:
        return dict(_STATS)


def check_opensearch() -> tuple[str, str | None]:
    """Check OpenSearch without changing platform state."""

    try:
        response = requests.get(
            f"{OPENSEARCH_URL}/_cluster/health",
            timeout=DEPENDENCY_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        return "reachable", None

    except requests.RequestException as exc:
        LOGGER.warning(
            "event=dependency_check "
            "dependency=opensearch "
            "result=failed "
            "error_type=%s",
            type(exc).__name__,
        )
        return "unreachable", "opensearch_unreachable"


def check_raw_index() -> tuple[str, str | None]:
    """Confirm that the raw-events index exists."""

    try:
        response = requests.head(
            f"{OPENSEARCH_URL}/{RAW_EVENTS_INDEX}",
            timeout=DEPENDENCY_TIMEOUT_SECONDS,
        )

        if response.status_code == 200:
            return "ready", None

        if response.status_code == 404:
            return "missing", "raw_index_missing"

        return "unavailable", "raw_index_check_failed"

    except requests.RequestException as exc:
        LOGGER.warning(
            "event=dependency_check "
            "dependency=raw_index "
            "result=failed "
            "error_type=%s",
            type(exc).__name__,
        )
        return "unavailable", "raw_index_check_failed"


def check_kafka() -> tuple[str, str | None]:
    """Confirm Kafka connectivity and raw.endpoint topic metadata.

    This check does not publish a message.
    """

    producer: KafkaProducer | None = None

    try:
        producer = KafkaProducer(
            bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
            request_timeout_ms=3000,
            api_version_auto_timeout_ms=3000,
            max_block_ms=3000,
            retries=0,
        )

        partitions = producer.partitions_for(
            RAW_ENDPOINT_TOPIC
        )

        if partitions:
            return "reachable", None

        return (
            "unreachable",
            "raw_topic_metadata_unavailable",
        )

    except Exception as exc:
        LOGGER.warning(
            "event=dependency_check "
            "dependency=kafka "
            "result=failed "
            "error_type=%s",
            type(exc).__name__,
        )
        return "unreachable", "kafka_unreachable"

    finally:
        if producer is not None:
            try:
                producer.close(timeout=1)
            except Exception:
                LOGGER.warning(
                    "event=kafka_producer_close "
                    "result=failed"
                )


@app.get("/health")
def health() -> JSONResponse:
    """Return strict dependency-aware gateway readiness."""

    started = perf_counter()

    kafka_state, kafka_error = check_kafka()
    opensearch_state, opensearch_error = (
        check_opensearch()
    )
    raw_index_state, raw_index_error = (
        check_raw_index()
    )

    error_codes = [
        error
        for error in (
            kafka_error,
            opensearch_error,
            raw_index_error,
        )
        if error is not None
    ]

    all_dependencies_ready = (
        kafka_state == "reachable"
        and opensearch_state == "reachable"
        and raw_index_state == "ready"
    )

    if all_dependencies_ready:
        status = "healthy"
        http_status = 200
    else:
        status = "degraded"
        http_status = 503

    payload = {
        "schema_version": (
            "raqeeb.collector.health.v1"
        ),
        "service": SERVICE_NAME,
        "status": status,
        "dependencies": {
            "kafka": kafka_state,
            "opensearch": opensearch_state,
            "raw_index": raw_index_state,
        },
        "configuration": {
            "raw_topic": RAW_ENDPOINT_TOPIC,
            "raw_index": RAW_EVENTS_INDEX,
            "token_required": TOKEN_REQUIRED,
        },
        "error_codes": error_codes,
        "checked_at": utc_now(),
        "duration_ms": round(
            (perf_counter() - started) * 1000,
            2,
        ),
    }

    return JSONResponse(
        status_code=http_status,
        content=payload,
    )


@app.get("/stats")
def stats() -> dict[str, Any]:
    """Return process-local Collector Gateway counters."""

    return {
        "schema_version": (
            "raqeeb.collector.stats.v1"
        ),
        "service": SERVICE_NAME,
        "status": "ready",
        "started_at": STARTED_AT,
        "scope": "process_local",
        "reset_behavior": (
            "Counters reset when the container "
            "restarts."
        ),
        "counters": stats_snapshot(),
        "reported_at": utc_now(),
    }
