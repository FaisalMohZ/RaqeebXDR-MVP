import os
import hashlib
import socket
from typing import Any
from datetime import datetime, timezone

import psycopg
from psycopg.rows import dict_row
import requests
from fastapi import FastAPI, HTTPException

app = FastAPI(title="Raqeeb XDR Dashboard API", version="0.1.0")


def ok(name: str, detail: str = "ok") -> dict[str, Any]:
    return {"name": name, "status": "healthy", "detail": detail}


def fail(name: str, exc: Exception) -> dict[str, Any]:
    return {"name": name, "status": "unhealthy", "detail": str(exc)}


def http_check(name: str, url: str) -> dict[str, Any]:
    try:
        response = requests.get(url, timeout=3)
        status = "healthy" if response.ok else "degraded"
        return {"name": name, "status": status, "detail": str(response.status_code)}
    except Exception as exc:
        return fail(name, exc)


def postgres_check() -> dict[str, Any]:
    try:
        dsn = os.getenv(
            "POSTGRES_DSN",
            "postgresql://"
            + os.getenv("POSTGRES_USER", "raqeeb")
            + ":"
            + os.getenv("POSTGRES_PASSWORD", "raqeeb_demo_password")
            + "@"
            + os.getenv("POSTGRES_HOST", "postgres")
            + ":"
            + os.getenv("POSTGRES_PORT", "5432")
            + "/"
            + os.getenv("POSTGRES_DB", "raqeebxdr"),
        )
        with psycopg.connect(dsn, connect_timeout=3) as conn:
            with conn.cursor() as cur:
                cur.execute("select 1")
                cur.fetchone()
        return ok("postgres")
    except Exception as exc:
        return fail("postgres", exc)


def kafka_check() -> dict[str, Any]:
    try:
        host = os.getenv("KAFKA_HOST", "kafka")
        port = int(os.getenv("KAFKA_PORT", "9092"))
        with socket.create_connection((host, port), timeout=3):
            return ok("kafka")
    except Exception as exc:
        return fail("kafka", exc)


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "service": "dashboard-api",
        "status": "healthy",
        "phase": "phase01",
        "schema_version": "raqeeb.health.v1"
    }


@app.get("/api/health/services")
def service_health() -> dict[str, Any]:
    opensearch_url = os.getenv("OPENSEARCH_URL", "http://opensearch:9200")
    minio_health_url = os.getenv("MINIO_HEALTH_URL", "http://minio:9000/minio/health/live")
    dashboard_ui_url = os.getenv("DASHBOARD_UI_URL", "http://dashboard-ui")

    services = [
        ok("dashboard-api"),
        kafka_check(),
        http_check("opensearch", f"{opensearch_url}/_cluster/health"),
        postgres_check(),
        http_check("minio", minio_health_url),
        http_check("dashboard-ui", dashboard_ui_url),
    ]

    overall = "healthy" if all(item["status"] == "healthy" for item in services) else "degraded"

    return {
        "schema_version": "raqeeb.health.services.v1",
        "phase": "phase01",
        "status": overall,
        "services": services
    }


@app.get("/api/ml/model-card")
def ml_model_card_proxy() -> dict[str, Any]:
    url = os.getenv("ML_MODEL_CARD_URL", "http://layer3-ml:8087/model-card")

    try:
        response = requests.get(url, timeout=5)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "schema_version": "raqeeb.dashboard.ml_model_card_proxy.v1",
                "service": "dashboard-api",
                "phase": "phase05",
                "status": "unavailable",
                "upstream": url,
                "error": str(exc),
            },
        )

    if not response.ok:
        raise HTTPException(
            status_code=503,
            detail={
                "schema_version": "raqeeb.dashboard.ml_model_card_proxy.v1",
                "service": "dashboard-api",
                "phase": "phase05",
                "status": "upstream_error",
                "upstream": url,
                "upstream_status_code": response.status_code,
                "upstream_body": response.text[:1000],
            },
        )

    return response.json()


# ---------------------------------------------------------------------------
# Phase 6: PostgreSQL-backed SOC workflow
# Scope: assignment, status, notes, audit. Not full case/SOAR/evidence.
# ---------------------------------------------------------------------------

PHASE6_SCHEMA_VERSION = "raqeeb.soc.workflow_state.v1"
PHASE6_AUDIT_SCHEMA_VERSION = "raqeeb.audit.workflow_event.v1"

ALERT_INDEX = os.getenv("ALERT_INDEX", "sec-alerts-000001")
AUDIT_INDEX = os.getenv("AUDIT_INDEX", "sec-audit-000001")
OPENSEARCH_URL = os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
POSTGRES_DSN = os.getenv("POSTGRES_DSN")

ALLOWED_WORKFLOW_STATUSES = {
    "new",
    "assigned",
    "triaged",
    "investigating",
    "escalated",
    "resolved",
}

DEFAULT_WORKFLOW_STATUS = "new"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _stable_id(prefix: str, *parts: object) -> str:
    raw = "|".join(str(part) for part in parts)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}-{digest}"


def _json_safe(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, tuple):
        return [_json_safe(item) for item in value]
    return value


def _pg_connect():
    if not POSTGRES_DSN:
        raise HTTPException(
            status_code=503,
            detail={
                "schema_version": "raqeeb.soc.workflow_error.v1",
                "status": "unavailable",
                "error": "POSTGRES_DSN is not configured",
            },
        )

    return psycopg.connect(POSTGRES_DSN, row_factory=dict_row)


def _fetch_recent_alerts(limit: int) -> list[dict[str, Any]]:
    safe_limit = max(1, min(int(limit), 50))

    query = {
        "size": safe_limit,
        "query": {"match_all": {}},
        "sort": [
            {
                "@timestamp": {
                    "order": "desc",
                    "unmapped_type": "date",
                }
            }
        ],
    }

    response = requests.get(
        f"{OPENSEARCH_URL}/{ALERT_INDEX}/_search",
        json=query,
        timeout=10,
    )

    if response.status_code == 404:
        return []

    response.raise_for_status()
    payload = response.json()

    alerts: list[dict[str, Any]] = []
    for hit in payload.get("hits", {}).get("hits", []):
        src = hit.get("_source", {})
        display_id = src.get("display_id") or src.get("alert_id") or hit.get("_id")
        alerts.append(
            {
                "_id": hit.get("_id"),
                "display_id": display_id,
                "@timestamp": src.get("@timestamp"),
                "status": src.get("status"),
                "severity": src.get("severity"),
                "risk_score": src.get("risk_score"),
                "rule_id": src.get("rule_id"),
                "rule_name": src.get("rule_name"),
                "mitre": src.get("mitre"),
                "source": src,
            }
        )

    return alerts


def _workflow_state_for_alerts(alert_ids: list[str]) -> dict[str, dict[str, Any]]:
    if not alert_ids:
        return {}

    with _pg_connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                select
                    s.alert_id,
                    s.status,
                    s.assigned_to,
                    s.updated_at,
                    s.version,
                    coalesce(a.assignment_count, 0) as assignment_count,
                    coalesce(n.note_count, 0) as note_count
                from alert_workflow_state s
                left join (
                    select alert_id, count(*) as assignment_count
                    from alert_assignments
                    group by alert_id
                ) a on a.alert_id = s.alert_id
                left join (
                    select target_id as alert_id, count(*) as note_count
                    from workflow_notes
                    group by target_id
                ) n on n.alert_id = s.alert_id
                where s.alert_id = any(%s)
                """,
                (alert_ids,),
            )
            rows = cur.fetchall()

    return {row["alert_id"]: dict(row) for row in rows}


def _ensure_workflow_row_locked(cur, alert_id: str) -> dict[str, Any]:
    cur.execute(
        """
        select alert_id, status, assigned_to, updated_at, version
        from alert_workflow_state
        where alert_id = %s
        for update
        """,
        (alert_id,),
    )
    row = cur.fetchone()

    if row:
        return dict(row)

    cur.execute(
        """
        insert into alert_workflow_state (alert_id, status, assigned_to, updated_at, version)
        values (%s, %s, null, now(), 1)
        returning alert_id, status, assigned_to, updated_at, version
        """,
        (alert_id, DEFAULT_WORKFLOW_STATUS),
    )
    return dict(cur.fetchone())


def _write_workflow_audit(
    *,
    action: str,
    alert_id: str,
    actor: str,
    details: dict[str, Any],
) -> None:
    audit_id = _stable_id("AUD", action, alert_id, actor, _now_iso())
    event = {
        "schema_version": PHASE6_AUDIT_SCHEMA_VERSION,
        "@timestamp": _now_iso(),
        "audit_id": audit_id,
        "phase": "phase06",
        "service": {"name": "dashboard-api"},
        "action": action,
        "actor": actor,
        "target_type": "alert",
        "target_id": alert_id,
        "details": _json_safe(details),
    }

    response = requests.put(
        f"{OPENSEARCH_URL}/{AUDIT_INDEX}/_doc/{audit_id}",
        json=event,
        timeout=10,
    )
    response.raise_for_status()


@app.get("/api/soc/workbench")
def soc_workbench(limit: int = 25) -> dict[str, Any]:
    alerts = _fetch_recent_alerts(limit)
    alert_ids = [str(alert["display_id"]) for alert in alerts if alert.get("display_id")]
    workflow_map = _workflow_state_for_alerts(alert_ids)

    enriched_alerts: list[dict[str, Any]] = []
    for alert in alerts:
        alert_id = str(alert["display_id"])
        workflow = workflow_map.get(
            alert_id,
            {
                "alert_id": alert_id,
                "status": DEFAULT_WORKFLOW_STATUS,
                "assigned_to": None,
                "updated_at": None,
                "version": 0,
                "assignment_count": 0,
                "note_count": 0,
            },
        )

        enriched_alerts.append(
            {
                **alert,
                "workflow": workflow,
            }
        )

    return {
        "schema_version": "raqeeb.soc.workbench.v1",
        "phase": "phase06",
        "service": "dashboard-api",
        "count": len(enriched_alerts),
        "alerts": enriched_alerts,
    }


@app.get("/api/workflow/alerts/{alert_id}")
def workflow_alert_detail(alert_id: str) -> dict[str, Any]:
    with _pg_connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                select alert_id, status, assigned_to, updated_at, version
                from alert_workflow_state
                where alert_id = %s
                """,
                (alert_id,),
            )
            state = cur.fetchone()

            cur.execute(
                """
                select assignment_id, alert_id, assigned_to, assigned_by, assigned_at
                from alert_assignments
                where alert_id = %s
                order by assigned_at desc
                """,
                (alert_id,),
            )
            assignments = cur.fetchall()

            cur.execute(
                """
                select note_id, target_id, author, note, created_at
                from workflow_notes
                where target_id = %s
                order by created_at desc
                """,
                (alert_id,),
            )
            notes = cur.fetchall()

    return {
        "schema_version": PHASE6_SCHEMA_VERSION,
        "phase": "phase06",
        "service": "dashboard-api",
        "alert_id": alert_id,
        "workflow": state
        or {
            "alert_id": alert_id,
            "status": DEFAULT_WORKFLOW_STATUS,
            "assigned_to": None,
            "updated_at": None,
            "version": 0,
        },
        "assignments": assignments,
        "notes": notes,
    }


@app.post("/api/workflow/alerts/{alert_id}/assign")
def assign_alert(alert_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    assigned_to = str(payload.get("assigned_to", "")).strip()
    assigned_by = str(payload.get("assigned_by", "")).strip() or "system"

    if not assigned_to:
        raise HTTPException(status_code=400, detail="assigned_to is required")

    assignment_id = _stable_id("ASN", alert_id, assigned_to, assigned_by, _now_iso())

    with _pg_connect() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                previous = _ensure_workflow_row_locked(cur, alert_id)

                cur.execute(
                    """
                    update alert_workflow_state
                    set assigned_to = %s,
                        status = case when status = 'new' then 'assigned' else status end,
                        updated_at = now(),
                        version = version + 1
                    where alert_id = %s
                    returning alert_id, status, assigned_to, updated_at, version
                    """,
                    (assigned_to, alert_id),
                )
                state = dict(cur.fetchone())

                cur.execute(
                    """
                    insert into alert_assignments (
                        assignment_id,
                        alert_id,
                        assigned_to,
                        assigned_by,
                        assigned_at
                    )
                    values (%s, %s, %s, %s, now())
                    returning assignment_id, alert_id, assigned_to, assigned_by, assigned_at
                    """,
                    (assignment_id, alert_id, assigned_to, assigned_by),
                )
                assignment = dict(cur.fetchone())

    _write_workflow_audit(
        action="assign_alert",
        alert_id=alert_id,
        actor=assigned_by,
        details={
            "previous": previous,
            "current": state,
            "assignment": assignment,
        },
    )

    return {
        "schema_version": PHASE6_SCHEMA_VERSION,
        "phase": "phase06",
        "service": "dashboard-api",
        "operation": "assign_alert",
        "alert_id": alert_id,
        "workflow": state,
        "assignment": assignment,
    }


@app.post("/api/workflow/alerts/{alert_id}/status")
def update_alert_status(alert_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    status = str(payload.get("status", "")).strip().lower()
    actor = str(payload.get("actor", "")).strip() or "system"

    if status not in ALLOWED_WORKFLOW_STATUSES:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "invalid_status",
                "allowed_statuses": sorted(ALLOWED_WORKFLOW_STATUSES),
            },
        )

    with _pg_connect() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                previous = _ensure_workflow_row_locked(cur, alert_id)

                cur.execute(
                    """
                    update alert_workflow_state
                    set status = %s,
                        updated_at = now(),
                        version = version + 1
                    where alert_id = %s
                    returning alert_id, status, assigned_to, updated_at, version
                    """,
                    (status, alert_id),
                )
                state = dict(cur.fetchone())

    _write_workflow_audit(
        action="update_alert_status",
        alert_id=alert_id,
        actor=actor,
        details={
            "previous": previous,
            "current": state,
        },
    )

    return {
        "schema_version": PHASE6_SCHEMA_VERSION,
        "phase": "phase06",
        "service": "dashboard-api",
        "operation": "update_alert_status",
        "alert_id": alert_id,
        "workflow": state,
    }


@app.post("/api/workflow/alerts/{alert_id}/notes")
def add_workflow_note(alert_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    author = str(payload.get("author", "")).strip() or "system"
    note = str(payload.get("note", "")).strip()

    if not note:
        raise HTTPException(status_code=400, detail="note is required")

    note_id = _stable_id("NOTE", alert_id, author, note, _now_iso())

    with _pg_connect() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                _ensure_workflow_row_locked(cur, alert_id)

                cur.execute(
                    """
                    insert into workflow_notes (
                        note_id,
                        target_id,
                        author,
                        note,
                        created_at
                    )
                    values (%s, %s, %s, %s, now())
                    returning note_id, target_id, author, note, created_at
                    """,
                    (note_id, alert_id, author, note),
                )
                note_row = dict(cur.fetchone())

    _write_workflow_audit(
        action="add_workflow_note",
        alert_id=alert_id,
        actor=author,
        details={
            "note_id": note_id,
        },
    )

    return {
        "schema_version": PHASE6_SCHEMA_VERSION,
        "phase": "phase06",
        "service": "dashboard-api",
        "operation": "add_workflow_note",
        "alert_id": alert_id,
        "note": note_row,
    }

