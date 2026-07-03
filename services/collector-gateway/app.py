"""Raqeeb XDR Collector Gateway.

Pass 4A capabilities:

- GET /health
- GET /stats
- POST /v1/ingest/raw

Accepted raw telemetry is preserved in OpenSearch before it is published
to Kafka. The service does not perform normalization, enrichment,
detection, risk scoring, XAI, case management, workflow actions, or
automated response.

Delivery is at-least-once. OpenSearch and Kafka are separate systems and
the gateway does not claim transactional or exactly-once delivery.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import secrets
import threading
import uuid
from datetime import datetime, timezone
from time import perf_counter
from typing import Any
from urllib.parse import quote

import requests
from fastapi import FastAPI, Request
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

DLQ_INDEX = os.getenv(
    "DLQ_INDEX",
    "sec-dlq-000001",
)

DEPENDENCY_TIMEOUT_SECONDS = float(
    os.getenv(
        "COLLECTOR_DEPENDENCY_TIMEOUT_SECONDS",
        "3",
    )
)

PUBLISH_TIMEOUT_SECONDS = float(
    os.getenv(
        "COLLECTOR_PUBLISH_TIMEOUT_SECONDS",
        "5",
    )
)

MAX_BODY_BYTES = int(
    os.getenv(
        "COLLECTOR_MAX_BODY_BYTES",
        "262144",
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

COLLECTOR_TOKEN = os.getenv(
    "COLLECTOR_GATEWAY_TOKEN",
    "",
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
    version="0.2.0",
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
    """Return the current UTC time in ISO-8601 format."""

    return datetime.now(timezone.utc).isoformat()


def stats_snapshot() -> dict[str, Any]:
    """Return a thread-safe copy of process-local counters."""

    with _STATS_LOCK:
        return dict(_STATS)


def update_stats(
    counter: str | None = None,
    *,
    event_at: str | None = None,
    error_code: str | None = None,
    clear_error: bool = False,
) -> None:
    """Safely update process-local counters and status."""

    with _STATS_LOCK:
        if counter is not None:
            if counter not in _STATS:
                raise ValueError(
                    f"Unknown statistics counter: {counter}"
                )

            if not isinstance(_STATS[counter], int):
                raise ValueError(
                    f"Statistics field is not a counter: {counter}"
                )

            _STATS[counter] += 1

        if event_at is not None:
            _STATS["last_event_at"] = event_at

        if clear_error:
            _STATS["last_error_code"] = None
        elif error_code is not None:
            _STATS["last_error_code"] = error_code


def check_opensearch() -> tuple[str, str | None]:
    """Check OpenSearch availability without changing state."""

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
    """Confirm the raw-event index exists."""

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
    """Confirm Kafka and raw.endpoint metadata availability."""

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


def token_configuration_ready() -> bool:
    """Return whether token configuration is usable."""

    if not TOKEN_REQUIRED:
        return True

    return bool(COLLECTOR_TOKEN)


def extract_supplied_token(request: Request) -> str:
    """Read a collector token without logging or exposing it."""

    header_token = request.headers.get(
        "x-collector-token",
        "",
    )

    if header_token:
        return header_token

    authorization = request.headers.get(
        "authorization",
        "",
    )

    scheme, separator, value = authorization.partition(" ")

    if (
        separator
        and scheme.lower() == "bearer"
        and value
    ):
        return value.strip()

    return ""


def token_is_authorized(request: Request) -> bool:
    """Validate the optional static collector token."""

    if not TOKEN_REQUIRED:
        return True

    if not COLLECTOR_TOKEN:
        return False

    supplied_token = extract_supplied_token(request)

    if not supplied_token:
        return False

    return secrets.compare_digest(
        supplied_token,
        COLLECTOR_TOKEN,
    )


def nonempty_string(value: Any) -> str | None:
    """Return a stripped string value or None."""

    if value is None:
        return None

    text = str(value).strip()

    return text or None


def nested_value(
    payload: dict[str, Any],
    parent: str,
    child: str,
) -> Any:
    """Safely read a nested dictionary field."""

    value = payload.get(parent)

    if not isinstance(value, dict):
        return None

    return value.get(child)


def build_compatible_envelope(
    payload: dict[str, Any],
    *,
    ingestion_id: str,
    received_at: str,
) -> dict[str, Any]:
    """Create a Layer 1 compatible event envelope.

    Existing external fields are preserved. Internal compatibility fields
    are generated only when the client did not provide valid values.
    """

    event_id = nonempty_string(
        payload.get("event_id")
    ) or f"EVT-{uuid.uuid4().hex[:16]}"

    demo_run_id = nonempty_string(
        payload.get("demo_run_id")
    ) or f"external-{ingestion_id}"

    data_origin = nonempty_string(
        payload.get("data_origin")
    ) or "external"

    correlation_id = nonempty_string(
        payload.get("correlation_id")
    ) or f"corr-{event_id}"

    lineage_id = nonempty_string(
        payload.get("lineage_id")
    ) or f"lin-{event_id}"

    source_type = (
        nonempty_string(payload.get("source_type"))
        or nonempty_string(
            nested_value(
                payload,
                "agent",
                "type",
            )
        )
        or nonempty_string(
            nested_value(
                payload,
                "event",
                "module",
            )
        )
        or "external"
    )

    event_timestamp = nonempty_string(
        payload.get("@timestamp")
    ) or received_at

    envelope = dict(payload)

    envelope.update(
        {
            "@timestamp": event_timestamp,
            "event_id": event_id,
            "demo_run_id": demo_run_id,
            "data_origin": data_origin,
            "correlation_id": correlation_id,
            "lineage_id": lineage_id,
            "source_type": source_type,
            "collector": {
                "service": SERVICE_NAME,
                "ingestion_id": ingestion_id,
                "received_at": received_at,
            },
        }
    )

    return envelope


def canonical_json(value: Any) -> str:
    """Serialize a JSON-compatible value deterministically."""

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def put_document(
    index_name: str,
    document_id: str,
    document: dict[str, Any],
) -> None:
    """Create or replace a document in an existing index."""

    encoded_id = quote(
        document_id,
        safe="",
    )

    response = requests.put(
        (
            f"{OPENSEARCH_URL}/"
            f"{index_name}/_doc/{encoded_id}"
        ),
        json=document,
        timeout=DEPENDENCY_TIMEOUT_SECONDS,
    )

    response.raise_for_status()


def update_document(
    index_name: str,
    document_id: str,
    fields: dict[str, Any],
) -> None:
    """Update selected fields on an existing document."""

    encoded_id = quote(
        document_id,
        safe="",
    )

    response = requests.post(
        (
            f"{OPENSEARCH_URL}/"
            f"{index_name}/_update/{encoded_id}"
        ),
        json={
            "doc": fields,
        },
        timeout=DEPENDENCY_TIMEOUT_SECONDS,
    )

    response.raise_for_status()


def record_dlq(
    *,
    error_code: str,
    received_at: str,
    request_body: bytes,
    source_address: str | None,
) -> tuple[bool, str]:
    """Best-effort recording of invalid telemetry.

    Authentication failures are not written to the DLQ because an
    unauthorized sender must not be allowed to populate platform storage.
    """

    rejection_id = f"reject-{uuid.uuid4()}"

    body_preview = request_body[:4096].decode(
        "utf-8",
        errors="replace",
    )

    document = {
        "schema_version": "raqeeb.collector.dlq.v1",
        "@timestamp": received_at,
        "rejection_id": rejection_id,
        "service": {
            "name": SERVICE_NAME,
        },
        "delivery_state": "rejected",
        "error_code": error_code,
        "source_address": source_address,
        "raw_body_sha256": hashlib.sha256(
            request_body
        ).hexdigest(),
        "raw_body_size": len(request_body),
        "raw_body_preview": body_preview,
    }

    try:
        put_document(
            DLQ_INDEX,
            rejection_id,
            document,
        )
        return True, rejection_id

    except requests.RequestException as exc:
        response = getattr(exc, "response", None)
        status_code = getattr(
            response,
            "status_code",
            None,
        )
        response_text = getattr(
            response,
            "text",
            "",
        )

        LOGGER.warning(
            "event=dlq_record "
            "result=failed "
            "error_code=%s "
            "error_type=%s "
            "status_code=%s "
            "response=%s",
            error_code,
            type(exc).__name__,
            status_code,
            str(response_text)[:500],
        )
        return False, rejection_id


def publish_to_kafka(
    envelope: dict[str, Any],
) -> dict[str, int]:
    """Publish a Layer 1 compatible event and wait for broker ACK."""

    producer: KafkaProducer | None = None

    try:
        producer = KafkaProducer(
            bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
            value_serializer=lambda value: json.dumps(
                value,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8"),
            key_serializer=lambda value: value.encode(
                "utf-8"
            ),
            acks="all",
            retries=2,
            request_timeout_ms=5000,
            api_version_auto_timeout_ms=3000,
            max_block_ms=5000,
        )

        metadata = producer.send(
            RAW_ENDPOINT_TOPIC,
            key=str(envelope["event_id"]),
            value=envelope,
        ).get(
            timeout=PUBLISH_TIMEOUT_SECONDS
        )

        producer.flush(
            timeout=PUBLISH_TIMEOUT_SECONDS
        )

        return {
            "partition": metadata.partition,
            "offset": metadata.offset,
        }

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
    """Return strict dependency-aware readiness."""

    started = perf_counter()

    kafka_state, kafka_error = check_kafka()

    opensearch_state, opensearch_error = (
        check_opensearch()
    )

    raw_index_state, raw_index_error = (
        check_raw_index()
    )

    auth_state = (
        "ready"
        if token_configuration_ready()
        else "misconfigured"
    )

    auth_error = (
        None
        if auth_state == "ready"
        else "collector_token_missing"
    )

    error_codes = [
        error
        for error in (
            kafka_error,
            opensearch_error,
            raw_index_error,
            auth_error,
        )
        if error is not None
    ]

    all_dependencies_ready = (
        kafka_state == "reachable"
        and opensearch_state == "reachable"
        and raw_index_state == "ready"
        and auth_state == "ready"
    )

    if all_dependencies_ready:
        status = "healthy"
        http_status = 200
    else:
        status = "degraded"
        http_status = 503

    return JSONResponse(
        status_code=http_status,
        content={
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
            "security": {
                "token_required": TOKEN_REQUIRED,
                "token_configuration": auth_state,
            },
            "configuration": {
                "raw_topic": RAW_ENDPOINT_TOPIC,
                "raw_index": RAW_EVENTS_INDEX,
                "dlq_index": DLQ_INDEX,
                "max_body_bytes": MAX_BODY_BYTES,
            },
            "error_codes": error_codes,
            "checked_at": utc_now(),
            "duration_ms": round(
                (perf_counter() - started) * 1000,
                2,
            ),
        },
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


@app.post("/v1/ingest/raw")
async def ingest_raw(
    request: Request,
) -> JSONResponse:
    """Preserve raw telemetry and publish it to raw.endpoint."""

    received_at = utc_now()

    update_stats(
        "received",
        event_at=received_at,
    )

    source_address = (
        request.client.host
        if request.client is not None
        else None
    )

    if not token_is_authorized(request):
        update_stats(
            "rejected",
            error_code="unauthorized",
        )

        return JSONResponse(
            status_code=401,
            content={
                "schema_version": (
                    "raqeeb.collector.response.v1"
                ),
                "service": SERVICE_NAME,
                "delivery_state": "rejected",
                "error_code": "unauthorized",
                "message": "Collector authentication failed.",
            },
        )

    content_type = request.headers.get(
        "content-type",
        "",
    ).lower()

    if not content_type.startswith(
        "application/json"
    ):
        update_stats(
            "rejected",
            error_code="unsupported_media_type",
        )

        return JSONResponse(
            status_code=415,
            content={
                "schema_version": (
                    "raqeeb.collector.response.v1"
                ),
                "service": SERVICE_NAME,
                "delivery_state": "rejected",
                "error_code": "unsupported_media_type",
                "message": (
                    "Content-Type must be application/json."
                ),
            },
        )

    content_length = request.headers.get(
        "content-length"
    )

    if content_length:
        try:
            declared_size = int(content_length)
        except ValueError:
            declared_size = 0

        if declared_size > MAX_BODY_BYTES:
            update_stats(
                "rejected",
                error_code="payload_too_large",
            )

            return JSONResponse(
                status_code=413,
                content={
                    "schema_version": (
                        "raqeeb.collector.response.v1"
                    ),
                    "service": SERVICE_NAME,
                    "delivery_state": "rejected",
                    "error_code": "payload_too_large",
                    "max_body_bytes": MAX_BODY_BYTES,
                },
            )

    request_body = await request.body()

    if len(request_body) > MAX_BODY_BYTES:
        update_stats(
            "rejected",
            error_code="payload_too_large",
        )

        dlq_recorded, rejection_id = record_dlq(
            error_code="payload_too_large",
            received_at=received_at,
            request_body=request_body,
            source_address=source_address,
        )

        return JSONResponse(
            status_code=413,
            content={
                "schema_version": (
                    "raqeeb.collector.response.v1"
                ),
                "service": SERVICE_NAME,
                "delivery_state": "rejected",
                "error_code": "payload_too_large",
                "max_body_bytes": MAX_BODY_BYTES,
                "dlq_recorded": dlq_recorded,
                "rejection_id": rejection_id,
            },
        )

    try:
        payload = json.loads(
            request_body.decode("utf-8")
        )

    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
    ):
        update_stats(
            "rejected",
            error_code="invalid_json",
        )

        dlq_recorded, rejection_id = record_dlq(
            error_code="invalid_json",
            received_at=received_at,
            request_body=request_body,
            source_address=source_address,
        )

        return JSONResponse(
            status_code=422,
            content={
                "schema_version": (
                    "raqeeb.collector.response.v1"
                ),
                "service": SERVICE_NAME,
                "delivery_state": "rejected",
                "error_code": "invalid_json",
                "dlq_recorded": dlq_recorded,
                "rejection_id": rejection_id,
            },
        )

    if not isinstance(payload, dict) or not payload:
        update_stats(
            "rejected",
            error_code="invalid_event_object",
        )

        dlq_recorded, rejection_id = record_dlq(
            error_code="invalid_event_object",
            received_at=received_at,
            request_body=request_body,
            source_address=source_address,
        )

        return JSONResponse(
            status_code=422,
            content={
                "schema_version": (
                    "raqeeb.collector.response.v1"
                ),
                "service": SERVICE_NAME,
                "delivery_state": "rejected",
                "error_code": "invalid_event_object",
                "message": (
                    "The request body must be a non-empty "
                    "JSON object."
                ),
                "dlq_recorded": dlq_recorded,
                "rejection_id": rejection_id,
            },
        )

    ingestion_id = str(uuid.uuid4())

    envelope = build_compatible_envelope(
        payload,
        ingestion_id=ingestion_id,
        received_at=received_at,
    )

    event_id = str(envelope["event_id"])

    update_stats("validated")

    raw_json = canonical_json(payload)
    envelope_json = canonical_json(envelope)

    raw_document = {
        "schema_version": "raqeeb.collector.raw.v1",
        "@timestamp": received_at,
        "ingestion_id": ingestion_id,
        "event_id": event_id,
        "demo_run_id": envelope["demo_run_id"],
        "data_origin": envelope["data_origin"],
        "correlation_id": envelope["correlation_id"],
        "lineage_id": envelope["lineage_id"],
        "source_type": envelope["source_type"],
        "collector_service": SERVICE_NAME,
        "source_address": source_address,
        "raw_topic": RAW_ENDPOINT_TOPIC,
        "delivery_state": "raw_indexed",
        "publish_status": "pending",
        "replay_eligible": True,
        "raw_event_sha256": hashlib.sha256(
            raw_json.encode("utf-8")
        ).hexdigest(),
        "raw_event_size": len(
            raw_json.encode("utf-8")
        ),
        "raw_event_json": raw_json,
        "published_envelope_json": envelope_json,
        "received_at": received_at,
        "updated_at": received_at,
    }

    try:
        put_document(
            RAW_EVENTS_INDEX,
            ingestion_id,
            raw_document,
        )

    except requests.RequestException as exc:
        LOGGER.error(
            "event=raw_preservation "
            "result=failed "
            "ingestion_id=%s "
            "event_id=%s "
            "error_type=%s",
            ingestion_id,
            event_id,
            type(exc).__name__,
        )

        update_stats(
            "rejected",
            error_code="raw_preservation_failed",
        )

        return JSONResponse(
            status_code=503,
            content={
                "schema_version": (
                    "raqeeb.collector.response.v1"
                ),
                "service": SERVICE_NAME,
                "delivery_state": "validated",
                "event_id": event_id,
                "ingestion_id": ingestion_id,
                "raw_indexed": False,
                "published": False,
                "replay_eligible": False,
                "error_code": (
                    "raw_preservation_failed"
                ),
            },
        )

    update_stats("raw_indexed")

    try:
        kafka_metadata = publish_to_kafka(
            envelope
        )

    except Exception as exc:
        LOGGER.error(
            "event=kafka_publish "
            "result=failed "
            "ingestion_id=%s "
            "event_id=%s "
            "error_type=%s",
            ingestion_id,
            event_id,
            type(exc).__name__,
        )

        update_stats(
            "publish_failed",
            error_code="kafka_publish_failed",
        )

        state_update_persisted = True

        try:
            update_document(
                RAW_EVENTS_INDEX,
                ingestion_id,
                {
                    "delivery_state": "publish_failed",
                    "publish_status": "publish_failed",
                    "replay_eligible": True,
                    "last_error_code": (
                        "kafka_publish_failed"
                    ),
                    "updated_at": utc_now(),
                },
            )

        except requests.RequestException:
            state_update_persisted = False

            LOGGER.error(
                "event=raw_state_update "
                "result=failed "
                "delivery_state=publish_failed "
                "ingestion_id=%s",
                ingestion_id,
            )

        return JSONResponse(
            status_code=503,
            content={
                "schema_version": (
                    "raqeeb.collector.response.v1"
                ),
                "service": SERVICE_NAME,
                "delivery_state": "publish_failed",
                "event_id": event_id,
                "ingestion_id": ingestion_id,
                "raw_indexed": True,
                "published": False,
                "replay_eligible": True,
                "state_update_persisted": (
                    state_update_persisted
                ),
                "error_code": (
                    "kafka_publish_failed"
                ),
            },
        )

    update_stats(
        "published",
        clear_error=True,
    )

    state_update_persisted = True
    warning_code: str | None = None

    try:
        update_document(
            RAW_EVENTS_INDEX,
            ingestion_id,
            {
                "delivery_state": "published",
                "publish_status": "published",
                "replay_eligible": False,
                "kafka_partition": (
                    kafka_metadata["partition"]
                ),
                "kafka_offset": (
                    kafka_metadata["offset"]
                ),
                "published_at": utc_now(),
                "updated_at": utc_now(),
                "last_error_code": None,
            },
        )

    except requests.RequestException:
        state_update_persisted = False
        warning_code = "published_state_update_failed"

        update_stats(
            error_code=warning_code,
        )

        LOGGER.error(
            "event=raw_state_update "
            "result=failed "
            "delivery_state=published "
            "ingestion_id=%s",
            ingestion_id,
        )

    LOGGER.info(
        "event=raw_ingest "
        "result=published "
        "ingestion_id=%s "
        "event_id=%s "
        "partition=%s "
        "offset=%s",
        ingestion_id,
        event_id,
        kafka_metadata["partition"],
        kafka_metadata["offset"],
    )

    return JSONResponse(
        status_code=202,
        content={
            "schema_version": (
                "raqeeb.collector.response.v1"
            ),
            "service": SERVICE_NAME,
            "delivery_state": "published",
            "event_id": event_id,
            "ingestion_id": ingestion_id,
            "raw_indexed": True,
            "published": True,
            "replay_eligible": False,
            "state_update_persisted": (
                state_update_persisted
            ),
            "kafka": {
                "topic": RAW_ENDPOINT_TOPIC,
                "partition": (
                    kafka_metadata["partition"]
                ),
                "offset": kafka_metadata["offset"],
            },
            "warning_code": warning_code,
        },
    )
