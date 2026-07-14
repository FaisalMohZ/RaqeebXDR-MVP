from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from typing import Any

import requests


SCHEMA_VERSION = "raqeeb.pass4b.ingestion_visibility.v1"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def os_url() -> str:
    return (
        os.getenv("OPENSEARCH_URL")
        or os.getenv("OS_URL")
        or os.getenv("ELASTICSEARCH_URL")
        or "http://opensearch:9200"
    ).rstrip("/")


def os_get(path: str, timeout: int = 5) -> requests.Response:
    return requests.get(f"{os_url()}/{path.lstrip('/')}", timeout=timeout)


def os_post(path: str, body: dict[str, Any], timeout: int = 5) -> requests.Response:
    return requests.post(f"{os_url()}/{path.lstrip('/')}", json=body, timeout=timeout)


def os_count(index: str, query: dict[str, Any] | None = None) -> int:
    body = {"query": query or {"match_all": {}}}
    try:
        response = os_post(f"{index}/_count", body)
        if response.status_code == 404:
            return 0
        response.raise_for_status()
        return int(response.json().get("count", 0))
    except Exception:
        return 0


def os_latest(index: str) -> dict[str, Any]:
    body = {
        "size": 1,
        "query": {"match_all": {}},
        "sort": [
            {"@timestamp": {"order": "desc", "unmapped_type": "date"}},
            {"updated_at": {"order": "desc", "unmapped_type": "date"}},
            {"processing_timestamp": {"order": "desc", "unmapped_type": "date"}},
        ],
    }

    try:
        response = os_post(f"{index}/_search", body)
        if response.status_code == 404:
            return {}
        response.raise_for_status()
        hits = response.json().get("hits", {}).get("hits", [])
        if not hits:
            return {}

        hit = hits[0]
        src = hit.get("_source", {}) or {}
        return {
            "index": hit.get("_index"),
            "id": hit.get("_id"),
            "timestamp": src.get("@timestamp") or src.get("updated_at") or src.get("processing_timestamp"),
            "source": src,
        }
    except Exception as exc:
        return {"error": str(exc)}


def active_alert_query() -> dict[str, Any]:
    return {
        "bool": {
            "must": [{"match_all": {}}],
            "must_not": [
                {
                    "terms": {
                        "status.keyword": [
                            "closed",
                            "resolved",
                            "false_positive",
                            "closed_approved",
                            "closed_false_positive",
                            "suppressed",
                            "archived_duplicate",
                        ]
                    }
                }
            ],
        }
    }


def ingestion_funnel() -> dict[str, Any]:
    raw_count = os_count("sec-raw-events-000001")
    normalized_count = os_count("sec-events-000001")
    alert_count = os_count("sec-alerts-000001")
    active_alert_count = os_count("sec-alerts-000001", active_alert_query())
    dlq_count = os_count("sec-dlq-000001")

    publish_failed_count = (
        os_count("sec-publish-failed-000001")
        + os_count("sec-publish-failures-000001")
    )

    conversion_rate = round((alert_count / normalized_count) * 100, 2) if normalized_count else 0.0

    return {
        "schema_version": SCHEMA_VERSION,
        "module": "Pass 4B: Ingestion Visibility and SOC Queue Consistency",
        "status": "ready",
        "timestamp": now_iso(),
        "funnel": {
            "raw_logs_preserved": raw_count,
            "normalized_events": normalized_count,
            "alerts_generated": alert_count,
            "active_alerts": active_alert_count,
            "dlq_rejected": dlq_count,
            "publish_failed": publish_failed_count,
            "alert_conversion_rate_percent": conversion_rate,
            "conversion_rate_note": "Demo conversion rate; not a production baseline.",
        },
        "last_seen": {
            "raw_event": os_latest("sec-raw-events-000001").get("timestamp"),
            "normalized_event": os_latest("sec-events-000001").get("timestamp"),
            "alert": os_latest("sec-alerts-000001").get("timestamp"),
            "dlq": os_latest("sec-dlq-000001").get("timestamp"),
        },
        "pipeline_story": [
            "Raw telemetry is preserved before downstream processing.",
            "Layer 1/Layer 2 normalize and enrich events into sec-events-000001.",
            "Layer 3 detection creates alerts in sec-alerts-000001.",
            "New alerts enter the existing SOC L1 workflow without changing SOC workflow logic.",
        ],
    }


def collector_gateway_visibility() -> dict[str, Any]:
    health_url = os.getenv("COLLECTOR_GATEWAY_HEALTH_URL", "http://collector-gateway:8098/health")
    health: dict[str, Any]

    try:
        response = requests.get(health_url, timeout=3)
        health = {
            "status": "healthy" if response.ok else "degraded",
            "detail": str(response.status_code),
        }
        try:
            health["body"] = response.json()
        except Exception:
            health["body"] = response.text[:300]
    except Exception as exc:
        health = {"status": "unreachable", "detail": str(exc)}

    latest_raw = os_latest("sec-raw-events-000001")
    latest_raw_source = latest_raw.get("source") or {}

    return {
        "schema_version": SCHEMA_VERSION,
        "status": "ready",
        "timestamp": now_iso(),
        "collector_gateway": {
            "health": health,
            "health_url": health_url,
            "raw_index": "sec-raw-events-000001",
            "dlq_index": "sec-dlq-000001",
            "kafka_topic": os.getenv("RAW_ENDPOINT_TOPIC", "raw.endpoint"),
            "raw_event_count": os_count("sec-raw-events-000001"),
            "dlq_count": os_count("sec-dlq-000001"),
            "publish_failed_count": os_count("sec-publish-failed-000001"),
            "last_raw_event_at": latest_raw.get("timestamp"),
            "last_raw_event_id": latest_raw_source.get("event_id") or latest_raw_source.get("raw_event_id"),
        },
        "implemented_controls": [
            "Collector Gateway is optional and separate from the core SOC workflow.",
            "Raw telemetry is preserved before Kafka publish.",
            "Kafka topic is explicit: raw.endpoint.",
            "DLQ exists for rejected telemetry.",
            "Replay eligibility exists for publish failure design.",
            "Health checks exist.",
            "Payload size control exists.",
            "Optional token authentication exists.",
        ],
        "future_maturity_controls": [
            "Producer quotas per source.",
            "Consumer lag monitoring.",
            "Prometheus metrics.",
            "Lag-based autoscaling for Layer 1/Layer 2 consumers.",
            "Kafka ACLs.",
            "TLS/mTLS.",
            "Replay worker.",
            "Tiered ingestion.",
            "Source registration.",
        ],
    }


def dashboard_internal_url() -> str:
    return os.getenv("DASHBOARD_INTERNAL_URL", "http://127.0.0.1:8080").rstrip("/")


def role_queue(role: str) -> dict[str, Any]:
    try:
        response = requests.get(
            f"{dashboard_internal_url()}/api/soc/role-workflow/queue",
            params={"role": role},
            timeout=5,
        )
        response.raise_for_status()
        return response.json()
    except Exception as exc:
        return {"error": str(exc), "queue": [], "closed_archive": [], "pending_reviews": []}


def soc_queue_reconciliation() -> dict[str, Any]:
    executive_active = os_count("sec-alerts-000001", active_alert_query())

    l1 = role_queue("soc_l1")
    l2 = role_queue("soc_l2")
    lead = role_queue("soc_lead")

    l1_queue = l1.get("queue") if isinstance(l1.get("queue"), list) else []
    l2_queue = l2.get("queue") if isinstance(l2.get("queue"), list) else []
    lead_queue = lead.get("queue") if isinstance(lead.get("queue"), list) else []

    closed_archive: list[dict[str, Any]] = []
    for payload in (l1, l2, lead):
        archive = payload.get("closed_archive")
        if isinstance(archive, list):
            closed_archive.extend(archive)

    new_l1 = [
        row for row in l1_queue
        if str(row.get("status") or row.get("workflow_status") or "").lower() == "new"
    ]

    return {
        "schema_version": SCHEMA_VERSION,
        "status": "ready",
        "timestamp": now_iso(),
        "workflow_contract": {
            "alert_intake_source": "sec-alerts-000001",
            "default_new_alert_queue": "soc_l1",
            "default_new_alert_assignee": "l1-analyst-01",
            "collector_gateway_writes_workflow_tables": False,
            "response_governance_scope": "case_scoped",
            "recommended_queue_is_metadata_only": True,
        },
        "counts": {
            "executive_active_alerts": executive_active,
            "soc_l1_queue": len(l1_queue),
            "soc_l1_new": len(new_l1),
            "soc_l2_queue": len(l2_queue),
            "soc_lead_queue": len(lead_queue),
            "closed_archive": len(closed_archive),
        },
        "explanation": (
            "New alerts are owned by SOC L1 by default. SOC L2 and SOC Lead visibility "
            "depends on explicit analyst workflow actions. Recommended queue values are advisory "
            "metadata and do not automatically move alerts."
        ),
        "role_payload_health": {
            "soc_l1_error": l1.get("error"),
            "soc_l2_error": l2.get("error"),
            "soc_lead_error": lead.get("error"),
        },
    }


def index_inventory() -> list[dict[str, Any]]:
    try:
        response = os_get("_cat/indices?format=json&bytes=b")
        response.raise_for_status()
        rows = response.json()
    except Exception:
        return []

    inventory: list[dict[str, Any]] = []

    for row in rows:
        name = row.get("index", "")

        try:
            docs = int(row.get("docs.count") or 0)
        except Exception:
            docs = 0

        try:
            store_bytes = int(row.get("store.size") or 0)
        except Exception:
            store_bytes = 0

        if name.startswith(("sec-raw", "sec-events", "sec-alerts", "sec-dlq")):
            tier = "hot"
            retention = "MVP placeholder: 7-30 days depending on volume and demo needs."
            purpose = "Active SOC operations and high-query telemetry."
        elif name.startswith(("sec-evidence", "sec-reports", "sec-audit")):
            tier = "cold"
            retention = "MVP placeholder: long-retention compliance/evidence storage."
            purpose = "Evidence, audit, and reporting preservation."
        elif name.startswith("sec-"):
            tier = "warm"
            retention = "MVP placeholder: medium-retention security context."
            purpose = "Risk, XAI, governance, enrichment, and case context."
        else:
            tier = "platform"
            retention = "Platform/internal index."
            purpose = "OpenSearch platform support."

        inventory.append(
            {
                "index": name,
                "health": row.get("health"),
                "status": row.get("status"),
                "docs": docs,
                "store_bytes": store_bytes,
                "tier": tier,
                "retention_placeholder": retention,
                "cost_purpose": purpose,
            }
        )

    return sorted(inventory, key=lambda item: item["index"])


def storage_lifecycle_cost() -> dict[str, Any]:
    inventory = [item for item in index_inventory() if item["index"].startswith("sec-")]

    return {
        "schema_version": SCHEMA_VERSION,
        "status": "ready",
        "timestamp": now_iso(),
        "totals": {
            "index_count": len(inventory),
            "docs": sum(item["docs"] for item in inventory),
            "store_bytes": sum(item["store_bytes"] for item in inventory),
            "hot_indices": sum(1 for item in inventory if item["tier"] == "hot"),
            "warm_indices": sum(1 for item in inventory if item["tier"] == "warm"),
            "cold_indices": sum(1 for item in inventory if item["tier"] == "cold"),
        },
        "indices": inventory,
        "cost_optimization_story": [
            "Hot tier keeps raw, normalized, alert, and DLQ data queryable for active SOC operations.",
            "Warm tier keeps enrichment, risk, XAI, governance, and case context for investigation.",
            "Cold tier preserves evidence, reports, and audit metadata for compliance and long-term review.",
            "Retention values are placeholders in the MVP and should become ILM/ISM policies in the next maturity layer.",
        ],
    }


def get_nested(src: dict[str, Any], path: str) -> Any:
    """Read a dotted path from a nested dictionary."""
    current: Any = src
    for part in path.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def first_text(src: dict[str, Any], paths: list[str]) -> str:
    """Return the first non-empty string from dotted paths."""
    for path in paths:
        value = get_nested(src, path)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def classify_source_value(src: dict[str, Any]) -> str:
    """Classify telemetry value without treating all endpoint logs as high.

    Order of decision:
    1. Trust explicit gateway classification when present.
    2. Use event dataset/action/outcome/message heuristics.
    3. Default to medium when uncertain.

    Gateway classification is metadata only. It does not create alerts and
    does not bypass detection rules or SOC workflow.
    """

    explicit = first_text(
        src,
        [
            "gateway_metadata.source_value_class",
            "source_value_class",
            "collector.source_value_class",
            "raqeeb.source_value_class",
            "labels.source_value_class",
        ],
    ).lower()

    if explicit in {"high", "medium", "low"}:
        return explicit

    dataset = first_text(
        src,
        [
            "event.dataset",
            "event_dataset",
        ],
    ).lower()

    action = first_text(
        src,
        [
            "event.action",
            "event_action",
            "action",
        ],
    ).lower()

    outcome = first_text(
        src,
        [
            "event.outcome",
            "event_outcome",
            "outcome",
        ],
    ).lower()

    message = first_text(
        src,
        [
            "message",
            "event.original",
            "raw_message",
        ],
    ).lower()

    text = " ".join([dataset, action, outcome, message])

    low_terms = [
        "debug",
        "trace",
        "heartbeat",
        "health",
        "health_check",
        "verbose",
        "noise",
        "keepalive",
    ]

    high_terms = [
        "brute force",
        "multiple failed logins",
        "failed login count",
        "credential",
        "privilege",
        "admin",
        "powershell",
        "mimikatz",
        "beacon",
        "data staging",
        "exfil",
        "suspicious",
        "malware",
        "ransomware",
        "unauthorized",
    ]

    if any(term in text for term in low_terms):
        return "low"

    if any(term in text for term in high_terms):
        return "high"

    if dataset == "auth" and outcome in {"failure", "failed", "success"}:
        return "high"

    if dataset in {"process", "network", "dns", "file", "app", "application"}:
        return "medium"

    return "medium"

def source_value_classification() -> dict[str, Any]:
    body = {
        "size": 200,
        "query": {"match_all": {}},
        "sort": [{"@timestamp": {"order": "desc", "unmapped_type": "date"}}],
    }

    docs: list[dict[str, Any]] = []

    try:
        response = os_post("sec-events-000001/_search", body)
        response.raise_for_status()
        docs = [hit.get("_source", {}) or {} for hit in response.json().get("hits", {}).get("hits", [])]
    except Exception:
        docs = []

    counts = {"high": 0, "medium": 0, "low": 0}
    examples: dict[str, list[dict[str, Any]]] = {"high": [], "medium": [], "low": []}

    for src in docs:
        value = classify_source_value(src)
        counts[value] += 1

        if len(examples[value]) < 5:
            examples[value].append(
                {
                    "timestamp": src.get("@timestamp"),
                    "source_type": src.get("source_type"),
                    "data_origin": src.get("data_origin"),
                    "event_dataset": (src.get("event") or {}).get("dataset"),
                    "service": (src.get("service") or {}).get("name"),
                    "classification": value,
                }
            )

    return {
        "schema_version": SCHEMA_VERSION,
        "status": "ready",
        "timestamp": now_iso(),
        "classification_basis": (
            "Latest sec-events sample. Production version should classify at ingestion "
            "and store source_value_class as metadata."
        ),
        "counts": counts,
        "examples": examples,
        "rules": {
            "high_value": [
                "XDR/EDR endpoint telemetry",
                "Firewall and network security logs",
                "Identity/authentication logs",
                "Cloud control-plane events",
                "Kubernetes security events",
                "Privileged activity",
                "Known attack-pattern signals",
            ],
            "medium_value": [
                "Application security events",
                "API gateway events",
                "Business application logs with security context",
            ],
            "low_value": [
                "Debug logs",
                "Health checks",
                "Heartbeat events",
                "Verbose traces",
                "Repeated noisy operational logs",
            ],
        },
        "policy_note": (
            "Source value classification is metadata only in Pass 4B. "
            "It can inform prioritization and storage tiering, but it must not bypass "
            "detection rules or SOC workflow."
        ),
    }

# RXDR PASS4D.8: Kafka topic visibility.
# Backend-discovered Kafka stream metadata for dashboard source-of-truth alignment.

def opensearch_evidence_counts() -> dict[str, Any]:
    """
    Pass 4B evidence-count API for the Log Pipeline & Gateway dashboard.

    This intentionally lives in the Pass4B module instead of the protected
    dashboard-api main workflow file. It exposes OpenSearch evidence counts
    that the frontend can defend with backend API output.
    """
    evidence_indices = [
        {"name": "sec-raw-events-000001", "purpose": "raw telemetry preservation"},
        {"name": "sec-events-000001", "purpose": "normalized/enriched events"},
        {"name": "sec-alerts-000001", "purpose": "materialized SOC alerts"},
        {"name": "sec-detections-000001", "purpose": "detection evidence"},
        {"name": "sec-risk-000001", "purpose": "risk scoring evidence"},
        {"name": "sec-xai-000001", "purpose": "explainability evidence"},
        {"name": "sec-ti-matches-000001", "purpose": "threat intelligence correlation"},
        {"name": "sec-dlq-000001", "purpose": "rejected telemetry evidence"},
    ]

    cluster = {
        "reachable": False,
        "status": "unknown",
        "detail": None,
    }

    try:
        response = os_get("_cluster/health", timeout=3)
        cluster["reachable"] = response.ok
        if response.ok:
            body = response.json()
            cluster["status"] = body.get("status", "unknown")
            cluster["detail"] = {
                "cluster_name": body.get("cluster_name"),
                "number_of_nodes": body.get("number_of_nodes"),
                "active_shards": body.get("active_shards"),
            }
        else:
            cluster["status"] = "degraded"
            cluster["detail"] = f"HTTP {response.status_code}"
    except Exception as exc:
        cluster["status"] = "unreachable"
        cluster["detail"] = str(exc)

    counts: dict[str, int] = {}
    indices: list[dict[str, Any]] = []

    for item in evidence_indices:
        name = item["name"]
        count = os_count(name)
        latest = os_latest(name)
        counts[name] = count
        indices.append({
            "name": name,
            "count": count,
            "purpose": item["purpose"],
            "latest_timestamp": latest.get("timestamp"),
            "status": "counted",
        })

    summary = {
        "raw_events": counts.get("sec-raw-events-000001", 0),
        "normalized_events": counts.get("sec-events-000001", 0),
        "alerts": counts.get("sec-alerts-000001", 0),
        "detections": counts.get("sec-detections-000001", 0),
        "risk_records": counts.get("sec-risk-000001", 0),
        "xai_explanations": counts.get("sec-xai-000001", 0),
        "ti_matches": counts.get("sec-ti-matches-000001", 0),
        "dlq_records": counts.get("sec-dlq-000001", 0),
    }

    return {
        "schema_version": "raqeeb.pass4b.opensearch_evidence_counts.v1",
        "status": "ready" if cluster["reachable"] else "degraded",
        "timestamp": now_iso(),
        "opensearch": cluster,
        "counts": counts,
        "indices": indices,
        "summary": summary,
        "notes": [
            "Counts are read from OpenSearch evidence indices.",
            "This endpoint is dashboard-read-only and does not mutate SOC workflow state.",
        ],
    }

def get_kafka_topic_visibility():
    import os
    from datetime import datetime, timezone

    bootstrap = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")

    expected_topics = [
        {"name": "raw.endpoint", "role": "Raw telemetry stream from Collector Gateway"},
        {"name": "normalized.security", "role": "Normalized security event stream"},
        {"name": "enriched.security", "role": "Enriched security event stream"},
        {"name": "alerts.security", "role": "Alert event stream"},
        {"name": "dlq.invalid", "role": "Kafka dead-letter stream for invalid pipeline records"},
        {"name": "ml.findings", "role": "ML findings output stream"},
    ]

    result = {
        "schema_version": "raqeeb.pass4d.kafka_visibility.v1",
        "status": "unknown",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "bootstrap_servers": bootstrap,
        "topics": [],
        "expected_topics": expected_topics,
        "notes": [],
    }

    try:
        from confluent_kafka.admin import AdminClient
        from confluent_kafka import Consumer, TopicPartition

        admin = AdminClient({
            "bootstrap.servers": bootstrap,
            "client.id": "raqeeb-dashboard-api-topic-visibility",
            "socket.timeout.ms": 5000,
            "request.timeout.ms": 5000,
        })

        metadata = admin.list_topics(timeout=5)
        discovered = sorted([
            name for name in metadata.topics.keys()
            if not str(name).startswith("__")
        ])
        discovered_set = set(discovered)
        expected_by_name = {t["name"]: t for t in expected_topics}

        consumer = Consumer({
            "bootstrap.servers": bootstrap,
            "group.id": "raqeeb-topic-visibility-probe",
            "enable.auto.commit": False,
            "auto.offset.reset": "earliest",
            "socket.timeout.ms": 5000,
        })

        def topic_message_count(topic_name):
            topic_meta = metadata.topics.get(topic_name)
            if not topic_meta:
                return 0, 0

            total_messages = 0
            partition_count = len(topic_meta.partitions)

            for partition_id in topic_meta.partitions.keys():
                try:
                    tp = TopicPartition(topic_name, partition_id)
                    low, high = consumer.get_watermark_offsets(tp, timeout=3, cached=False)
                    total_messages += max(0, high - low)
                except Exception:
                    pass

            return partition_count, total_messages

        rows = []

        for item in expected_topics:
            name = item["name"]
            exists = name in discovered_set
            partitions, messages = topic_message_count(name) if exists else (0, 0)

            if not exists:
                status_label = "missing"
            elif messages > 0:
                status_label = "active"
            else:
                status_label = "provisioned_no_current_messages"

            rows.append({
                "name": name,
                "exists": exists,
                "expected": True,
                "role": item["role"],
                "status_label": status_label,
                "partition_count": partitions,
                "message_count_estimate": messages,
            })

        for name in discovered:
            if name in expected_by_name:
                continue

            partitions, messages = topic_message_count(name)

            rows.append({
                "name": name,
                "exists": True,
                "expected": False,
                "role": "Discovered Kafka topic",
                "status_label": "discovered",
                "partition_count": partitions,
                "message_count_estimate": messages,
            })

        consumer.close()

        result["status"] = "ready"
        result["topics"] = rows
        result["missing_expected_topics"] = [
            r["name"] for r in rows if r.get("expected") and not r.get("exists")
        ]

        return result

    except Exception as exc:
        result["status"] = "error"
        result["error"] = str(exc)
        result["notes"].append("Kafka topic visibility unavailable from dashboard-api.")
        return result

def _safe_os_search(index: str, body: dict[str, Any]) -> list[dict[str, Any]]:
    try:
        response = os_post(f"{index}/_search", body, timeout=8)
        if response.status_code == 404:
            return []
        response.raise_for_status()
        return response.json().get("hits", {}).get("hits", []) or []
    except Exception:
        return []


def _feature_hash(feature_vector: Any) -> str:
    try:
        payload = json.dumps(feature_vector or {}, sort_keys=True, separators=(",", ":"))
        return hashlib.md5(payload.encode("utf-8")).hexdigest()
    except Exception:
        return "unhashable"


def ml_feedback_learning_impact() -> dict[str, Any]:
    """
    Read-only ML feedback learning evidence for dashboard display.

    This endpoint must not trigger model training, SOC approval actions,
    snapshot creation, Kafka writes, or production model changes.
    """
    latest_eval_hits = _safe_os_search(
        "sec-ml-feedback-000001",
        {
            "size": 1,
            "_source": [
                "@timestamp",
                "evidence_type",
                "run_id",
                "model_name",
                "model_version_before",
                "feedback_count",
                "quality_metrics",
                "validation_status",
                "promotion_status",
                "production_model_changed",
                "blockers",
                "recommendations",
                "ml_governance",
                "candidate_summary",
            ],
            "query": {
                "term": {
                    "evidence_type": "iforest_feedback_impact_evaluation"
                }
            },
            "sort": [
                {"@timestamp": {"order": "desc", "unmapped_type": "date"}}
            ],
        },
    )

    snapshot_hits = _safe_os_search(
        "sec-ml-feedback-000001",
        {
            "size": 200,
            "_source": [
                "@timestamp",
                "evidence_type",
                "snapshot_id",
                "feedback_id",
                "alert_id",
                "analyst_label",
                "model_name",
                "model_version",
                "model_type",
                "anomaly_score",
                "is_anomaly",
                "feature_vector",
                "alert_context",
                "ml_usage",
            ],
            "query": {
                "term": {
                    "evidence_type": "ml_feedback_feature_snapshot"
                }
            },
            "sort": [
                {"@timestamp": {"order": "desc", "unmapped_type": "date"}}
            ],
        },
    )

    approved_feedback_hits = _safe_os_search(
        "sec-ml-feedback-000001",
        {
            "size": 200,
            "_source": [
                "@timestamp",
                "evidence_type",
                "feedback_id",
                "alert_id",
                "case_id",
                "rule_id",
                "source_review_id",
                "analyst_label",
                "approved_by",
                "reason",
                "comment",
                "status",
                "training_use",
                "ml_usage",
            ],
            "query": {
                "term": {
                    "evidence_type": "approved_soc_feedback"
                }
            },
            "sort": [
                {"@timestamp": {"order": "desc", "unmapped_type": "date"}}
            ],
        },
    )

    snapshots = [h.get("_source", {}) or {} for h in snapshot_hits]
    approved_feedback = [h.get("_source", {}) or {} for h in approved_feedback_hits]
    latest_eval = (latest_eval_hits[0].get("_source", {}) or {}) if latest_eval_hits else {}

    label_counts: dict[str, int] = {}
    feature_hashes: set[str] = set()
    exact_event_matches = 0
    matched_snapshots = 0

    for snap in snapshots:
        label = str(snap.get("analyst_label") or "unknown")
        label_counts[label] = label_counts.get(label, 0) + 1

        feature_hashes.add(_feature_hash(snap.get("feature_vector")))

        alert_context = snap.get("alert_context") or {}
        ml_usage = snap.get("ml_usage") or {}

        if alert_context.get("ml_match_method") == "event_id":
            exact_event_matches += 1

        if ml_usage.get("context_status") == "matched":
            matched_snapshots += 1

    approved_label_counts: dict[str, int] = {}
    for fb in approved_feedback:
        label = str(fb.get("analyst_label") or "unknown")
        approved_label_counts[label] = approved_label_counts.get(label, 0) + 1

    quality_metrics = latest_eval.get("quality_metrics") or {}
    approved_feedback_count = len(approved_feedback)

    feedback_count = int(
        quality_metrics.get("feedback_count")
        or latest_eval.get("feedback_count")
        or len(snapshots)
        or approved_feedback_count
        or 0
    )

    true_positive_count = int(
        quality_metrics.get("true_positive_count")
        or label_counts.get("true_positive", 0)
        or approved_label_counts.get("true_positive", 0)
        or 0
    )

    false_positive_count = int(
        quality_metrics.get("false_positive_count")
        or label_counts.get("false_positive", 0)
        or approved_label_counts.get("false_positive", 0)
        or 0
    )

    distinct_feature_vectors = int(
        quality_metrics.get("distinct_feature_vectors")
        or len(feature_hashes)
        or 0
    )

    validation_status = latest_eval.get("validation_status") or "not_evaluated"
    promotion_status = latest_eval.get("promotion_status") or "not_evaluated"
    production_model_changed = bool(latest_eval.get("production_model_changed", False))

    blockers = latest_eval.get("blockers") or []
    recommendations = latest_eval.get("recommendations") or []

    if latest_eval:
        status = "ready"
    elif snapshots:
        status = "snapshots_available_evaluation_missing"
    elif approved_feedback:
        status = "approved_feedback_available_snapshot_pending"
    else:
        status = "no_feedback"

    if production_model_changed:
        headline = "Production ML model changed"
        severity = "warning"
    elif "blocked" in str(promotion_status).lower() or "blocked" in str(validation_status).lower():
        headline = "ML promotion blocked by governance"
        severity = "warning"
    elif snapshots:
        headline = "ML feedback snapshots captured; manual promotion required"
        severity = "info"
    elif approved_feedback:
        headline = "Approved SOC feedback captured; ML snapshot/evaluation pending"
        severity = "info"
    else:
        headline = "No approved ML feedback yet"
        severity = "info"

    return {
        "schema_version": "raqeeb.pass4c.ml_feedback_learning_impact.v1",
        "status": status,
        "timestamp": now_iso(),
        "source_of_truth": {
            "feedback_evidence_index": "sec-ml-feedback-000001",
            "approved_feedback_evidence_type": "approved_soc_feedback",
            "snapshot_evidence_type": "ml_feedback_feature_snapshot",
            "evaluation_evidence_type": "iforest_feedback_impact_evaluation",
            "read_only": True,
            "live_soc_path_used": False,
            "production_model_changed": production_model_changed,
        },
        "summary": {
            "headline": headline,
            "severity": severity,
            "model_name": latest_eval.get("model_name") or (snapshots[0].get("model_name") if snapshots else "not_reported"),
            "model_version": latest_eval.get("model_version_before") or (snapshots[0].get("model_version") if snapshots else "not_reported"),
            "latest_run_id": latest_eval.get("run_id"),
            "feedback_count": feedback_count,
            "approved_feedback_count": approved_feedback_count,
            "snapshot_count": len(snapshots),
            "pending_snapshot_count": max(0, approved_feedback_count - len(snapshots)),
            "true_positive_count": true_positive_count,
            "false_positive_count": false_positive_count,
            "distinct_feature_vectors": distinct_feature_vectors,
            "exact_event_matches": int(quality_metrics.get("exact_event_matches") or exact_event_matches or 0),
            "matched_snapshots": int(quality_metrics.get("matched_snapshots") or matched_snapshots or 0),
            "validation_status": validation_status,
            "promotion_status": promotion_status,
            "production_model_changed": production_model_changed,
        },
        "blockers": blockers,
        "recommendations": recommendations,
        "latest_evaluation": latest_eval,
        "recent_feedback": approved_feedback[:10],
        "recent_snapshots": snapshots[:10],
        "dashboard_story": [
            "SOC Lead feedback is captured as offline ML feature snapshots.",
            "The IsolationForest production model is not changed automatically.",
            "Feedback impact evaluation runs offline and writes governance evidence.",
            "Promotion is blocked when feedback volume, feature diversity, or ML context quality is insufficient.",
        ],
    }

def _p4c_hits(index: str, body: dict[str, Any], timeout: int = 8) -> list[dict[str, Any]]:
    try:
        response = os_post(f"{index}/_search", body, timeout=timeout)
        if response.status_code == 404:
            return []
        response.raise_for_status()
        return response.json().get("hits", {}).get("hits", []) or []
    except Exception:
        return []


def _p4c_get(obj: Any, path: str, default: Any = None) -> Any:
    cur = obj
    for part in path.split("."):
        if not isinstance(cur, dict):
            return default
        cur = cur.get(part)
    return cur if cur not in (None, "", [], {}) else default


def _p4c_first(obj: dict[str, Any], paths: list[str], default: Any = None) -> Any:
    for path in paths:
        val = _p4c_get(obj, path)
        if val not in (None, "", [], {}):
            return val
    return default




def _p4c_find_alert_for_event(event_id: str | None, correlation_id: str | None = None) -> dict[str, Any]:
    if not event_id and not correlation_id:
        return {}

    should = []

    if event_id:
        should.extend([
            {"term": {"event_id.keyword": event_id}},
            {"term": {"latest_event_id.keyword": event_id}},
            {"term": {"event_ids.keyword": event_id}},
            {"match_phrase": {"event_id": event_id}},
            {"match_phrase": {"latest_event_id": event_id}},
        ])

    if correlation_id:
        should.extend([
            {"term": {"correlation_id.keyword": correlation_id}},
            {"match_phrase": {"correlation_id": correlation_id}},
        ])

    hits = _p4c_hits(
        "sec-alerts-000001",
        {
            "size": 1,
            "_source": [
                "display_id",
                "alert_id",
                "rule_id",
                "rule_name",
                "severity",
                "risk_score",
                "risk_band",
                "event_id",
                "latest_event_id",
                "event_ids",
                "correlation_id",
                "host",
                "user",
                "source",
            ],
            "query": {
                "bool": {
                    "should": should,
                    "minimum_should_match": 1,
                }
            },
            "sort": [
                {"@timestamp": {"order": "desc", "unmapped_type": "date"}}
            ],
        },
    )

    return (hits[0].get("_source", {}) or {}) if hits else {}

def threat_intel_impact() -> dict[str, Any]:
    """
    Product-facing threat-intelligence impact view.

    This is read-only. It does not enrich new events or mutate alert state.
    """
    total_matches = os_count("sec-ti-matches-000001")

    hits = _p4c_hits(
        "sec-ti-matches-000001",
        {
            "size": 50,
            "query": {"match_all": {}},
            "sort": [
                {"@timestamp": {"order": "desc", "unmapped_type": "date"}},
                {"created_at": {"order": "desc", "unmapped_type": "date"}},
                {"processing_timestamp": {"order": "desc", "unmapped_type": "date"}},
            ],
        },
    )

    rows = []
    type_counts: dict[str, int] = {}
    feed_counts: dict[str, int] = {}
    alert_ids: set[str] = set()

    for hit in hits:
        src = hit.get("_source", {}) or {}

        indicator = _p4c_first(src, [
            "ioc_value",
            "indicator.value",
            "indicator",
            "ioc.value",
            "ioc",
            "threat.indicator.value",
            "matched_ioc",
            "value",
            "ip",
            "domain",
            "hash",
        ], "not_reported")

        indicator_type = _p4c_first(src, [
            "ioc_type",
            "indicator.type",
            "ioc.type",
            "threat.indicator.type",
            "type",
        ], "unknown")

        feed = _p4c_first(src, [
            "ti_source",
            "feed.name",
            "feed",
            "source.feed",
            "source_name",
            "provider",
            "threat_feed",
        ], "internal_or_demo_feed")

        confidence = _p4c_first(src, [
            "confidence",
            "indicator.confidence",
            "ioc.confidence",
            "threat.indicator.confidence",
            "score",
        ], "not_reported")

        event_id = src.get("event_id")
        correlation_id = src.get("correlation_id")
        linked_alert = _p4c_find_alert_for_event(event_id, correlation_id)

        alert_id = _p4c_first(src, [
            "alert_id",
            "display_id",
            "alert.display_id",
            "alert.id",
            "related.alert_id",
        ], None) or linked_alert.get("display_id") or linked_alert.get("alert_id") or "not_linked"

        rule_id = _p4c_first(src, [
            "rule_id",
            "rule.id",
            "detection.rule_id",
        ], None) or linked_alert.get("rule_id") or "not_reported"

        risk_impact = _p4c_first(src, [
            "risk_impact",
            "risk.score",
            "risk_score",
            "score_delta",
            "risk_contribution",
        ], None) or linked_alert.get("risk_score") or "not_reported"

        timestamp = src.get("@timestamp") or src.get("created_at") or src.get("processing_timestamp")

        if alert_id != "not_linked":
            alert_ids.add(str(alert_id))

        type_counts[str(indicator_type)] = type_counts.get(str(indicator_type), 0) + 1
        feed_counts[str(feed)] = feed_counts.get(str(feed), 0) + 1

        rows.append({
            "timestamp": timestamp,
            "indicator": indicator,
            "indicator_type": indicator_type,
            "feed": feed,
            "confidence": confidence,
            "severity": src.get("severity"),
            "description": src.get("description"),
            "event_id": src.get("event_id"),
            "correlation_id": src.get("correlation_id"),
            "alert_id": alert_id,
            "rule_id": rule_id,
            "rule_name": linked_alert.get("rule_name"),
            "risk_impact": risk_impact,
            "host": _p4c_get(linked_alert, "host.name"),
            "user": _p4c_get(linked_alert, "user.name"),
            "source_ip": _p4c_get(linked_alert, "source.ip") or src.get("ioc_value"),
            "raw_id": hit.get("_id"),
        })

    if total_matches > 0 and not rows:
        status = "matches_indexed_no_recent_details"
        headline = "Threat-intelligence matches exist, but detail extraction needs schema normalization"
    elif total_matches > 0:
        status = "ready"
        headline = "Threat-intelligence evidence is available"
    else:
        status = "no_matches"
        headline = "No threat-intelligence matches currently indexed"

    return {
        "schema_version": "raqeeb.pass4c.threat_intel_impact.v1",
        "status": status,
        "timestamp": now_iso(),
        "summary": {
            "headline": headline,
            "total_matches": total_matches,
            "recent_rows": len(rows),
            "linked_alerts": len(alert_ids),
            "indicator_type_counts": type_counts,
            "feed_counts": feed_counts,
        },
        "recent_matches": rows,
        "product_notes": [
            "Threat intelligence is shown as match evidence, not as a fake feed dashboard.",
            "Future hardening should normalize IOC fields into indicator.value, indicator.type, feed.name, confidence, and alert_id.",
        ],
    }


def suppression_governance() -> dict[str, Any]:
    """
    Product-facing suppression governance view.

    This separates active suppression rules from false-positive-driven candidates.
    """
    active_rules = os_count("sec-suppression-rules-000001")

    candidate_hits = _p4c_hits(
        "sec-suppressions-000001",
        {
            "size": 20,
            "query": {"match_all": {}},
            "sort": [
                {"@timestamp": {"order": "desc", "unmapped_type": "date"}},
                {"created_at": {"order": "desc", "unmapped_type": "date"}},
            ],
        },
    )

    candidates = []
    status_counts: dict[str, int] = {}

    for hit in candidate_hits:
        src = hit.get("_source", {}) or {}
        status_value = str(src.get("status") or "candidate")
        status_counts[status_value] = status_counts.get(status_value, 0) + 1

        candidates.append({
            "candidate_id": src.get("candidate_id") or hit.get("_id"),
            "timestamp": src.get("@timestamp") or src.get("created_at"),
            "alert_id": src.get("alert_id") or src.get("display_id"),
            "rule_id": src.get("rule_id"),
            "status": status_value,
            "reason": src.get("reason") or src.get("evidence_type") or "false_positive_review_candidate",
            "requires_review": _p4c_get(src, "ml_usage.requires_detection_engineering_review", True),
            "rule_changed": _p4c_get(src, "ml_usage.rule_changed", False),
        })

    candidate_count = os_count("sec-suppressions-000001")

    if active_rules > 0:
        status = "active_rules_present"
        headline = "Active suppression rules are enforced"
    elif candidate_count > 0:
        status = "candidate_review_required"
        headline = "False-positive patterns are candidates, not active suppressions"
    else:
        status = "no_suppression_activity"
        headline = "No suppression rules or candidates are currently active"

    return {
        "schema_version": "raqeeb.pass4c.suppression_governance.v1",
        "status": status,
        "timestamp": now_iso(),
        "summary": {
            "headline": headline,
            "active_suppression_rules": active_rules,
            "suppression_candidates": candidate_count,
            "recent_candidates": len(candidates),
            "status_counts": status_counts,
            "enforcement_mode": "manual_review_required" if active_rules == 0 else "active_rules_present",
        },
        "recent_candidates": candidates,
        "product_notes": [
            "False-positive feedback does not automatically suppress future alerts.",
            "Suppression candidates require detection engineering approval before enforcement.",
        ],
    }




def _p4c_int(value: Any, default: int = 0) -> int:
    try:
        if value in (None, "", "not_reported"):
            return default
        return int(float(value))
    except Exception:
        return default


def _p4c_human_bytes(value: Any) -> str:
    n = _p4c_int(value, 0)
    if n <= 0:
        return "not reported"
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(n)
    unit = 0
    while size >= 1024 and unit < len(units) - 1:
        size /= 1024.0
        unit += 1
    if unit == 0:
        return f"{int(size)} {units[unit]}"
    return f"{size:.2f} {units[unit]}"


def _p4c_storage_bytes_from_indices() -> int:
    total = 0
    try:
        for item in index_inventory():
            for key in [
                "store_size_bytes",
                "store.size_in_bytes",
                "pri.store.size_in_bytes",
                "store_bytes",
                "size_bytes",
            ]:
                val = item.get(key) if isinstance(item, dict) else None
                total += _p4c_int(val, 0)
    except Exception:
        return 0
    return total

def product_executive_summary() -> dict[str, Any]:
    """
    Product-grade executive overview source of truth.

    No exam wording. No objective checklist. No workflow mutation.
    """
    funnel = ingestion_funnel()
    gateway = collector_gateway_visibility()
    recon = soc_queue_reconciliation()
    ml_impact = ml_feedback_learning_impact()
    ti = threat_intel_impact()
    suppressions = suppression_governance()

    f = funnel.get("funnel", {}) or {}
    gw = gateway.get("collector_gateway", {}) or {}
    soc_counts = recon.get("counts", {}) or {}
    ml_summary = ml_impact.get("summary", {}) or {}
    ti_summary = ti.get("summary", {}) or {}
    sup_summary = suppressions.get("summary", {}) or {}

    raw_count = int(f.get("raw_logs_preserved") or gw.get("raw_event_count") or 0)
    normalized_count = int(f.get("normalized_events") or 0)
    alerts_count = int(f.get("alerts_generated") or 0)
    active_alerts = int(f.get("active_alerts") or soc_counts.get("executive_active_alerts") or 0)
    dlq_count = int(f.get("dlq_rejected") or gw.get("dlq_count") or 0)
    publish_failed = int(f.get("publish_failed") or gw.get("publish_failed_count") or 0)

    detections = os_count("sec-detections-000001")
    risk_records = os_count("sec-risk-000001")
    xai_count = os_count("sec-xai-000001")
    ml_findings = os_count("sec-ml-000001")
    ti_matches = int(ti_summary.get("total_matches") or 0)

    response_actions = (
        os_count("sec-response-actions-000001")
        + os_count("sec-soar-actions-000001")
        + os_count("sec-actions-000001")
    )

    compliance_records = (
        os_count("sec-compliance-000001")
        + os_count("sec-compliance-reports-000001")
        + os_count("sec-audit-000001")
    )

    lifecycle = storage_lifecycle_cost()
    lifecycle_summary = lifecycle.get("summary", {}) or {}
    storage_bytes_raw = (
        lifecycle_summary.get("total_store_bytes")
        or lifecycle_summary.get("total_store_size_bytes")
        or lifecycle_summary.get("store_bytes")
        or _p4c_storage_bytes_from_indices()
    )
    storage_bytes = _p4c_human_bytes(storage_bytes_raw)

    platform_status = "healthy" if dlq_count == 0 and publish_failed == 0 else "attention_required"

    kpis = [
        {
            "id": "open_alerts",
            "label": "Open Alerts",
            "value": active_alerts,
            "subtext": f"{alerts_count} generated total",
            "state": "bad" if active_alerts >= 10 else "warn" if active_alerts else "good",
        },
        {
            "id": "pipeline_volume",
            "label": "Pipeline Volume",
            "value": normalized_count,
            "subtext": f"{raw_count} raw events preserved",
            "state": "good" if normalized_count > 0 else "warn",
        },
        {
            "id": "dlq",
            "label": "DLQ / Publish Failures",
            "value": f"{dlq_count}/{publish_failed}",
            "subtext": "rejected / failed",
            "state": "good" if dlq_count == 0 and publish_failed == 0 else "bad",
        },
        {
            "id": "risk_xai",
            "label": "Risk / XAI Evidence",
            "value": f"{risk_records}/{xai_count}",
            "subtext": "risk records / explanations",
            "state": "good" if risk_records and xai_count else "warn",
        },
        {
            "id": "threat_intel",
            "label": "Threat Intel Matches",
            "value": ti_matches,
            "subtext": f"{ti_summary.get('linked_alerts', 0)} linked alerts",
            "state": "good" if ti_matches else "warn",
        },
        {
            "id": "ml_governance",
            "label": "ML Governance",
            "value": "Blocked" if "blocked" in str(ml_summary.get("promotion_status", "")).lower() else "Ready",
            "subtext": f"{ml_summary.get('snapshot_count', 0)} snapshots · manual promotion",
            "state": "warn" if "blocked" in str(ml_summary.get("promotion_status", "")).lower() else "good",
        },
        {
            "id": "suppressions",
            "label": "Suppression Review",
            "value": f"{sup_summary.get('suppression_candidates', 0)}/{sup_summary.get('active_suppression_rules', 0)}",
            "subtext": "candidates / active rules",
            "state": "warn" if sup_summary.get("suppression_candidates", 0) else "info",
        },
        {
            "id": "response",
            "label": "Governed Response",
            "value": response_actions,
            "subtext": "recorded response actions",
            "state": "good" if response_actions else "warn",
        },
        {
            "id": "compliance",
            "label": "Compliance Evidence",
            "value": compliance_records,
            "subtext": "audit/compliance records",
            "state": "good" if compliance_records else "warn",
        },
        {
            "id": "storage",
            "label": "Storage Footprint",
            "value": storage_bytes,
            "subtext": "security index footprint",
            "state": "info",
        },
    ]

    operational_summary = {
        "pipeline": {
            "raw_events": raw_count,
            "normalized_events": normalized_count,
            "alerts_generated": alerts_count,
            "active_alerts": active_alerts,
            "dlq_rejected": dlq_count,
            "publish_failed": publish_failed,
            "conversion_rate_percent": f.get("alert_conversion_rate_percent", 0),
        },
        "analytics": {
            "detections": detections,
            "risk_records": risk_records,
            "xai_explanations": xai_count,
            "ml_findings": ml_findings,
            "threat_intel_matches": ti_matches,
        },
        "governance": {
            "ml_promotion_status": ml_summary.get("promotion_status", "not_evaluated"),
            "production_model_changed": ml_summary.get("production_model_changed", False),
            "feedback_snapshots": ml_summary.get("snapshot_count", 0),
            "suppression_candidates": sup_summary.get("suppression_candidates", 0),
            "active_suppression_rules": sup_summary.get("active_suppression_rules", 0),
            "response_actions": response_actions,
            "compliance_records": compliance_records,
        },
    }

    product_alerts = []
    if ml_summary.get("production_model_changed") is False:
        product_alerts.append("ML model governance is safe: production model was not changed automatically.")
    if "blocked" in str(ml_summary.get("promotion_status", "")).lower():
        product_alerts.append("ML promotion is blocked until feedback quality improves.")
    if sup_summary.get("suppression_candidates", 0) and not sup_summary.get("active_suppression_rules", 0):
        product_alerts.append("False-positive patterns are held as suppression candidates, not active suppressions.")
    if response_actions == 0:
        product_alerts.append("Governed response action evidence is not yet populated.")
    if compliance_records == 0:
        product_alerts.append("Compliance evidence is not yet populated.")

    return {
        "schema_version": "raqeeb.pass4c.product_executive_summary.v1",
        "status": platform_status,
        "timestamp": now_iso(),
        "headline": "Raqeeb XDR operational control plane",
        "kpis": kpis,
        "operational_summary": operational_summary,
        "threat_intel": ti,
        "ml_feedback": ml_impact,
        "suppression_governance": suppressions,
        "product_alerts": product_alerts,
        "source_of_truth": {
            "read_only": True,
            "mutates_soc_workflow": False,
            "mutates_ml_model": False,
            "mutates_suppression_rules": False,
            "uses_live_indices": [
                "sec-raw-events-000001",
                "sec-events-000001",
                "sec-alerts-000001",
                "sec-risk-000001",
                "sec-xai-000001",
                "sec-ti-matches-000001",
                "sec-ml-feedback-000001",
                "sec-suppressions-000001",
            ],
        },
    }




def automation_archive_visibility() -> dict[str, Any]:
    """
    Read-only visibility for automated response evidence and MinIO archive
    manifests. This does not create actions, move SOC queues, close cases,
    retrain models, or write to MinIO.
    """
    body = {
        "size": 500,
        "query": {"match_all": {}},
        "sort": [
            {
                "@timestamp": {
                    "order": "desc",
                    "unmapped_type": "date",
                }
            },
            {
                "collected_at": {
                    "order": "desc",
                    "unmapped_type": "date",
                }
            },
        ],
    }

    documents: list[dict[str, Any]] = []
    error = None

    try:
        response = os_post(
            "sec-evidence-000001/_search",
            body,
            timeout=10,
        )

        if response.status_code != 404:
            response.raise_for_status()

            for hit in (
                response.json()
                .get("hits", {})
                .get("hits", [])
            ):
                source = hit.get("_source", {}) or {}
                source["_document_id"] = hit.get("_id")
                documents.append(source)

    except Exception as exc:
        error = str(exc)

    automation = [
        document
        for document in documents
        if str(document.get("evidence_type") or "").strip()
        == "response_automation"
    ]

    log_archives = [
        document
        for document in documents
        if str(document.get("evidence_type") or "").strip()
        == "minio_log_archive_manifest"
    ]

    case_archives = [
        document
        for document in documents
        if str(document.get("evidence_type") or "").strip()
        == "minio_closed_case_archive_manifest"
    ]

    latest_log = log_archives[0] if log_archives else {}
    latest_case = case_archives[0] if case_archives else {}

    return {
        "schema_version": (
            "raqeeb.automation.archive.visibility.v1"
        ),
        "status": "ready" if error is None else "degraded",
        "timestamp": now_iso(),
        "summary": {
            "automation_evidence_records": len(automation),
            "log_archive_runs": len(log_archives),
            "closed_investigation_archives": len(case_archives),
            "latest_log_archive_verified": bool(
                latest_log.get("archive_verified")
            ),
            "latest_case_archive_verified": bool(
                latest_case.get("archive_verified")
            ),
        },
        "automation_evidence": automation[:20],
        "log_archives": log_archives[:20],
        "case_archives": case_archives[:20],
        "latest_log_archive": latest_log,
        "latest_case_archive": latest_case,
        "error": error,
        "notes": [
            "Visibility is read-only.",
            "SOC workflow and response approval routes are unchanged.",
            "Archive documents are read from sec-evidence-000001.",
        ],
    }

# ---------------------------------------------------------------------------
# RXDR PASS5 TELEMETRY EXPLORER
# Additive visibility only. No SOC workflow, alert, response, or model mutation.
# ---------------------------------------------------------------------------

def _rxdr_match_filter(field: str, value: str) -> dict[str, Any]:
    value = str(value or "").strip()
    return {
        "bool": {
            "should": [
                {"term": {f"{field}.keyword": value}},
                {"term": {field: value}},
                {"match_phrase": {field: value}},
            ],
            "minimum_should_match": 1,
        }
    }


def telemetry_search(
    *,
    kind: str = "raw",
    limit: int = 50,
    query: str = "",
    demo_run_id: str = "",
    host: str = "",
    user: str = "",
    source_ip: str = "",
    dataset: str = "",
) -> dict[str, Any]:
    kind = str(kind or "raw").strip().lower()
    index_map = {
        "raw": "sec-raw-events-000001",
        "normalized": "sec-events-000001",
    }
    if kind not in index_map:
        kind = "raw"

    index = index_map[kind]
    limit = max(1, min(int(limit or 50), 200))
    filters: list[dict[str, Any]] = []

    for field, value in (
        ("demo_run_id", demo_run_id),
        ("host.name", host),
        ("user.name", user),
        ("source.ip", source_ip),
        ("event.dataset", dataset),
    ):
        if str(value or "").strip():
            filters.append(_rxdr_match_filter(field, value))

    must: list[dict[str, Any]] = []
    if str(query or "").strip():
        must.append(
            {
                "multi_match": {
                    "query": str(query).strip(),
                    "type": "phrase_prefix",
                    "fields": [
                        "message^3",
                        "event_id^3",
                        "demo_run_id^2",
                        "host.name^2",
                        "user.name^2",
                        "source.ip^2",
                        "event.dataset^2",
                        "event.action",
                        "event.outcome",
                        "process.name",
                        "process.command_line",
                        "dns.question.name",
                        "destination.ip",
                        "file.path",
                    ],
                }
            }
        )

    bool_query: dict[str, Any] = {}
    if must:
        bool_query["must"] = must
    if filters:
        bool_query["filter"] = filters

    body = {
        "size": limit,
        "track_total_hits": True,
        "query": {"bool": bool_query} if bool_query else {"match_all": {}},
        "sort": [
            {"@timestamp": {"order": "desc", "unmapped_type": "date"}},
            {"processing_timestamp": {"order": "desc", "unmapped_type": "date"}},
        ],
        "_source": True,
    }

    try:
        response = os_post(f"{index}/_search", body, timeout=15)
        if response.status_code == 404:
            return {
                "schema_version": "raqeeb.telemetry.search.v1",
                "status": "index_missing",
                "kind": kind,
                "index": index,
                "total": 0,
                "items": [],
                "timestamp": now_iso(),
            }

        response.raise_for_status()
        payload = response.json()
        hits_root = payload.get("hits", {}) or {}
        total_value = hits_root.get("total", 0)
        total = (
            int(total_value.get("value", 0))
            if isinstance(total_value, dict)
            else int(total_value or 0)
        )

        items = []
        for hit in hits_root.get("hits", []) or []:
            source = hit.get("_source", {}) or {}
            source["_index"] = hit.get("_index")
            source["_id"] = hit.get("_id")
            items.append(source)

        return {
            "schema_version": "raqeeb.telemetry.search.v1",
            "status": "ready",
            "kind": kind,
            "index": index,
            "total": total,
            "returned": len(items),
            "items": items,
            "timestamp": now_iso(),
        }

    except Exception as exc:
        return {
            "schema_version": "raqeeb.telemetry.search.v1",
            "status": "degraded",
            "kind": kind,
            "index": index,
            "total": 0,
            "items": [],
            "error": str(exc),
            "timestamp": now_iso(),
        }


def archive_intelligence() -> dict[str, Any]:
    visibility: dict[str, Any] = {}
    visibility_fn = globals().get("automation_archive_visibility")
    if callable(visibility_fn):
        try:
            visibility = visibility_fn() or {}
        except Exception as exc:
            visibility = {"status": "degraded", "error": str(exc)}

    return {
        "schema_version": "raqeeb.archive.intelligence.v1",
        "status": "ready",
        "timestamp": now_iso(),
        "storage_model": {
            "hot_searchable": "OpenSearch",
            "stream_transport": "Kafka",
            "cold_archive": "MinIO",
            "workflow_database": "PostgreSQL",
        },
        "hot_counts": {
            "raw_logs": os_count("sec-raw-events-000001"),
            "normalized_events": os_count("sec-events-000001"),
            "alerts": os_count("sec-alerts-000001"),
            "ml_findings": os_count("sec-ml-000001"),
        },
        "buckets": [
            {
                "bucket": "raqeeb-log-archive",
                "purpose": "Compressed raw and normalized telemetry with manifests and checksums.",
            },
            {
                "bucket": "raqeeb-case-archive",
                "purpose": "Closed SOC case investigation bundles.",
            },
            {
                "bucket": "raqeeb-ml-artifacts",
                "purpose": "Model artifacts, model cards, evaluations and approved feedback datasets.",
            },
            {
                "bucket": "raqeeb-governance-archive",
                "purpose": "Governance, compliance and audit exports.",
            },
        ],
        "existing_archive_visibility": visibility,
        "automation": {
            "ingestion": "automatic",
            "normalization_detection_risk_ml_xai": "automatic",
            "analyst_feedback": "human decision",
            "model_promotion": "human approval required",
            "containment": "human approval required",
            "current_log_archive": "manual snapshot command",
            "recommended_log_archive": "scheduled incremental archive after watermark protection",
        },
        "safety": {
            "deletion_enabled": False,
            "archive_before_delete_required": True,
            "production_model_auto_change": False,
        },
    }
