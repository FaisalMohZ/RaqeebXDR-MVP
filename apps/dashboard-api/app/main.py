import os
import hashlib
import socket
from typing import Any
from datetime import datetime, timezone

import psycopg
from psycopg.rows import dict_row
import requests
from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI, HTTPException

app = FastAPI(title="Raqeeb XDR Dashboard API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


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


# ---------------------------------------------------------------------------
# Phase 7: Case management and evidence handling
# Scope: create case from alert, case state, evidence metadata, notes, audit.
# ---------------------------------------------------------------------------

PHASE7_CASE_SCHEMA_VERSION = "raqeeb.case.management.v1"
PHASE7_EVIDENCE_SCHEMA_VERSION = "raqeeb.case.evidence.v1"
PHASE7_AUDIT_SCHEMA_VERSION = "raqeeb.audit.case_event.v1"

CASE_INDEX = os.getenv("CASE_INDEX", "sec-cases-000001")
EVIDENCE_INDEX = os.getenv("EVIDENCE_INDEX", "sec-evidence-000001")

ALLOWED_CASE_STATUSES = {
    "open",
    "triaged",
    "investigating",
    "contained",
    "eradicated",
    "recovered",
    "closed",
}

ALLOWED_CASE_PRIORITIES = {
    "low",
    "medium",
    "high",
    "critical",
}


def _case_id_from_alert(alert_id: str) -> str:
    return _stable_id("CASE", alert_id)


def _evidence_id(case_id: str, title: str, evidence_type: str) -> str:
    return _stable_id("EVD", case_id, title, evidence_type, _now_iso())


def _ensure_phase7_tables() -> None:
    with _pg_connect() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    create table if not exists case_workflow_state (
                      case_id text primary key,
                      status text not null,
                      assigned_to text,
                      severity text,
                      created_at timestamptz not null default now(),
                      updated_at timestamptz not null default now()
                    )
                    """
                )

                cur.execute(
                    """
                    alter table case_workflow_state
                    add column if not exists title text
                    """
                )

                cur.execute(
                    """
                    alter table case_workflow_state
                    add column if not exists priority text
                    """
                )

                cur.execute(
                    """
                    alter table case_workflow_state
                    add column if not exists source_alert_id text
                    """
                )

                cur.execute(
                    """
                    alter table case_workflow_state
                    add column if not exists version integer not null default 1
                    """
                )

                cur.execute(
                    """
                    create table if not exists case_alerts (
                      case_id text not null,
                      alert_id text not null,
                      linked_at timestamptz not null default now(),
                      primary key (case_id, alert_id)
                    )
                    """
                )

                cur.execute(
                    """
                    create table if not exists case_evidence (
                      evidence_id text primary key,
                      case_id text not null,
                      evidence_type text not null,
                      title text not null,
                      description text,
                      source_uri text,
                      sha256 text,
                      collected_by text not null,
                      collected_at timestamptz not null default now()
                    )
                    """
                )


def _fetch_alert_by_display_id(alert_id: str) -> dict[str, Any] | None:
    query = {
        "size": 1,
        "query": {
            "bool": {
                "should": [
                    {"term": {"display_id.keyword": alert_id}},
                    {"term": {"alert_id.keyword": alert_id}},
                    {"term": {"_id": alert_id}},
                ],
                "minimum_should_match": 1,
            }
        },
    }

    response = requests.get(
        f"{OPENSEARCH_URL}/{ALERT_INDEX}/_search",
        json=query,
        timeout=10,
    )

    if response.status_code == 404:
        return None

    response.raise_for_status()
    hits = response.json().get("hits", {}).get("hits", [])

    if not hits:
        return None

    hit = hits[0]
    src = hit.get("_source", {})
    return {
        "_id": hit.get("_id"),
        "display_id": src.get("display_id") or src.get("alert_id") or hit.get("_id"),
        "source": src,
    }


def _write_case_audit(
    *,
    action: str,
    case_id: str,
    actor: str,
    details: dict[str, Any],
) -> None:
    audit_id = _stable_id("AUD", "case", action, case_id, actor, _now_iso())
    event = {
        "schema_version": PHASE7_AUDIT_SCHEMA_VERSION,
        "@timestamp": _now_iso(),
        "audit_id": audit_id,
        "phase": "phase07",
        "service": {"name": "dashboard-api"},
        "action": action,
        "actor": actor,
        "target_type": "case",
        "target_id": case_id,
        "details": _json_safe(details),
    }

    response = requests.put(
        f"{OPENSEARCH_URL}/{AUDIT_INDEX}/_doc/{audit_id}",
        json=event,
        timeout=10,
    )
    response.raise_for_status()


def _index_case_document(case_doc: dict[str, Any]) -> None:
    response = requests.put(
        f"{OPENSEARCH_URL}/{CASE_INDEX}/_doc/{case_doc['case_id']}",
        json=_json_safe(case_doc),
        timeout=10,
    )
    response.raise_for_status()


def _index_evidence_document(evidence_doc: dict[str, Any]) -> None:
    response = requests.put(
        f"{OPENSEARCH_URL}/{EVIDENCE_INDEX}/_doc/{evidence_doc['evidence_id']}",
        json=_json_safe(evidence_doc),
        timeout=10,
    )
    response.raise_for_status()


def _case_row_to_doc(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": PHASE7_CASE_SCHEMA_VERSION,
        "case_id": row["case_id"],
        "title": row.get("title"),
        "status": row["status"],
        "priority": row.get("priority"),
        "severity": row.get("severity"),
        "assigned_to": row.get("assigned_to"),
        "source_alert_id": row.get("source_alert_id"),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
        "version": row.get("version"),
    }


@app.post("/api/cases/from-alert/{alert_id}")
def create_case_from_alert(alert_id: str, payload: dict[str, Any] = None) -> dict[str, Any]:
    """
    Explicit case creation.

    Product rules:
    - Creating a case must not change alert workflow status.
    - Case lifecycle status is stored separately in case_status.
    - Only one open case is allowed per alert.
    - Generic title: SOC Alert Case.
    """
    from datetime import datetime, timezone
    import uuid

    payload = payload or {}
    alert_id = str(alert_id or "").strip()

    if not alert_id:
        raise HTTPException(status_code=400, detail="alert_id is required")

    now = datetime.now(timezone.utc)

    assigned_to = str(payload.get("assigned_to") or payload.get("owner") or "l1-analyst-01").strip()
    requested_by = str(payload.get("requested_by") or payload.get("actor") or payload.get("created_by") or assigned_to).strip()
    owner_role = str(payload.get("owner_role") or ("soc_l2" if assigned_to.startswith("l2-") else "soc_l1")).strip()

    def iso(v):
        if not v:
            return None
        try:
            return v.isoformat().replace("+00:00", "Z")
        except Exception:
            return str(v)

    def row_to_dict(cols, row):
        if row is None:
            return {}
        if isinstance(row, dict):
            return dict(row)
        if hasattr(row, "keys"):
            try:
                return {k: row[k] for k in row.keys()}
            except Exception:
                pass
        return dict(zip(cols, row))

    try:
        with _pg_connect() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    ALTER TABLE case_workflow_state
                    ADD COLUMN IF NOT EXISTS explicit_case boolean NOT NULL DEFAULT false;
                """)
                cur.execute("""
                    ALTER TABLE case_workflow_state
                    ADD COLUMN IF NOT EXISTS case_status text;
                """)
                cur.execute("""
                    ALTER TABLE case_workflow_state
                    ADD COLUMN IF NOT EXISTS requested_by text;
                """)
                cur.execute("""
                    ALTER TABLE case_workflow_state
                    ADD COLUMN IF NOT EXISTS owner_role text;
                """)

                # Return existing active/open case instead of creating duplicates.
                cur.execute(
                    """
                    SELECT
                        case_id,
                        source_alert_id,
                        title,
                        status,
                        COALESCE(case_status, 'open') AS case_status,
                        assigned_to,
                        requested_by,
                        owner_role,
                        severity,
                        priority,
                        created_at,
                        updated_at,
                        explicit_case
                    FROM case_workflow_state
                    WHERE source_alert_id = %s
                      AND COALESCE(explicit_case, false) = true
                      AND COALESCE(case_status, 'open') <> 'closed'
                    ORDER BY updated_at DESC NULLS LAST, created_at DESC NULLS LAST
                    LIMIT 1;
                    """,
                    (alert_id,),
                )

                cols = [d[0] for d in cur.description]
                existing = row_to_dict(cols, cur.fetchone())

                if existing:
                    cur.execute(
                        """
                        INSERT INTO case_alerts (case_id, alert_id, linked_at)
                        VALUES (%s, %s, %s)
                        ON CONFLICT DO NOTHING;
                        """,
                        (existing.get("case_id"), alert_id, now),
                    )

                    conn.commit()

                    case_doc = {
                        "case_id": existing.get("case_id"),
                        "id": existing.get("case_id"),
                        "source_alert_id": existing.get("source_alert_id"),
                        "title": existing.get("title") or "SOC Alert Case",
                        "status": existing.get("case_status") or "open",
                        "case_status": existing.get("case_status") or "open",
                        "alert_workflow_status": existing.get("status"),
                        "assigned_to": existing.get("assigned_to"),
                        "requested_by": existing.get("requested_by") or existing.get("assigned_to"),
                        "owner_role": existing.get("owner_role") or ("soc_l2" if str(existing.get("assigned_to") or "").startswith("l2-") else "soc_l1"),
                        "severity": existing.get("severity"),
                        "priority": existing.get("priority"),
                        "created_at": iso(existing.get("created_at")),
                        "updated_at": iso(existing.get("updated_at")),
                        "explicit_case": True,
                    }

                    return {
                        "status": "ready",
                        "operation": "existing_open_case",
                        "created": False,
                        "existing_open_case": True,
                        "case_id": case_doc["case_id"],
                        "alert_id": alert_id,
                        "case": case_doc,
                    }

                # Snapshot current alert workflow status, but keep case_status separate.
                cur.execute(
                    """
                    SELECT status, assigned_to
                    FROM case_workflow_state
                    WHERE source_alert_id = %s
                      AND COALESCE(explicit_case, false) = false
                    ORDER BY updated_at DESC NULLS LAST, created_at DESC NULLS LAST
                    LIMIT 1;
                    """,
                    (alert_id,),
                )

                workflow_row = cur.fetchone()
                alert_workflow_status = "new"
                if workflow_row:
                    try:
                        alert_workflow_status = workflow_row[0] or "new"
                    except Exception:
                        alert_workflow_status = "new"

                case_id = str(payload.get("case_id") or f"CASE-{uuid.uuid4().hex[:16]}").strip()
                title = "SOC Alert Case"

                cur.execute(
                    """
                    INSERT INTO case_workflow_state (
                        case_id,
                        status,
                        case_status,
                        assigned_to,
                        requested_by,
                        owner_role,
                        severity,
                        created_at,
                        updated_at,
                        title,
                        priority,
                        source_alert_id,
                        version,
                        explicit_case
                    )
                    VALUES (%s,%s,'open',%s,%s,%s,%s,%s,%s,%s,%s,%s,1,true)
                    ON CONFLICT (case_id) DO UPDATE SET
                        case_status = 'open',
                        assigned_to = EXCLUDED.assigned_to,
                        requested_by = EXCLUDED.requested_by,
                        owner_role = EXCLUDED.owner_role,
                        severity = EXCLUDED.severity,
                        updated_at = EXCLUDED.updated_at,
                        title = EXCLUDED.title,
                        priority = EXCLUDED.priority,
                        source_alert_id = EXCLUDED.source_alert_id,
                        explicit_case = true,
                        version = COALESCE(case_workflow_state.version, 0) + 1
                    RETURNING
                        case_id,
                        source_alert_id,
                        title,
                        status,
                        case_status,
                        assigned_to,
                        requested_by,
                        owner_role,
                        severity,
                        priority,
                        created_at,
                        updated_at,
                        explicit_case;
                    """,
                    (
                        case_id,
                        alert_workflow_status,
                        assigned_to,
                        requested_by,
                        owner_role,
                        str(payload.get("severity") or payload.get("priority") or "medium"),
                        now,
                        now,
                        title,
                        str(payload.get("priority") or "medium"),
                        alert_id,
                    ),
                )

                cols = [d[0] for d in cur.description]
                row = row_to_dict(cols, cur.fetchone())

                cur.execute(
                    """
                    INSERT INTO case_alerts (case_id, alert_id, linked_at)
                    VALUES (%s, %s, %s)
                    ON CONFLICT DO NOTHING;
                    """,
                    (case_id, alert_id, now),
                )

            conn.commit()

        case_doc = {
            "case_id": row.get("case_id"),
            "id": row.get("case_id"),
            "source_alert_id": row.get("source_alert_id"),
            "title": row.get("title") or "SOC Alert Case",
            "status": row.get("case_status") or "open",
            "case_status": row.get("case_status") or "open",
            "alert_workflow_status": row.get("status"),
            "assigned_to": row.get("assigned_to"),
            "requested_by": row.get("requested_by"),
            "owner_role": row.get("owner_role"),
            "severity": row.get("severity"),
            "priority": row.get("priority"),
            "created_at": iso(row.get("created_at")),
            "updated_at": iso(row.get("updated_at")),
            "explicit_case": True,
        }

        return {
            "status": "ready",
            "operation": "create_case_from_alert",
            "created": True,
            "existing_open_case": False,
            "case_id": case_doc["case_id"],
            "alert_id": alert_id,
            "case": case_doc,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"create_case_from_alert failed: {e}")


@app.get("/api/cases")
def list_cases(limit: int = 25) -> dict[str, Any]:
    """
    Defensive explicit-case list.

    Product rules:
    - status returned to UI is case_status only: open / closed.
    - alert_workflow_status is separate and must not be treated as case status.
    - title is normalized to "SOC Alert Case".
    - no non-explicit workflow-only rows are returned.
    """
    try:
        limit = int(limit or 25)
    except Exception:
        limit = 25

    limit = max(1, min(limit, 500))

    def iso(v):
        if not v:
            return None
        try:
            return v.isoformat().replace("+00:00", "Z")
        except Exception:
            return str(v)

    def row_to_dict(cols, row):
        if row is None:
            return {}
        if isinstance(row, dict):
            return dict(row)
        if hasattr(row, "keys"):
            try:
                return {k: row[k] for k in row.keys()}
            except Exception:
                pass
        try:
            return dict(zip(cols, row))
        except Exception:
            return {}

    def table_has_column(cur, table, column):
        cur.execute(
            """
            SELECT EXISTS (
              SELECT 1
              FROM information_schema.columns
              WHERE table_schema = 'public'
                AND table_name = %s
                AND column_name = %s
            );
            """,
            (table, column),
        )
        return bool(cur.fetchone()[0])

    def safe_count(cur, table, case_id):
        try:
            if not table_has_column(cur, table, "case_id"):
                return 0
            cur.execute(f"SELECT COUNT(*) FROM {table} WHERE case_id = %s;", (case_id,))
            return int(cur.fetchone()[0] or 0)
        except Exception:
            return 0

    try:
        with _pg_connect() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    ALTER TABLE case_workflow_state
                    ADD COLUMN IF NOT EXISTS explicit_case boolean NOT NULL DEFAULT false;
                """)
                cur.execute("""
                    ALTER TABLE case_workflow_state
                    ADD COLUMN IF NOT EXISTS case_status text;
                """)
                cur.execute("""
                    ALTER TABLE case_workflow_state
                    ADD COLUMN IF NOT EXISTS requested_by text;
                """)
                cur.execute("""
                    ALTER TABLE case_workflow_state
                    ADD COLUMN IF NOT EXISTS owner_role text;
                """)

                # Normalize explicit cases. This does not touch non-explicit SOC workflow rows.
                cur.execute("""
                    UPDATE case_workflow_state
                    SET title = 'SOC Alert Case'
                    WHERE COALESCE(explicit_case, false) = true
                      AND COALESCE(title, '') <> 'SOC Alert Case';
                """)

                cur.execute("""
                    UPDATE case_workflow_state
                    SET case_status =
                      CASE
                        WHEN COALESCE(case_status, '') IN ('open', 'closed') THEN case_status
                        WHEN status IN ('closed', 'closed_approved', 'closed_false_positive', 'false_positive', 'resolved', 'archived_duplicate') THEN 'closed'
                        ELSE 'open'
                      END
                    WHERE COALESCE(explicit_case, false) = true
                      AND COALESCE(case_status, '') NOT IN ('open', 'closed');
                """)

                cur.execute("""
                    UPDATE case_workflow_state
                    SET requested_by = COALESCE(NULLIF(requested_by, ''), assigned_to, 'l1-analyst-01'),
                        owner_role = COALESCE(
                          NULLIF(owner_role, ''),
                          CASE WHEN COALESCE(assigned_to, '') LIKE 'l2-%%' THEN 'soc_l2' ELSE 'soc_l1' END
                        )
                    WHERE COALESCE(explicit_case, false) = true;
                """)

                cur.execute(
                    """
                    SELECT
                        case_id,
                        source_alert_id,
                        title,
                        status,
                        case_status,
                        assigned_to,
                        requested_by,
                        owner_role,
                        severity,
                        priority,
                        created_at,
                        updated_at,
                        version,
                        explicit_case
                    FROM case_workflow_state
                    WHERE COALESCE(explicit_case, false) = true
                    ORDER BY updated_at DESC NULLS LAST, created_at DESC NULLS LAST
                    LIMIT %s;
                    """,
                    (limit,),
                )

                cols = [d[0] for d in cur.description]
                raw_rows = [row_to_dict(cols, r) for r in cur.fetchall()]

                cases = []
                for r in raw_rows:
                    case_id = r.get("case_id")
                    case_status = str(r.get("case_status") or "open").strip().lower()
                    if case_status not in ("open", "closed"):
                        case_status = "open"

                    assigned_to = r.get("assigned_to") or "l1-analyst-01"
                    requested_by = r.get("requested_by") or assigned_to
                    owner_role = r.get("owner_role") or ("soc_l2" if str(assigned_to).startswith("l2-") else "soc_l1")

                    cases.append({
                        "case_id": case_id,
                        "id": case_id,
                        "source_alert_id": r.get("source_alert_id"),
                        "title": "SOC Alert Case",
                        "status": case_status,
                        "case_status": case_status,
                        "is_open": case_status != "closed",
                        "alert_workflow_status": r.get("status"),
                        "assigned_to": assigned_to,
                        "requested_by": requested_by,
                        "owner_role": owner_role,
                        "severity": r.get("severity"),
                        "priority": r.get("priority"),
                        "created_at": iso(r.get("created_at")),
                        "updated_at": iso(r.get("updated_at")),
                        "version": r.get("version"),
                        "explicit_case": True,
                        "alert_count": safe_count(cur, "case_alerts", case_id),
                        "evidence_count": safe_count(cur, "case_evidence", case_id) + safe_count(cur, "case_evidence_registry", case_id),
                        "response_action_count": safe_count(cur, "response_actions", case_id),
                    })

            conn.commit()

        return {
            "status": "ready",
            "schema_version": "raqeeb.case.list.explicit.v3.safe",
            "explicit_case_filter": True,
            "case_status_separate": True,
            "count": len(cases),
            "limit": limit,
            "cases": cases,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"list_cases safe failed: {e}")


@app.get("/api/cases/{case_id}")
def case_detail(case_id: str) -> dict[str, Any]:
    """
    Minimal safe case detail v4.

    Purpose:
    - avoid HTTP 500 from brittle evidence/raw-table serialization
    - return clean Case & Evidence detail
    - keep case_status separate from alert_workflow_status
    - do not mutate SOC alert workflow
    """
    case_id = str(case_id or "").strip()

    if not case_id or case_id in ("case_id", "[object Object]", "undefined", "null"):
        raise HTTPException(status_code=404, detail="case not found")

    def iso(v):
        if not v:
            return None
        try:
            return v.isoformat().replace("+00:00", "Z")
        except Exception:
            return str(v)

    def row_to_dict(cols, row):
        if row is None:
            return {}
        if isinstance(row, dict):
            return dict(row)
        if hasattr(row, "keys"):
            try:
                return {k: row[k] for k in row.keys()}
            except Exception:
                pass
        return dict(zip(cols, row))

    def has_table(cur, table):
        cur.execute(
            """
            SELECT EXISTS (
              SELECT 1
              FROM information_schema.tables
              WHERE table_schema='public'
                AND table_name=%s
            );
            """,
            (table,),
        )
        return bool(cur.fetchone()[0])

    def has_col(cur, table, col):
        cur.execute(
            """
            SELECT EXISTS (
              SELECT 1
              FROM information_schema.columns
              WHERE table_schema='public'
                AND table_name=%s
                AND column_name=%s
            );
            """,
            (table, col),
        )
        return bool(cur.fetchone()[0])

    def count_case_rows(cur, table, case_id):
        try:
            if not has_table(cur, table):
                return 0
            if not has_col(cur, table, "case_id"):
                return 0
            cur.execute(f"SELECT COUNT(*) FROM {table} WHERE case_id=%s;", (case_id,))
            return int(cur.fetchone()[0] or 0)
        except Exception:
            return 0

    try:
        with _pg_connect() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    ALTER TABLE case_workflow_state
                    ADD COLUMN IF NOT EXISTS explicit_case boolean NOT NULL DEFAULT false;
                """)
                cur.execute("""
                    ALTER TABLE case_workflow_state
                    ADD COLUMN IF NOT EXISTS case_status text;
                """)
                cur.execute("""
                    ALTER TABLE case_workflow_state
                    ADD COLUMN IF NOT EXISTS requested_by text;
                """)
                cur.execute("""
                    ALTER TABLE case_workflow_state
                    ADD COLUMN IF NOT EXISTS owner_role text;
                """)

                cur.execute(
                    """
                    SELECT
                        case_id,
                        source_alert_id,
                        COALESCE(title, 'SOC Alert Case') AS title,
                        status AS alert_workflow_status,
                        COALESCE(case_status, 'open') AS case_status,
                        assigned_to,
                        COALESCE(requested_by, assigned_to) AS requested_by,
                        COALESCE(
                          owner_role,
                          CASE WHEN COALESCE(assigned_to, '') LIKE 'l2-%%' THEN 'soc_l2' ELSE 'soc_l1' END
                        ) AS owner_role,
                        severity,
                        priority,
                        created_at,
                        updated_at,
                        version,
                        explicit_case
                    FROM case_workflow_state
                    WHERE case_id = %s
                      AND COALESCE(explicit_case, false) = true
                    LIMIT 1;
                    """,
                    (case_id,),
                )

                cols = [d[0] for d in cur.description]
                row = row_to_dict(cols, cur.fetchone())

                if not row:
                    raise HTTPException(status_code=404, detail="case not found")

                # Keep explicit case title simple.
                if row.get("title") != "SOC Alert Case":
                    cur.execute(
                        """
                        UPDATE case_workflow_state
                        SET title='SOC Alert Case'
                        WHERE case_id=%s
                          AND COALESCE(explicit_case, false)=true;
                        """,
                        (case_id,),
                    )
                    row["title"] = "SOC Alert Case"

                # Ultra-minimal linked-alert representation.
                # Do not query case_alerts here; demo schemas vary and this route must not 500.
                alerts = []
                if row.get("source_alert_id"):
                    alerts = [{
                        "case_id": row.get("case_id"),
                        "alert_id": row.get("source_alert_id"),
                        "linked_at": None,
                    }]

                evidence_count = (
                    count_case_rows(cur, "case_evidence", case_id)
                    + count_case_rows(cur, "case_evidence_registry", case_id)
                )
                response_action_count = count_case_rows(cur, "response_actions", case_id)

            conn.commit()

        case_status = str(row.get("case_status") or "open").lower()
        if case_status not in ("open", "closed"):
            case_status = "open"

        assigned_to = row.get("assigned_to") or "l1-analyst-01"
        requested_by = row.get("requested_by") or assigned_to
        owner_role = row.get("owner_role") or ("soc_l2" if str(assigned_to).startswith("l2-") else "soc_l1")

        case_doc = {
            "case_id": row.get("case_id"),
            "id": row.get("case_id"),
            "source_alert_id": row.get("source_alert_id"),
            "title": "SOC Alert Case",
            "status": case_status,
            "case_status": case_status,
            "is_open": case_status != "closed",
            "alert_workflow_status": row.get("alert_workflow_status"),
            "assigned_to": assigned_to,
            "requested_by": requested_by,
            "owner_role": owner_role,
            "severity": row.get("severity"),
            "priority": row.get("priority"),
            "created_at": iso(row.get("created_at")),
            "updated_at": iso(row.get("updated_at")),
            "version": row.get("version"),
            "explicit_case": True,
            "alert_count": len(alerts),
            "evidence_count": evidence_count,
            "response_action_count": response_action_count,
        }

        return {
            "status": "ready",
            "schema_version": "raqeeb.case.detail.v4.minimal",
            "case_status_separate": True,
            "case_id": case_doc["case_id"],
            "case": case_doc,
            "alerts": [
                {
                    "case_id": str(a.get("case_id") or ""),
                    "alert_id": str(a.get("alert_id") or ""),
                    "linked_at": iso(a.get("linked_at")),
                }
                for a in alerts
            ],
            "evidence": [],
            "evidence_registry": [],
            "response_actions": [],
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"case detail v4 minimal failed: {e}")


@app.post("/api/cases/{case_id}/status")
def update_case_status(case_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    """
    Update Case & Evidence lifecycle status only.

    This must not change SOC alert workflow status.
    """
    from datetime import datetime, timezone

    case_id = str(case_id or "").strip()
    payload = payload or {}

    if not case_id:
        raise HTTPException(status_code=400, detail="case_id is required")

    raw_status = str(payload.get("status") or payload.get("case_status") or "").strip().lower()
    if raw_status in ("closed", "close", "resolved", "done"):
        case_status = "closed"
    else:
        case_status = "open"

    now = datetime.now(timezone.utc)

    try:
        with _pg_connect() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    ALTER TABLE case_workflow_state
                    ADD COLUMN IF NOT EXISTS case_status text;
                """)

                cur.execute(
                    """
                    UPDATE case_workflow_state
                    SET case_status = %s,
                        updated_at = %s,
                        version = COALESCE(version, 0) + 1
                    WHERE case_id = %s
                      AND COALESCE(explicit_case, false) = true
                    RETURNING case_id, source_alert_id, title, status AS alert_workflow_status, case_status, assigned_to, updated_at;
                    """,
                    (case_status, now, case_id),
                )

                row = cur.fetchone()
                if not row:
                    raise HTTPException(status_code=404, detail="case not found")

            conn.commit()

        return {
            "status": "ready",
            "operation": "update_case_status",
            "case_id": case_id,
            "case_status": case_status,
            "alert_workflow_unchanged": True,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"update_case_status failed: {e}")


@app.post("/api/cases/{case_id}/notes")
def add_case_note(case_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    _ensure_phase7_tables()

    author = str(payload.get("author", "")).strip() or "l2-analyst-01"
    note = str(payload.get("note", "")).strip()

    if not note:
        raise HTTPException(status_code=400, detail="note is required")

    note_id = _stable_id("NOTE", case_id, author, note, _now_iso())

    with _pg_connect() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("select case_id from case_workflow_state where case_id = %s", (case_id,))
                if not cur.fetchone():
                    raise HTTPException(status_code=404, detail="case not found")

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
                    (note_id, case_id, author, note),
                )
                note_row = dict(cur.fetchone())

    _write_case_audit(
        action="add_case_note",
        case_id=case_id,
        actor=author,
        details={
            "note_id": note_id,
        },
    )

    return {
        "schema_version": PHASE7_CASE_SCHEMA_VERSION,
        "phase": "phase07",
        "service": "dashboard-api",
        "operation": "add_case_note",
        "case_id": case_id,
        "note": note_row,
    }


@app.post("/api/cases/{case_id}/evidence")
def add_case_evidence(case_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    _ensure_phase7_tables()

    evidence_type = str(payload.get("evidence_type", "")).strip().lower() or "log"
    title = str(payload.get("title", "")).strip()
    description = str(payload.get("description", "")).strip()
    source_uri = str(payload.get("source_uri", "")).strip()
    sha256 = str(payload.get("sha256", "")).strip()
    collected_by = str(payload.get("collected_by", "")).strip() or "l2-analyst-01"

    if not title:
        raise HTTPException(status_code=400, detail="title is required")

    evidence_id = _evidence_id(case_id, title, evidence_type)

    with _pg_connect() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("select case_id from case_workflow_state where case_id = %s", (case_id,))
                if not cur.fetchone():
                    raise HTTPException(status_code=404, detail="case not found")

                cur.execute(
                    """
                    insert into case_evidence (
                        evidence_id,
                        case_id,
                        evidence_type,
                        title,
                        description,
                        source_uri,
                        sha256,
                        collected_by,
                        collected_at
                    )
                    values (%s, %s, %s, %s, %s, %s, %s, %s, now())
                    returning
                        evidence_id,
                        case_id,
                        evidence_type,
                        title,
                        description,
                        source_uri,
                        sha256,
                        collected_by,
                        collected_at
                    """,
                    (
                        evidence_id,
                        case_id,
                        evidence_type,
                        title,
                        description,
                        source_uri,
                        sha256,
                        collected_by,
                    ),
                )
                evidence_row = dict(cur.fetchone())

    evidence_doc = {
        "schema_version": PHASE7_EVIDENCE_SCHEMA_VERSION,
        **evidence_row,
    }

    _index_evidence_document(evidence_doc)

    _write_case_audit(
        action="add_case_evidence",
        case_id=case_id,
        actor=collected_by,
        details={
            "evidence_id": evidence_id,
            "evidence_type": evidence_type,
            "title": title,
        },
    )

    return {
        "schema_version": PHASE7_EVIDENCE_SCHEMA_VERSION,
        "phase": "phase07",
        "service": "dashboard-api",
        "operation": "add_case_evidence",
        "case_id": case_id,
        "evidence": evidence_doc,
    }


# ---------------------------------------------------------------------------
# Phase 7 continuation: Governed SOAR response and approval workflow
# Scope: human-approved simulated response only. No destructive automation.
# ---------------------------------------------------------------------------

PHASE7_RESPONSE_SCHEMA_VERSION = "raqeeb.response.action.v1"
PHASE7_APPROVAL_SCHEMA_VERSION = "raqeeb.response.approval.v1"
PHASE7_GOVERNANCE_SCHEMA_VERSION = "raqeeb.response.governance.v1"
PHASE7_RESPONSE_AUDIT_SCHEMA_VERSION = "raqeeb.audit.response_event.v1"

ACTION_INDEX = os.getenv("ACTION_INDEX", "sec-actions-000001")
APPROVAL_INDEX = os.getenv("APPROVAL_INDEX", "sec-approvals-000001")
GOVERNANCE_INDEX = os.getenv("GOVERNANCE_INDEX", "sec-governance-000001")

RESPONSE_ACTION_STATUSES = {
    "pending_approval",
    "approved",
    "rejected",
    "executed_simulated",
    "cancelled",
}

RESPONSE_APPROVAL_DECISIONS = {
    "approved",
    "rejected",
}

RESPONSE_PLAYBOOKS = {
    "PBK-CONTAIN-HOST-SIM": {
        "playbook_id": "PBK-CONTAIN-HOST-SIM",
        "name": "Simulated Host Isolation",
        "action_type": "simulate_host_isolation",
        "risk_level": "high",
        "approval_required": True,
        "description": "Simulates endpoint isolation approval and execution without touching a real host.",
    },
    "PBK-BLOCK-IP-SIM": {
        "playbook_id": "PBK-BLOCK-IP-SIM",
        "name": "Simulated IP Block",
        "action_type": "simulate_ip_block",
        "risk_level": "medium",
        "approval_required": True,
        "description": "Simulates a firewall/IP block request and execution without changing network controls.",
    },
    "PBK-DISABLE-USER-SIM": {
        "playbook_id": "PBK-DISABLE-USER-SIM",
        "name": "Simulated User Disable",
        "action_type": "simulate_user_disable",
        "risk_level": "high",
        "approval_required": True,
        "description": "Simulates an identity disable workflow without changing an identity provider.",
    },
    "PBK-COLLECT-FORENSICS-SIM": {
        "playbook_id": "PBK-COLLECT-FORENSICS-SIM",
        "name": "Simulated Forensic Collection",
        "action_type": "simulate_forensic_collection",
        "risk_level": "low",
        "approval_required": False,
        "description": "Simulates forensic collection metadata generation without collecting real files.",
    },
}


def _json_text(value: Any) -> str:
    import json as _json

    return _json.dumps(_json_safe(value), sort_keys=True)


def _ensure_phase7_response_tables() -> None:
    _ensure_phase7_tables()

    with _pg_connect() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    create table if not exists response_actions (
                      action_id text primary key,
                      case_id text not null,
                      playbook_id text not null,
                      action_type text not null,
                      title text not null,
                      description text,
                      status text not null,
                      requested_by text not null,
                      approved_by text,
                      approval_status text,
                      created_at timestamptz not null default now(),
                      updated_at timestamptz not null default now(),
                      executed_at timestamptz
                    )
                    """
                )

                cur.execute(
                    """
                    create table if not exists response_approvals (
                      approval_id text primary key,
                      action_id text not null,
                      case_id text not null,
                      decision text not null,
                      approver text not null,
                      reason text,
                      decided_at timestamptz not null default now()
                    )
                    """
                )

                cur.execute(
                    """
                    create table if not exists response_governance (
                      governance_id text primary key,
                      action_id text not null,
                      case_id text not null,
                      control text not null,
                      decision text not null,
                      actor text not null,
                      details text,
                      created_at timestamptz not null default now()
                    )
                    """
                )


def _require_case_exists(cur, case_id: str) -> dict[str, Any]:
    cur.execute(
        """
        select
            case_id,
            status,
            assigned_to,
            severity,
            title,
            priority,
            source_alert_id,
            created_at,
            updated_at,
            version
        from case_workflow_state
        where case_id = %s
        """,
        (case_id,),
    )
    row = cur.fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="case not found")

    return dict(row)


def _response_action_id(case_id: str, playbook_id: str, requested_by: str) -> str:
    return _stable_id("ACT", case_id, playbook_id, requested_by, _now_iso())


def _approval_id(action_id: str, decision: str, approver: str) -> str:
    return _stable_id("APR", action_id, decision, approver, _now_iso())


def _governance_id(action_id: str, control: str, decision: str, actor: str) -> str:
    return _stable_id("GOV", action_id, control, decision, actor, _now_iso())


def _response_action_doc(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": PHASE7_RESPONSE_SCHEMA_VERSION,
        "action_id": row["action_id"],
        "case_id": row["case_id"],
        "playbook_id": row["playbook_id"],
        "action_type": row["action_type"],
        "title": row["title"],
        "description": row.get("description"),
        "status": row["status"],
        "requested_by": row["requested_by"],
        "approved_by": row.get("approved_by"),
        "approval_status": row.get("approval_status"),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
        "executed_at": row.get("executed_at"),
    }


def _index_response_action(row: dict[str, Any]) -> None:
    doc = _response_action_doc(row)
    response = requests.put(
        f"{OPENSEARCH_URL}/{ACTION_INDEX}/_doc/{doc['action_id']}",
        json=_json_safe(doc),
        timeout=10,
    )
    response.raise_for_status()


def _index_response_approval(row: dict[str, Any]) -> None:
    doc = {
        "schema_version": PHASE7_APPROVAL_SCHEMA_VERSION,
        **row,
    }
    response = requests.put(
        f"{OPENSEARCH_URL}/{APPROVAL_INDEX}/_doc/{doc['approval_id']}",
        json=_json_safe(doc),
        timeout=10,
    )
    response.raise_for_status()


def _index_response_governance(row: dict[str, Any]) -> None:
    doc = {
        "schema_version": PHASE7_GOVERNANCE_SCHEMA_VERSION,
        **row,
    }
    response = requests.put(
        f"{OPENSEARCH_URL}/{GOVERNANCE_INDEX}/_doc/{doc['governance_id']}",
        json=_json_safe(doc),
        timeout=10,
    )
    response.raise_for_status()


def _write_response_audit(
    *,
    action: str,
    action_id: str,
    case_id: str,
    actor: str,
    details: dict[str, Any],
) -> None:
    audit_id = _stable_id("AUD", "response", action, action_id, actor, _now_iso())
    event = {
        "schema_version": PHASE7_RESPONSE_AUDIT_SCHEMA_VERSION,
        "@timestamp": _now_iso(),
        "audit_id": audit_id,
        "phase": "phase07",
        "service": {"name": "dashboard-api"},
        "action": action,
        "actor": actor,
        "target_type": "response_action",
        "target_id": action_id,
        "case_id": case_id,
        "details": _json_safe(details),
    }

    response = requests.put(
        f"{OPENSEARCH_URL}/{AUDIT_INDEX}/_doc/{audit_id}",
        json=event,
        timeout=10,
    )
    response.raise_for_status()


def _write_governance_record(
    *,
    action_id: str,
    case_id: str,
    control: str,
    decision: str,
    actor: str,
    details: dict[str, Any],
) -> dict[str, Any]:
    governance_id = _governance_id(action_id, control, decision, actor)

    with _pg_connect() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    insert into response_governance (
                        governance_id,
                        action_id,
                        case_id,
                        control,
                        decision,
                        actor,
                        details,
                        created_at
                    )
                    values (%s, %s, %s, %s, %s, %s, %s, now())
                    returning
                        governance_id,
                        action_id,
                        case_id,
                        control,
                        decision,
                        actor,
                        details,
                        created_at
                    """,
                    (
                        governance_id,
                        action_id,
                        case_id,
                        control,
                        decision,
                        actor,
                        _json_text(details),
                    ),
                )
                row = dict(cur.fetchone())

    _index_response_governance(row)
    return row


@app.get("/api/response/playbooks")
def list_response_playbooks() -> dict[str, Any]:
    return {
        "schema_version": "raqeeb.response.playbook_catalog.v1",
        "phase": "phase07",
        "service": "dashboard-api",
        "count": len(RESPONSE_PLAYBOOKS),
        "playbooks": list(RESPONSE_PLAYBOOKS.values()),
    }


@app.post("/api/cases/{case_id}/response-actions")
def create_response_action(case_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    _ensure_phase7_response_tables()

    playbook_id = str(payload.get("playbook_id", "")).strip() or "PBK-CONTAIN-HOST-SIM"
    requested_by = str(payload.get("requested_by", "")).strip() or "l2-analyst-01"
    title = str(payload.get("title", "")).strip()
    description = str(payload.get("description", "")).strip()

    playbook = RESPONSE_PLAYBOOKS.get(playbook_id)
    if not playbook:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "invalid_playbook_id",
                "allowed_playbooks": sorted(RESPONSE_PLAYBOOKS.keys()),
            },
        )

    if not title:
        title = f"{playbook['name']} for {case_id}"

    action_id = _response_action_id(case_id, playbook_id, requested_by)
    initial_status = "pending_approval" if playbook["approval_required"] else "approved"
    approval_status = "pending" if playbook["approval_required"] else "not_required"

    with _pg_connect() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                case_row = _require_case_exists(cur, case_id)

                cur.execute(
                    """
                    insert into response_actions (
                        action_id,
                        case_id,
                        playbook_id,
                        action_type,
                        title,
                        description,
                        status,
                        requested_by,
                        approved_by,
                        approval_status,
                        created_at,
                        updated_at,
                        executed_at
                    )
                    values (%s, %s, %s, %s, %s, %s, %s, %s, null, %s, now(), now(), null)
                    returning
                        action_id,
                        case_id,
                        playbook_id,
                        action_type,
                        title,
                        description,
                        status,
                        requested_by,
                        approved_by,
                        approval_status,
                        created_at,
                        updated_at,
                        executed_at
                    """,
                    (
                        action_id,
                        case_id,
                        playbook_id,
                        playbook["action_type"],
                        title,
                        description,
                        initial_status,
                        requested_by,
                        approval_status,
                    ),
                )
                action_row = dict(cur.fetchone())

    _index_response_action(action_row)

    governance = _write_governance_record(
        action_id=action_id,
        case_id=case_id,
        control="human_approval_required",
        decision="pending" if playbook["approval_required"] else "not_required",
        actor=requested_by,
        details={
            "playbook": playbook,
            "case": case_row,
            "policy": "No destructive response is executed without explicit human approval.",
        },
    )

    _write_response_audit(
        action="create_response_action",
        action_id=action_id,
        case_id=case_id,
        actor=requested_by,
        details={
            "action": action_row,
            "playbook": playbook,
            "governance_id": governance["governance_id"],
        },
    )

    return {
        "schema_version": PHASE7_RESPONSE_SCHEMA_VERSION,
        "phase": "phase07",
        "service": "dashboard-api",
        "operation": "create_response_action",
        "action": action_row,
        "playbook": playbook,
        "governance": governance,
    }


@app.get("/api/response/actions")
def list_response_actions(limit: int = 25) -> dict[str, Any]:
    _ensure_phase7_response_tables()
    safe_limit = max(1, min(int(limit), 100))

    with _pg_connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                select
                    a.action_id,
                    a.case_id,
                    a.playbook_id,
                    a.action_type,
                    a.title,
                    a.description,
                    a.status,
                    a.requested_by,
                    a.approved_by,
                    a.approval_status,
                    a.created_at,
                    a.updated_at,
                    a.executed_at,
                    c.title as case_title,
                    c.priority as case_priority
                from response_actions a
                left join case_workflow_state c on c.case_id = a.case_id
                order by a.updated_at desc
                limit %s
                """,
                (safe_limit,),
            )
            rows = [dict(row) for row in cur.fetchall()]

    return {
        "schema_version": "raqeeb.response.action_list.v1",
        "phase": "phase07",
        "service": "dashboard-api",
        "count": len(rows),
        "actions": rows,
    }


@app.get("/api/response/actions/{action_id}")
def response_action_detail(action_id: str) -> dict[str, Any]:
    _ensure_phase7_response_tables()

    with _pg_connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                select
                    action_id,
                    case_id,
                    playbook_id,
                    action_type,
                    title,
                    description,
                    status,
                    requested_by,
                    approved_by,
                    approval_status,
                    created_at,
                    updated_at,
                    executed_at
                from response_actions
                where action_id = %s
                """,
                (action_id,),
            )
            action_row = cur.fetchone()

            if not action_row:
                raise HTTPException(status_code=404, detail="response action not found")

            cur.execute(
                """
                select
                    approval_id,
                    action_id,
                    case_id,
                    decision,
                    approver,
                    reason,
                    decided_at
                from response_approvals
                where action_id = %s
                order by decided_at desc
                """,
                (action_id,),
            )
            approvals = cur.fetchall()

            cur.execute(
                """
                select
                    governance_id,
                    action_id,
                    case_id,
                    control,
                    decision,
                    actor,
                    details,
                    created_at
                from response_governance
                where action_id = %s
                order by created_at desc
                """,
                (action_id,),
            )
            governance = cur.fetchall()

    action = dict(action_row)

    return {
        "schema_version": PHASE7_RESPONSE_SCHEMA_VERSION,
        "phase": "phase07",
        "service": "dashboard-api",
        "action": action,
        "playbook": RESPONSE_PLAYBOOKS.get(action["playbook_id"]),
        "approvals": approvals,
        "governance": governance,
    }


def _decide_response_action(action_id: str, payload: dict[str, Any], decision: str) -> dict[str, Any]:
    _ensure_phase7_response_tables()

    approver = str(payload.get("approver", "")).strip() or "soc-lead-01"
    reason = str(payload.get("reason", "")).strip()

    if decision not in RESPONSE_APPROVAL_DECISIONS:
        raise HTTPException(status_code=400, detail="invalid approval decision")

    with _pg_connect() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    select
                        action_id,
                        case_id,
                        playbook_id,
                        action_type,
                        title,
                        description,
                        status,
                        requested_by,
                        approved_by,
                        approval_status,
                        created_at,
                        updated_at,
                        executed_at
                    from response_actions
                    where action_id = %s
                    for update
                    """,
                    (action_id,),
                )
                previous = cur.fetchone()

                if not previous:
                    raise HTTPException(status_code=404, detail="response action not found")

                previous_row = dict(previous)

                if previous_row["status"] in {"executed_simulated", "cancelled"}:
                    raise HTTPException(
                        status_code=409,
                        detail=f"cannot decide action in status {previous_row['status']}",
                    )

                approval_id = _approval_id(action_id, decision, approver)
                new_status = "approved" if decision == "approved" else "rejected"

                cur.execute(
                    """
                    insert into response_approvals (
                        approval_id,
                        action_id,
                        case_id,
                        decision,
                        approver,
                        reason,
                        decided_at
                    )
                    values (%s, %s, %s, %s, %s, %s, now())
                    returning
                        approval_id,
                        action_id,
                        case_id,
                        decision,
                        approver,
                        reason,
                        decided_at
                    """,
                    (
                        approval_id,
                        action_id,
                        previous_row["case_id"],
                        decision,
                        approver,
                        reason,
                    ),
                )
                approval_row = dict(cur.fetchone())

                cur.execute(
                    """
                    update response_actions
                    set status = %s,
                        approved_by = %s,
                        approval_status = %s,
                        updated_at = now()
                    where action_id = %s
                    returning
                        action_id,
                        case_id,
                        playbook_id,
                        action_type,
                        title,
                        description,
                        status,
                        requested_by,
                        approved_by,
                        approval_status,
                        created_at,
                        updated_at,
                        executed_at
                    """,
                    (
                        new_status,
                        approver,
                        decision,
                        action_id,
                    ),
                )
                current_row = dict(cur.fetchone())

    _index_response_approval(approval_row)
    _index_response_action(current_row)

    governance = _write_governance_record(
        action_id=action_id,
        case_id=current_row["case_id"],
        control="human_approval_decision",
        decision=decision,
        actor=approver,
        details={
            "reason": reason,
            "previous": previous_row,
            "current": current_row,
            "approval_id": approval_row["approval_id"],
        },
    )

    _write_response_audit(
        action=f"{decision}_response_action",
        action_id=action_id,
        case_id=current_row["case_id"],
        actor=approver,
        details={
            "approval": approval_row,
            "previous": previous_row,
            "current": current_row,
            "governance_id": governance["governance_id"],
        },
    )

    return {
        "schema_version": PHASE7_APPROVAL_SCHEMA_VERSION,
        "phase": "phase07",
        "service": "dashboard-api",
        "operation": f"{decision}_response_action",
        "action": current_row,
        "approval": approval_row,
        "governance": governance,
    }


@app.post("/api/response/actions/{action_id}/approve")
def approve_response_action(action_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    return _decide_response_action(action_id, payload, "approved")


@app.post("/api/response/actions/{action_id}/reject")
def reject_response_action(action_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    return _decide_response_action(action_id, payload, "rejected")


@app.post("/api/response/actions/{action_id}/execute")
def execute_response_action(action_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    _ensure_phase7_response_tables()

    actor = str(payload.get("actor", "")).strip() or "soc-lead-01"
    execution_mode = str(payload.get("execution_mode", "")).strip() or "simulated"

    if execution_mode != "simulated":
        raise HTTPException(
            status_code=400,
            detail={
                "error": "unsupported_execution_mode",
                "allowed_execution_mode": "simulated",
                "policy": "Phase 7 forbids destructive or real containment execution.",
            },
        )

    with _pg_connect() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    select
                        action_id,
                        case_id,
                        playbook_id,
                        action_type,
                        title,
                        description,
                        status,
                        requested_by,
                        approved_by,
                        approval_status,
                        created_at,
                        updated_at,
                        executed_at
                    from response_actions
                    where action_id = %s
                    for update
                    """,
                    (action_id,),
                )
                previous = cur.fetchone()

                if not previous:
                    raise HTTPException(status_code=404, detail="response action not found")

                previous_row = dict(previous)

                if previous_row["status"] != "approved":
                    raise HTTPException(
                        status_code=409,
                        detail={
                            "error": "action_not_approved",
                            "current_status": previous_row["status"],
                            "required_status": "approved",
                        },
                    )

                cur.execute(
                    """
                    update response_actions
                    set status = 'executed_simulated',
                        updated_at = now(),
                        executed_at = now()
                    where action_id = %s
                    returning
                        action_id,
                        case_id,
                        playbook_id,
                        action_type,
                        title,
                        description,
                        status,
                        requested_by,
                        approved_by,
                        approval_status,
                        created_at,
                        updated_at,
                        executed_at
                    """,
                    (action_id,),
                )
                current_row = dict(cur.fetchone())

    simulated_result = {
        "execution_mode": "simulated",
        "result": "success",
        "safety_control": "No real endpoint, firewall, identity, or network control was modified.",
        "action_type": current_row["action_type"],
    }

    _index_response_action(current_row)

    governance = _write_governance_record(
        action_id=action_id,
        case_id=current_row["case_id"],
        control="simulated_execution_only",
        decision="executed_simulated",
        actor=actor,
        details={
            "previous": previous_row,
            "current": current_row,
            "simulated_result": simulated_result,
        },
    )

    _write_response_audit(
        action="execute_response_action_simulated",
        action_id=action_id,
        case_id=current_row["case_id"],
        actor=actor,
        details={
            "previous": previous_row,
            "current": current_row,
            "simulated_result": simulated_result,
            "governance_id": governance["governance_id"],
        },
    )

    return {
        "schema_version": PHASE7_RESPONSE_SCHEMA_VERSION,
        "phase": "phase07",
        "service": "dashboard-api",
        "operation": "execute_response_action_simulated",
        "action": current_row,
        "simulated_result": simulated_result,
        "governance": governance,
    }


# ---------------------------------------------------------------------------
# Phase 8: Compliance, audit evidence, and lifecycle/storage snapshots
# Scope: evidence-backed compliance readiness and storage lifecycle estimates.
# Exclusion: no PDF/Word report builder in this phase.
# ---------------------------------------------------------------------------

PHASE8_COMPLIANCE_SCHEMA_VERSION = "raqeeb.compliance.evaluation.v1"
PHASE8_COMPLIANCE_CONTROL_SCHEMA_VERSION = "raqeeb.compliance.controls.v1"
PHASE8_LIFECYCLE_SCHEMA_VERSION = "raqeeb.lifecycle.snapshot.v1"
PHASE8_AUDIT_SCHEMA_VERSION = "raqeeb.audit.compliance_lifecycle_event.v1"

COMPLIANCE_INDEX = os.getenv("COMPLIANCE_INDEX", "sec-compliance-000001")
LIFECYCLE_INDEX = os.getenv("LIFECYCLE_INDEX", "sec-lifecycle-000001")

COMPLIANCE_CONTROLS = [
    {
        "control_id": "RXDR-COMP-001",
        "name": "Audit Trail Integrity",
        "domain": "auditability",
        "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"],
        "evidence_sources": ["sec-audit-000001"],
        "description": "Validates that workflow, case, evidence, approval, and response actions produce audit evidence.",
    },
    {
        "control_id": "RXDR-COMP-002",
        "name": "Case and Evidence Preservation",
        "domain": "incident_evidence",
        "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"],
        "evidence_sources": ["case_workflow_state", "case_evidence", "sec-evidence-000001"],
        "description": "Validates that investigations preserve linked alerts, evidence metadata, and analyst notes.",
    },
    {
        "control_id": "RXDR-COMP-003",
        "name": "Governed Response Approval",
        "domain": "response_governance",
        "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"],
        "evidence_sources": ["response_actions", "response_approvals", "response_governance"],
        "description": "Validates that simulated response actions require approval and governance records.",
    },
    {
        "control_id": "RXDR-COMP-004",
        "name": "Lifecycle Evidence Readiness",
        "domain": "log_lifecycle",
        "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"],
        "evidence_sources": ["sec-compliance-000001", "sec-lifecycle-000001"],
        "description": "Validates that compliance and lifecycle snapshots can be persisted for later reporting.",
    },
    {
        "control_id": "RXDR-COMP-005",
        "name": "Storage Cost Awareness",
        "domain": "storage_optimization",
        "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"],
        "evidence_sources": ["OpenSearch index inventory"],
        "description": "Validates that index inventory and lifecycle estimates are available for retention planning.",
    },
]


def _ensure_phase8_tables() -> None:
    with _pg_connect() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    create table if not exists compliance_evaluations (
                      evaluation_id text primary key,
                      framework text not null,
                      scope text not null,
                      status text not null,
                      score numeric not null,
                      passed_controls integer not null,
                      partial_controls integer not null,
                      failed_controls integer not null,
                      results text not null,
                      created_by text not null,
                      created_at timestamptz not null default now()
                    )
                    """
                )

                cur.execute(
                    """
                    create table if not exists lifecycle_snapshots (
                      snapshot_id text primary key,
                      total_indices integer not null,
                      total_docs bigint not null,
                      total_store_bytes bigint not null,
                      hot_days integer not null,
                      warm_days integer not null,
                      cold_days integer not null,
                      estimated_monthly_growth_bytes bigint not null,
                      recommendations text not null,
                      created_by text not null,
                      created_at timestamptz not null default now()
                    )
                    """
                )


def _phase8_json_text(value: Any) -> str:
    import json as _json

    return _json.dumps(_json_safe(value), sort_keys=True)


def _phase8_json_loads(value: Any) -> Any:
    import json as _json

    if value is None:
        return None
    if isinstance(value, (dict, list)):
        return value
    return _json.loads(value)


def _phase8_id(prefix: str, *parts: Any) -> str:
    return _stable_id(prefix, *parts, _now_iso())


def _phase8_index_doc(index: str, doc_id: str, doc: dict[str, Any]) -> None:
    response = requests.put(
        f"{OPENSEARCH_URL}/{index}/_doc/{doc_id}",
        json=_json_safe(doc),
        timeout=10,
    )
    response.raise_for_status()


def _phase8_os_count(index: str) -> int:
    response = requests.get(f"{OPENSEARCH_URL}/{index}/_count", timeout=10)
    if response.status_code == 404:
        return 0
    response.raise_for_status()
    return int(response.json().get("count", 0))


def _phase8_to_int(value: Any) -> int:
    if value is None:
        return 0
    text = str(value).strip()
    if not text:
        return 0
    if text.isdigit():
        return int(text)
    digits = "".join(ch for ch in text if ch.isdigit())
    return int(digits or 0)


def _phase8_pg_counts() -> dict[str, int]:
    tables = [
        "case_workflow_state",
        "case_alerts",
        "case_evidence",
        "workflow_notes",
        "response_actions",
        "response_approvals",
        "response_governance",
        "compliance_evaluations",
        "lifecycle_snapshots",
    ]

    counts: dict[str, int] = {}

    with _pg_connect() as conn:
        with conn.cursor() as cur:
            for table in tables:
                cur.execute(f"select count(*) as count from {table}")
                counts[table] = int(cur.fetchone()["count"])

    return counts


def _phase8_index_inventory() -> list[dict[str, Any]]:
    response = requests.get(
        f"{OPENSEARCH_URL}/_cat/indices?format=json&bytes=b",
        timeout=10,
    )
    response.raise_for_status()

    rows = []
    for item in response.json():
        index_name = item.get("index", "")
        docs_count = _phase8_to_int(item.get("docs.count"))
        docs_deleted = _phase8_to_int(item.get("docs.deleted"))
        store_bytes = _phase8_to_int(item.get("store.size"))
        pri_store_bytes = _phase8_to_int(item.get("pri.store.size"))

        tier = "hot"
        if index_name.startswith("sec-archive") or index_name.endswith("-cold"):
            tier = "cold"
        elif index_name.endswith("-warm"):
            tier = "warm"

        rows.append(
            {
                "index": index_name,
                "health": item.get("health"),
                "status": item.get("status"),
                "docs_count": docs_count,
                "docs_deleted": docs_deleted,
                "store_bytes": store_bytes,
                "primary_store_bytes": pri_store_bytes,
                "tier": tier,
            }
        )

    rows.sort(key=lambda row: row["index"])
    return rows


def _phase8_write_audit(
    *,
    action: str,
    target_type: str,
    target_id: str,
    actor: str,
    details: dict[str, Any],
) -> None:
    audit_id = _stable_id("AUD", "phase08", action, target_id, actor, _now_iso())
    event = {
        "schema_version": PHASE8_AUDIT_SCHEMA_VERSION,
        "@timestamp": _now_iso(),
        "audit_id": audit_id,
        "phase": "phase08",
        "service": {"name": "dashboard-api"},
        "action": action,
        "actor": actor,
        "target_type": target_type,
        "target_id": target_id,
        "details": _json_safe(details),
    }

    _phase8_index_doc(AUDIT_INDEX, audit_id, event)


def _phase8_control_result(
    *,
    control_id: str,
    status: str,
    evidence: dict[str, Any],
    summary: str,
    remediation: str | None = None,
) -> dict[str, Any]:
    control = next(item for item in COMPLIANCE_CONTROLS if item["control_id"] == control_id)
    result = {
        **control,
        "status": status,
        "summary": summary,
        "evidence": evidence,
    }
    if remediation:
        result["remediation"] = remediation
    return result




def _phase8_service_name(doc: dict[str, Any]) -> str:
    service = doc.get("service", "dashboard-api")
    if isinstance(service, dict):
        return str(service.get("name") or "dashboard-api")
    return str(service or "dashboard-api")

def _phase8_flatten_compliance_doc(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": doc["schema_version"],
        "evaluation_id": doc["evaluation_id"],
        "phase": doc["phase"],
        "service_name": _phase8_service_name(doc),
        "framework": doc["framework"],
        "scope": doc["scope"],
        "status": doc["status"],
        "score": doc["score"],
        "passed_controls": doc["passed_controls"],
        "partial_controls": doc["partial_controls"],
        "failed_controls": doc["failed_controls"],
        "control_count": doc["control_count"],
        "results_json": _phase8_json_text(doc["results"]),
        "evidence_summary_json": _phase8_json_text(doc["evidence_summary"]),
        "created_by": doc["created_by"],
        "created_at": doc["created_at"],
    }


def _phase8_flatten_lifecycle_doc(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": doc["schema_version"],
        "snapshot_id": doc["snapshot_id"],
        "phase": doc["phase"],
        "service_name": _phase8_service_name(doc),
        "total_indices": doc["total_indices"],
        "total_docs": doc["total_docs"],
        "total_store_bytes": doc["total_store_bytes"],
        "estimated_monthly_growth_bytes": doc["estimated_monthly_growth_bytes"],
        "hot_days": doc["hot_days"],
        "warm_days": doc["warm_days"],
        "cold_days": doc["cold_days"],
        "indices_json": _phase8_json_text(doc["indices"]),
        "recommendations_json": _phase8_json_text(doc["recommendations"]),
        "created_by": doc["created_by"],
        "created_at": doc["created_at"],
    }


def _phase8_evaluate_controls() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    _ensure_phase8_tables()

    pg_counts = _phase8_pg_counts()
    os_counts = {
        "sec-audit-000001": _phase8_os_count(AUDIT_INDEX),
        "sec-evidence-000001": _phase8_os_count(EVIDENCE_INDEX),
        "sec-actions-000001": _phase8_os_count(ACTION_INDEX),
        "sec-approvals-000001": _phase8_os_count(APPROVAL_INDEX),
        "sec-governance-000001": _phase8_os_count(GOVERNANCE_INDEX),
        "sec-compliance-000001": _phase8_os_count(COMPLIANCE_INDEX),
        "sec-lifecycle-000001": _phase8_os_count(LIFECYCLE_INDEX),
    }

    indices = _phase8_index_inventory()
    index_names = {item["index"] for item in indices}

    results = []

    audit_ready = os_counts["sec-audit-000001"] >= 7
    results.append(
        _phase8_control_result(
            control_id="RXDR-COMP-001",
            status="passed" if audit_ready else "failed",
            summary="Audit index contains Phase 6 and Phase 7 workflow, case, evidence, and response events.",
            evidence={"opensearch_counts": {"sec-audit-000001": os_counts["sec-audit-000001"]}},
            remediation=None if audit_ready else "Generate workflow, case, evidence, and response audit events before compliance evaluation.",
        )
    )

    evidence_ready = (
        pg_counts["case_workflow_state"] >= 1
        and pg_counts["case_evidence"] >= 1
        and pg_counts["workflow_notes"] >= 1
        and os_counts["sec-evidence-000001"] >= 1
    )
    results.append(
        _phase8_control_result(
            control_id="RXDR-COMP-002",
            status="passed" if evidence_ready else "failed",
            summary="Case and evidence records are available in PostgreSQL and OpenSearch.",
            evidence={
                "postgres_counts": {
                    "case_workflow_state": pg_counts["case_workflow_state"],
                    "case_evidence": pg_counts["case_evidence"],
                    "workflow_notes": pg_counts["workflow_notes"],
                },
                "opensearch_counts": {"sec-evidence-000001": os_counts["sec-evidence-000001"]},
            },
            remediation=None if evidence_ready else "Create at least one case with linked evidence and analyst note.",
        )
    )

    response_ready = (
        pg_counts["response_actions"] >= 1
        and pg_counts["response_approvals"] >= 1
        and pg_counts["response_governance"] >= 3
        and os_counts["sec-actions-000001"] >= 1
        and os_counts["sec-approvals-000001"] >= 1
        and os_counts["sec-governance-000001"] >= 3
    )
    results.append(
        _phase8_control_result(
            control_id="RXDR-COMP-003",
            status="passed" if response_ready else "failed",
            summary="Governed response action, approval, and simulated execution evidence are present.",
            evidence={
                "postgres_counts": {
                    "response_actions": pg_counts["response_actions"],
                    "response_approvals": pg_counts["response_approvals"],
                    "response_governance": pg_counts["response_governance"],
                },
                "opensearch_counts": {
                    "sec-actions-000001": os_counts["sec-actions-000001"],
                    "sec-approvals-000001": os_counts["sec-approvals-000001"],
                    "sec-governance-000001": os_counts["sec-governance-000001"],
                },
            },
            remediation=None if response_ready else "Complete governed response approval and simulated execution before compliance evaluation.",
        )
    )

    lifecycle_ready = {"sec-compliance-000001", "sec-lifecycle-000001"}.issubset(index_names)
    results.append(
        _phase8_control_result(
            control_id="RXDR-COMP-004",
            status="passed" if lifecycle_ready else "failed",
            summary="Compliance and lifecycle indices are available for persistent snapshots.",
            evidence={
                "required_indices": ["sec-compliance-000001", "sec-lifecycle-000001"],
                "present": sorted(index_names),
            },
            remediation=None if lifecycle_ready else "Create sec-compliance-000001 and sec-lifecycle-000001 before Phase 8 closure.",
        )
    )

    total_store_bytes = sum(item["store_bytes"] for item in indices)
    storage_ready = len(indices) >= 1 and total_store_bytes >= 0
    results.append(
        _phase8_control_result(
            control_id="RXDR-COMP-005",
            status="passed" if storage_ready else "failed",
            summary="OpenSearch index inventory is available for lifecycle and cost estimation.",
            evidence={
                "index_count": len(indices),
                "total_store_bytes": total_store_bytes,
            },
            remediation=None if storage_ready else "OpenSearch index inventory could not be collected.",
        )
    )

    evidence_summary = {
        "postgres_counts": pg_counts,
        "opensearch_counts": os_counts,
        "index_count": len(indices),
        "total_store_bytes": total_store_bytes,
    }

    return results, evidence_summary


@app.get("/api/compliance/controls")
def compliance_controls() -> dict[str, Any]:
    return {
        "schema_version": PHASE8_COMPLIANCE_CONTROL_SCHEMA_VERSION,
        "phase": "phase08",
        "service": "dashboard-api",
        "count": len(COMPLIANCE_CONTROLS),
        "controls": COMPLIANCE_CONTROLS,
    }


@app.post("/api/compliance/evaluate")
def evaluate_compliance(payload: dict[str, Any]) -> dict[str, Any]:
    _ensure_phase8_tables()

    framework = str(payload.get("framework", "")).strip() or "Raqeeb baseline"
    scope = str(payload.get("scope", "")).strip() or "phase08-compliance-lifecycle"
    created_by = str(payload.get("created_by", "")).strip() or "soc-lead-01"

    results, evidence_summary = _phase8_evaluate_controls()

    passed = sum(1 for item in results if item["status"] == "passed")
    partial = sum(1 for item in results if item["status"] == "partial")
    failed = sum(1 for item in results if item["status"] == "failed")

    score = int(round(((passed * 100) + (partial * 50)) / max(len(results), 1)))
    status = "ready" if score >= 85 else "ready_with_gaps" if score >= 60 else "not_ready"

    evaluation_id = _phase8_id("CMP", framework, scope, created_by)

    doc = {
        "schema_version": PHASE8_COMPLIANCE_SCHEMA_VERSION,
        "evaluation_id": evaluation_id,
        "phase": "phase08",
        "service": "dashboard-api",
        "framework": framework,
        "scope": scope,
        "status": status,
        "score": score,
        "passed_controls": passed,
        "partial_controls": partial,
        "failed_controls": failed,
        "control_count": len(results),
        "results": results,
        "evidence_summary": evidence_summary,
        "created_by": created_by,
        "created_at": _now_iso(),
    }

    with _pg_connect() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    insert into compliance_evaluations (
                        evaluation_id,
                        framework,
                        scope,
                        status,
                        score,
                        passed_controls,
                        partial_controls,
                        failed_controls,
                        results,
                        created_by,
                        created_at
                    )
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
                    returning created_at
                    """,
                    (
                        evaluation_id,
                        framework,
                        scope,
                        status,
                        score,
                        passed,
                        partial,
                        failed,
                        _phase8_json_text(results),
                        created_by,
                    ),
                )
                created_at = cur.fetchone()["created_at"]

    doc["created_at"] = created_at
    _phase8_index_doc(COMPLIANCE_INDEX, evaluation_id, _phase8_flatten_compliance_doc(doc))

    _phase8_write_audit(
        action="evaluate_compliance",
        target_type="compliance_evaluation",
        target_id=evaluation_id,
        actor=created_by,
        details={
            "framework": framework,
            "scope": scope,
            "status": status,
            "score": score,
            "passed_controls": passed,
            "partial_controls": partial,
            "failed_controls": failed,
        },
    )

    return doc


@app.get("/api/compliance/summary")
def compliance_summary(limit: int = 10) -> dict[str, Any]:
    _ensure_phase8_tables()
    safe_limit = max(1, min(int(limit), 50))

    with _pg_connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                select
                    evaluation_id,
                    framework,
                    scope,
                    status,
                    score,
                    passed_controls,
                    partial_controls,
                    failed_controls,
                    results,
                    created_by,
                    created_at
                from compliance_evaluations
                order by created_at desc
                limit %s
                """,
                (safe_limit,),
            )
            rows = [dict(row) for row in cur.fetchall()]

    evaluations = []
    for row in rows:
        row["results"] = _phase8_json_loads(row["results"])
        evaluations.append(row)

    return {
        "schema_version": "raqeeb.compliance.summary.v1",
        "phase": "phase08",
        "service": "dashboard-api",
        "count": len(evaluations),
        "evaluations": evaluations,
    }


@app.get("/api/lifecycle/indices")
def lifecycle_indices() -> dict[str, Any]:
    indices = _phase8_index_inventory()
    total_store_bytes = sum(item["store_bytes"] for item in indices)
    total_docs = sum(item["docs_count"] for item in indices)

    return {
        "schema_version": "raqeeb.lifecycle.indices.v1",
        "phase": "phase08",
        "service": "dashboard-api",
        "count": len(indices),
        "total_docs": total_docs,
        "total_store_bytes": total_store_bytes,
        "indices": indices,
    }


@app.post("/api/lifecycle/snapshot")
def lifecycle_snapshot(payload: dict[str, Any]) -> dict[str, Any]:
    _ensure_phase8_tables()

    created_by = str(payload.get("created_by", "")).strip() or "soc-lead-01"
    hot_days = int(payload.get("hot_days", 30))
    warm_days = int(payload.get("warm_days", 180))
    cold_days = int(payload.get("cold_days", 365))

    indices = _phase8_index_inventory()
    total_indices = len(indices)
    total_docs = sum(item["docs_count"] for item in indices)
    total_store_bytes = sum(item["store_bytes"] for item in indices)

    estimated_monthly_growth_bytes = max(total_store_bytes, 1) * 30

    recommendations = {
        "hot_tier": {
            "days": hot_days,
            "purpose": "Recent search, dashboards, SOC triage, and active investigations.",
        },
        "warm_tier": {
            "days": warm_days,
            "purpose": "Lower-cost searchable evidence and compliance lookback.",
        },
        "cold_tier": {
            "days": cold_days,
            "purpose": "Long-term retention evidence with reduced query expectations.",
        },
        "cost_controls": [
            "Move verbose logs from hot to warm after active investigation period.",
            "Retain audit, case, evidence, response, compliance, and lifecycle indices longer than noisy telemetry.",
            "Use lifecycle snapshots to compare growth before expanding retention.",
        ],
    }

    snapshot_id = _phase8_id("LFC", created_by, total_indices, total_docs, total_store_bytes)

    doc = {
        "schema_version": PHASE8_LIFECYCLE_SCHEMA_VERSION,
        "snapshot_id": snapshot_id,
        "phase": "phase08",
        "service": "dashboard-api",
        "total_indices": total_indices,
        "total_docs": total_docs,
        "total_store_bytes": total_store_bytes,
        "estimated_monthly_growth_bytes": estimated_monthly_growth_bytes,
        "hot_days": hot_days,
        "warm_days": warm_days,
        "cold_days": cold_days,
        "indices": indices,
        "recommendations": recommendations,
        "created_by": created_by,
        "created_at": _now_iso(),
    }

    with _pg_connect() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    insert into lifecycle_snapshots (
                        snapshot_id,
                        total_indices,
                        total_docs,
                        total_store_bytes,
                        hot_days,
                        warm_days,
                        cold_days,
                        estimated_monthly_growth_bytes,
                        recommendations,
                        created_by,
                        created_at
                    )
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
                    returning created_at
                    """,
                    (
                        snapshot_id,
                        total_indices,
                        total_docs,
                        total_store_bytes,
                        hot_days,
                        warm_days,
                        cold_days,
                        estimated_monthly_growth_bytes,
                        _phase8_json_text(recommendations),
                        created_by,
                    ),
                )
                created_at = cur.fetchone()["created_at"]

    doc["created_at"] = created_at
    _phase8_index_doc(LIFECYCLE_INDEX, snapshot_id, _phase8_flatten_lifecycle_doc(doc))

    _phase8_write_audit(
        action="create_lifecycle_snapshot",
        target_type="lifecycle_snapshot",
        target_id=snapshot_id,
        actor=created_by,
        details={
            "total_indices": total_indices,
            "total_docs": total_docs,
            "total_store_bytes": total_store_bytes,
            "hot_days": hot_days,
            "warm_days": warm_days,
            "cold_days": cold_days,
        },
    )

    return doc


@app.get("/api/lifecycle/summary")
def lifecycle_summary(limit: int = 10) -> dict[str, Any]:
    _ensure_phase8_tables()
    safe_limit = max(1, min(int(limit), 50))

    with _pg_connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                select
                    snapshot_id,
                    total_indices,
                    total_docs,
                    total_store_bytes,
                    hot_days,
                    warm_days,
                    cold_days,
                    estimated_monthly_growth_bytes,
                    recommendations,
                    created_by,
                    created_at
                from lifecycle_snapshots
                order by created_at desc
                limit %s
                """,
                (safe_limit,),
            )
            rows = [dict(row) for row in cur.fetchall()]

    snapshots = []
    for row in rows:
        row["recommendations"] = _phase8_json_loads(row["recommendations"])
        snapshots.append(row)

    return {
        "schema_version": "raqeeb.lifecycle.summary.v1",
        "phase": "phase08",
        "service": "dashboard-api",
        "count": len(snapshots),
        "snapshots": snapshots,
    }


# ---------------------------------------------------------------------------
# Phase 10: Demo simulator, reset, replay, and pipeline status API
# Scope: backend-backed demo control for repeatable SOC/XDR demo execution.
# ---------------------------------------------------------------------------

PHASE10_DEMO_STATUS_SCHEMA_VERSION = "raqeeb.demo.status.v1"
PHASE10_DEMO_RESET_SCHEMA_VERSION = "raqeeb.demo.reset.v1"
PHASE10_DEMO_RUN_SCHEMA_VERSION = "raqeeb.demo.run.v1"
PHASE10_PIPELINE_STATUS_SCHEMA_VERSION = "raqeeb.system.pipeline_status.v1"

ENDPOINT_SIMULATOR_URL = os.getenv("ENDPOINT_SIMULATOR_URL", "http://endpoint-simulator:8096").rstrip("/")
RAW_ENDPOINT_TOPIC = os.getenv("RAW_ENDPOINT_TOPIC", "raw.endpoint")

PHASE10_DEMO_INDICES = [
    "sec-events-000001",
    "sec-alerts-000001",
    "sec-detections-000001",
    "sec-risk-000001",
    "sec-ml-000001",
    "sec-xai-000001",
    "sec-ti-matches-000001",
    "sec-dlq-000001",
]


def _phase10_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _phase10_http_json(name: str, url: str, method: str = "GET", payload: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        if method == "POST":
            response = requests.post(url, json=payload or {}, timeout=10)
        else:
            response = requests.get(url, timeout=5)

        if not response.ok:
            return {
                "name": name,
                "status": "degraded",
                "detail": f"http_{response.status_code}",
                "url": url,
            }

        data = response.json()
        return {
            "name": name,
            "status": "healthy",
            "detail": "ok",
            "url": url,
            "data": data,
        }
    except Exception as exc:
        return {
            "name": name,
            "status": "unhealthy",
            "detail": str(exc),
            "url": url,
        }


def _phase10_opensearch_count(index_name: str) -> int:
    opensearch_url = os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
    try:
        response = requests.get(f"{opensearch_url}/{index_name}/_count", timeout=5)
        if not response.ok:
            return 0
        return int(response.json().get("count", 0))
    except Exception:
        return 0


def _phase10_delete_demo_docs(demo_run_id: str) -> list[dict[str, Any]]:
    opensearch_url = os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
    query = {
        "conflicts": "proceed",
        "query": {
            "bool": {
                "should": [
                    {"term": {"demo_run_id.keyword": demo_run_id}},
                    {"term": {"demo_run_id": demo_run_id}},
                ],
                "minimum_should_match": 1,
            }
        },
    }

    results: list[dict[str, Any]] = []

    for index_name in PHASE10_DEMO_INDICES:
        try:
            response = requests.post(
                f"{opensearch_url}/{index_name}/_delete_by_query?refresh=true",
                json=query,
                timeout=20,
            )
            if response.ok:
                body = response.json()
                results.append({
                    "index": index_name,
                    "status": "ok",
                    "deleted": int(body.get("deleted", 0)),
                })
            else:
                results.append({
                    "index": index_name,
                    "status": "degraded",
                    "detail": f"http_{response.status_code}",
                    "deleted": 0,
                })
        except Exception as exc:
            results.append({
                "index": index_name,
                "status": "unhealthy",
                "detail": str(exc),
                "deleted": 0,
            })

    return results


@app.get("/api/system/pipeline/status")
def phase10_pipeline_status() -> dict[str, Any]:
    endpoint_health = _phase10_http_json("endpoint-simulator", f"{ENDPOINT_SIMULATOR_URL}/health")
    endpoint_scenarios = _phase10_http_json("endpoint-simulator-scenarios", f"{ENDPOINT_SIMULATOR_URL}/scenarios")

    service_checks = [
        ok("dashboard-api"),
        kafka_check(),
        postgres_check(),
        http_check("opensearch", os.getenv("OPENSEARCH_URL", "http://opensearch:9200")),
        endpoint_health,
        endpoint_scenarios,
    ]

    index_counts = {
        index_name: _phase10_opensearch_count(index_name)
        for index_name in PHASE10_DEMO_INDICES
    }

    unhealthy = [item for item in service_checks if item.get("status") != "healthy"]
    status = "healthy" if not unhealthy else "degraded"

    return {
        "schema_version": PHASE10_PIPELINE_STATUS_SCHEMA_VERSION,
        "phase": "phase10",
        "status": status,
        "timestamp": _phase10_now(),
        "raw_endpoint_topic": RAW_ENDPOINT_TOPIC,
        "services": service_checks,
        "indices": index_counts,
    }


@app.get("/api/demo/status")
def phase10_demo_status() -> dict[str, Any]:
    endpoint_health = _phase10_http_json("endpoint-simulator", f"{ENDPOINT_SIMULATOR_URL}/health")
    scenarios = _phase10_http_json("endpoint-simulator-scenarios", f"{ENDPOINT_SIMULATOR_URL}/scenarios")
    pipeline = phase10_pipeline_status()

    scenario_data = scenarios.get("data", {})
    scenario_count = int(scenario_data.get("count", 0)) if isinstance(scenario_data, dict) else 0

    status = "ready" if endpoint_health.get("status") == "healthy" and pipeline.get("status") in {"healthy", "degraded"} else "not_ready"

    return {
        "schema_version": PHASE10_DEMO_STATUS_SCHEMA_VERSION,
        "phase": "phase10",
        "status": status,
        "timestamp": _phase10_now(),
        "endpoint_simulator_url": ENDPOINT_SIMULATOR_URL,
        "raw_endpoint_topic": RAW_ENDPOINT_TOPIC,
        "scenario_count": scenario_count,
        "endpoint_simulator": endpoint_health,
        "scenarios": scenario_data.get("scenarios", []) if isinstance(scenario_data, dict) else [],
        "pipeline_status": pipeline,
    }


@app.post("/api/demo/reset")
def phase10_demo_reset(payload: dict[str, Any]) -> dict[str, Any]:
    demo_run_id = str(payload.get("demo_run_id", "")).strip()

    if not demo_run_id:
        raise HTTPException(status_code=400, detail="demo_run_id is required")

    results = _phase10_delete_demo_docs(demo_run_id)
    deleted_total = sum(int(item.get("deleted", 0)) for item in results)

    return {
        "schema_version": PHASE10_DEMO_RESET_SCHEMA_VERSION,
        "phase": "phase10",
        "status": "completed",
        "timestamp": _phase10_now(),
        "demo_run_id": demo_run_id,
        "deleted_total": deleted_total,
        "results": results,
    }


@app.post("/api/demo/run-scenario")
def phase10_demo_run_scenario(payload: dict[str, Any]) -> dict[str, Any]:
    scenario_id = str(payload.get("scenario_id", "")).strip()
    demo_run_id = str(payload.get("demo_run_id", "")).strip() or f"demo-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"

    if not scenario_id:
        raise HTTPException(status_code=400, detail="scenario_id is required")

    try:
        response = requests.post(
            f"{ENDPOINT_SIMULATOR_URL}/scenarios/{scenario_id}/emit",
            params={"demo_run_id": demo_run_id},
            timeout=20,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    if not response.ok:
        raise HTTPException(status_code=response.status_code, detail=response.text)

    simulator_result = response.json()

    return {
        "schema_version": PHASE10_DEMO_RUN_SCHEMA_VERSION,
        "phase": "phase10",
        "action": "run_scenario",
        "status": "completed",
        "timestamp": _phase10_now(),
        "demo_run_id": demo_run_id,
        "scenario_id": scenario_id,
        "simulator_result": simulator_result,
    }


@app.post("/api/demo/run-full")
def phase10_demo_run_full(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = payload or {}
    demo_run_id = str(payload.get("demo_run_id", "")).strip() or f"demo-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    scenario_ids = payload.get("scenario_ids")

    replay_payload: dict[str, Any] = {"demo_run_id": demo_run_id}

    if scenario_ids:
        replay_payload["scenario_ids"] = scenario_ids

    try:
        response = requests.post(
            f"{ENDPOINT_SIMULATOR_URL}/replay",
            json=replay_payload,
            timeout=30,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    if not response.ok:
        raise HTTPException(status_code=response.status_code, detail=response.text)

    simulator_result = response.json()

    return {
        "schema_version": PHASE10_DEMO_RUN_SCHEMA_VERSION,
        "phase": "phase10",
        "action": "run_full",
        "status": "completed",
        "timestamp": _phase10_now(),
        "demo_run_id": demo_run_id,
        "simulator_result": simulator_result,
    }


# ---------------------------------------------------------------------------
# Phase 11: Connectors, GitOps readiness, source health, tuning, suppression
# Scope: API-backed operational readiness for connector onboarding and tuning.
# ---------------------------------------------------------------------------

PHASE11_CONNECTOR_CATALOG_SCHEMA_VERSION = "raqeeb.connectors.catalog.v1"
PHASE11_CONNECTOR_HEALTH_SCHEMA_VERSION = "raqeeb.connectors.health.v1"
PHASE11_SOURCE_HEALTH_SCHEMA_VERSION = "raqeeb.source_health.summary.v1"
PHASE11_TUNING_RECOMMENDATION_SCHEMA_VERSION = "raqeeb.tuning.recommendations.v1"
PHASE11_SUPPRESSION_RULE_SCHEMA_VERSION = "raqeeb.suppressions.rules.v1"
PHASE11_GITOPS_STATUS_SCHEMA_VERSION = "raqeeb.gitops.status.v1"

CONNECTOR_CATALOG_PATH = os.getenv("CONNECTOR_CATALOG_PATH", "configs/connectors/catalog.json")
GITOPS_STATUS_PATH = os.getenv("GITOPS_STATUS_PATH", "gitops/status.json")
SOURCE_HEALTH_INDEX = os.getenv("SOURCE_HEALTH_INDEX", "sec-source-health-000001")
SUPPRESSIONS_INDEX = os.getenv("SUPPRESSIONS_INDEX", "sec-suppressions-000001")
SUPPRESSED_INDEX = os.getenv("SUPPRESSED_INDEX", "sec-suppressed-000001")


def _phase11_pg_dsn() -> str:
    return os.getenv(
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


def _phase11_json_safe(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat().replace("+00:00", "Z")
    return value


def _phase11_row_json(row: dict[str, Any]) -> dict[str, Any]:
    return {key: _phase11_json_safe(value) for key, value in row.items()}


def _phase11_table_columns(table_name: str) -> list[str]:
    allowed = {"tuning_recommendations", "suppression_rules"}
    if table_name not in allowed:
        raise HTTPException(status_code=400, detail="unsupported table")

    with psycopg.connect(_phase11_pg_dsn(), connect_timeout=5) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                select column_name
                from information_schema.columns
                where table_schema = 'public'
                  and table_name = %s
                order by ordinal_position
                """,
                (table_name,),
            )
            return [str(row["column_name"]) for row in cur.fetchall()]


def _phase11_fetch_table_rows(table_name: str, limit: int) -> tuple[list[str], list[dict[str, Any]]]:
    allowed = {"tuning_recommendations", "suppression_rules"}
    if table_name not in allowed:
        raise HTTPException(status_code=400, detail="unsupported table")

    safe_limit = max(1, min(int(limit), 100))
    columns = _phase11_table_columns(table_name)

    if not columns:
        return [], []

    if "created_at" in columns:
        order_clause = " order by created_at desc"
    elif "id" in columns:
        order_clause = " order by id desc"
    else:
        order_clause = ""

    query = f"select * from {table_name}{order_clause} limit %s"

    with psycopg.connect(_phase11_pg_dsn(), connect_timeout=5) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (safe_limit,))
            rows = [_phase11_row_json(dict(row)) for row in cur.fetchall()]

    return columns, rows


def _phase11_json_file(path: str) -> dict[str, Any]:
    import json
    from pathlib import Path

    file_path = Path(path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"missing file: {path}")

    return json.loads(file_path.read_text())


def _phase11_index_count(index_name: str) -> int:
    opensearch_url = os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
    try:
        response = requests.get(f"{opensearch_url}/{index_name}/_count", timeout=5)
        if not response.ok:
            return 0
        return int(response.json().get("count", 0))
    except Exception:
        return 0


def _phase11_connector_check(connector: dict[str, Any]) -> dict[str, Any]:
    connector_id = connector.get("connector_id", "unknown")
    status = connector.get("status", "unknown")
    mode = connector.get("mode", "unknown")
    health_url = connector.get("health_url")

    if mode == "design_stub" or status == "planned":
        return {
            "connector_id": connector_id,
            "name": connector.get("name"),
            "type": connector.get("type"),
            "status": "planned",
            "mode": mode,
            "detail": "design-level connector; runtime health not expected",
        }

    if not health_url:
        return {
            "connector_id": connector_id,
            "name": connector.get("name"),
            "type": connector.get("type"),
            "status": "degraded",
            "mode": mode,
            "detail": "missing health_url",
        }

    if str(health_url).startswith("http://") or str(health_url).startswith("https://"):
        result = _phase10_http_json(str(connector.get("name", connector_id)), str(health_url))
        return {
            "connector_id": connector_id,
            "name": connector.get("name"),
            "type": connector.get("type"),
            "status": result["status"],
            "mode": mode,
            "detail": result.get("detail"),
            "health_url": health_url,
        }

    if str(health_url).startswith("tcp://"):
        try:
            host_port = str(health_url).replace("tcp://", "", 1)
            host, port = host_port.split(":", 1)
            with socket.create_connection((host, int(port)), timeout=3):
                status_value = "healthy"
                detail = "tcp_connect_ok"
        except Exception as exc:
            status_value = "unhealthy"
            detail = str(exc)

        return {
            "connector_id": connector_id,
            "name": connector.get("name"),
            "type": connector.get("type"),
            "status": status_value,
            "mode": mode,
            "detail": detail,
            "health_url": health_url,
        }

    if str(health_url).startswith("postgresql://"):
        pg = postgres_check()
        return {
            "connector_id": connector_id,
            "name": connector.get("name"),
            "type": connector.get("type"),
            "status": pg["status"],
            "mode": mode,
            "detail": pg.get("detail"),
            "health_url": health_url,
        }

    return {
        "connector_id": connector_id,
        "name": connector.get("name"),
        "type": connector.get("type"),
        "status": "degraded",
        "mode": mode,
        "detail": "unsupported health_url scheme",
        "health_url": health_url,
    }


@app.get("/api/connectors/catalog")
def phase11_connectors_catalog() -> dict[str, Any]:
    catalog = _phase11_json_file(CONNECTOR_CATALOG_PATH)
    connectors = catalog.get("connectors", [])

    return {
        "schema_version": PHASE11_CONNECTOR_CATALOG_SCHEMA_VERSION,
        "phase": "phase11",
        "count": len(connectors),
        "connectors": connectors,
    }


@app.get("/api/connectors/health")
def phase11_connectors_health() -> dict[str, Any]:
    catalog = _phase11_json_file(CONNECTOR_CATALOG_PATH)
    connectors = catalog.get("connectors", [])
    checks = [_phase11_connector_check(connector) for connector in connectors]

    active_checks = [item for item in checks if item.get("status") != "planned"]
    unhealthy = [item for item in active_checks if item.get("status") != "healthy"]

    return {
        "schema_version": PHASE11_CONNECTOR_HEALTH_SCHEMA_VERSION,
        "phase": "phase11",
        "status": "healthy" if not unhealthy else "degraded",
        "count": len(checks),
        "healthy_count": sum(1 for item in checks if item.get("status") == "healthy"),
        "planned_count": sum(1 for item in checks if item.get("status") == "planned"),
        "checks": checks,
    }


@app.get("/api/source-health/summary")
def phase11_source_health_summary() -> dict[str, Any]:
    connector_health = phase11_connectors_health()

    index_counts = {
        SOURCE_HEALTH_INDEX: _phase11_index_count(SOURCE_HEALTH_INDEX),
        SUPPRESSIONS_INDEX: _phase11_index_count(SUPPRESSIONS_INDEX),
        SUPPRESSED_INDEX: _phase11_index_count(SUPPRESSED_INDEX),
    }

    return {
        "schema_version": PHASE11_SOURCE_HEALTH_SCHEMA_VERSION,
        "phase": "phase11",
        "status": connector_health["status"],
        "connector_health": connector_health,
        "indices": index_counts,
    }


@app.get("/api/tuning/recommendations")
def phase11_tuning_recommendations(limit: int = 25) -> dict[str, Any]:
    try:
        columns, rows = _phase11_fetch_table_rows("tuning_recommendations", limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        "schema_version": PHASE11_TUNING_RECOMMENDATION_SCHEMA_VERSION,
        "phase": "phase11",
        "table": "tuning_recommendations",
        "columns": columns,
        "count": len(rows),
        "recommendations": rows,
    }


@app.get("/api/suppressions/rules")
def phase11_suppression_rules(limit: int = 25) -> dict[str, Any]:
    try:
        columns, rows = _phase11_fetch_table_rows("suppression_rules", limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        "schema_version": PHASE11_SUPPRESSION_RULE_SCHEMA_VERSION,
        "phase": "phase11",
        "table": "suppression_rules",
        "columns": columns,
        "count": len(rows),
        "rules": rows,
    }


@app.get("/api/gitops/status")
def phase11_gitops_status() -> dict[str, Any]:
    status = _phase11_json_file(GITOPS_STATUS_PATH)

    return {
        "schema_version": PHASE11_GITOPS_STATUS_SCHEMA_VERSION,
        "phase": "phase11",
        "status": status.get("status", "unknown"),
        "strategy": status.get("strategy"),
        "controls": status.get("controls", []),
    }



# ---------------------------------------------------------------------------
# RXDR Flight 1B Governance Pack
# SOC Lead review, true/false-positive governance, ML feedback queue.
# ---------------------------------------------------------------------------

import os as _rxdr_f1b_os
import json as _rxdr_f1b_json
import uuid as _rxdr_f1b_uuid
import urllib.request as _rxdr_f1b_urllib_request
from datetime import datetime as _rxdr_f1b_datetime, timezone as _rxdr_f1b_timezone

try:
    from fastapi import Request as _rxdr_f1b_Request
except Exception:
    _rxdr_f1b_Request = None

def _rxdr_f1b_now():
    return _rxdr_f1b_datetime.now(_rxdr_f1b_timezone.utc).isoformat().replace("+00:00", "Z")

def _rxdr_f1b_id(prefix):
    return f"{prefix}-{_rxdr_f1b_uuid.uuid4().hex[:16]}"

def _rxdr_f1b_pg_conn():
    host = _rxdr_f1b_os.getenv("POSTGRES_HOST", "postgres")
    port = int(_rxdr_f1b_os.getenv("POSTGRES_PORT", "5432"))
    db = _rxdr_f1b_os.getenv("POSTGRES_DB", "raqeebxdr")
    user = _rxdr_f1b_os.getenv("POSTGRES_USER", "raqeeb")

    # Flight 1B password resolution:
    # 1. Use dashboard-api environment if provided.
    # 2. Fallback to the active postgres container password captured at deployment time.
    # This avoids hardcoding the old incorrect default "raqeeb".
    password_candidates = [
        _rxdr_f1b_os.getenv("POSTGRES_PASSWORD"),
        _rxdr_f1b_os.getenv("PGPASSWORD"),
        _rxdr_f1b_os.getenv("DATABASE_PASSWORD"),
        _rxdr_f1b_os.getenv("DB_PASSWORD"),
        'raqeeb_demo_password',
    ]

    last_error = None

    for password in password_candidates:
        if password is None:
            continue
        try:
            import psycopg
            conn = psycopg.connect(host=host, port=port, dbname=db, user=user, password=password)
            conn.autocommit = True
            return conn
        except Exception as exc:
            last_error = exc

    raise last_error

def _rxdr_f1b_bootstrap_tables():
    conn = _rxdr_f1b_pg_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
        CREATE TABLE IF NOT EXISTS soc_lead_reviews (
            review_id TEXT PRIMARY KEY,
            alert_id TEXT NOT NULL,
            case_id TEXT,
            rule_id TEXT,
            review_type TEXT NOT NULL,
            requested_by TEXT,
            reviewed_by TEXT,
            review_status TEXT NOT NULL,
            decision TEXT NOT NULL,
            label TEXT,
            reason TEXT,
            comment TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL
        );
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_soc_lead_reviews_alert ON soc_lead_reviews(alert_id);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_soc_lead_reviews_type_status ON soc_lead_reviews(review_type, review_status);")

        cur.execute("""
        CREATE TABLE IF NOT EXISTS ml_feedback_queue (
            feedback_id TEXT PRIMARY KEY,
            alert_id TEXT NOT NULL,
            case_id TEXT,
            rule_id TEXT,
            source_review_id TEXT,
            analyst_label TEXT NOT NULL,
            approved_by TEXT,
            reason TEXT,
            comment TEXT,
            status TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL
        );
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_ml_feedback_queue_label ON ml_feedback_queue(analyst_label);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_ml_feedback_queue_alert ON ml_feedback_queue(alert_id);")

        cur.execute("""
        CREATE TABLE IF NOT EXISTS suppression_candidates (
            candidate_id TEXT PRIMARY KEY,
            alert_id TEXT NOT NULL,
            rule_id TEXT,
            reason TEXT,
            proposed_by TEXT,
            approved_by TEXT,
            status TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL
        );
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_suppression_candidates_status ON suppression_candidates(status);")
    finally:
        try:
            conn.close()
        except Exception:
            pass

def _rxdr_f1b_pg_exec(sql, params=None, fetch=False):
    _rxdr_f1b_bootstrap_tables()
    conn = _rxdr_f1b_pg_conn()
    try:
        cur = conn.cursor()
        cur.execute(sql, params or [])
        if fetch:
            rows = cur.fetchall()
            cols = [c[0] for c in cur.description]
            return [dict(zip(cols, r)) for r in rows]
        return []
    finally:
        try:
            conn.close()
        except Exception:
            pass

def _rxdr_f1b_os_url():
    return _rxdr_f1b_os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")

def _rxdr_f1b_index(index_name, doc_id, doc):
    url = f"{_rxdr_f1b_os_url()}/{index_name}/_doc/{doc_id}"
    data = _rxdr_f1b_json.dumps(doc).encode("utf-8")
    req = _rxdr_f1b_urllib_request.Request(
        url,
        data=data,
        method="PUT",
        headers={"Content-Type": "application/json"},
    )
    try:
        with _rxdr_f1b_urllib_request.urlopen(req, timeout=5) as resp:
            return {"indexed": True, "status": resp.status}
    except Exception as exc:
        return {"indexed": False, "error": str(exc)}

async def _rxdr_f1b_payload(request):
    try:
        return await request.json()
    except Exception:
        return {}

def _rxdr_f1b_insert_review(
    alert_id,
    review_type,
    requested_by,
    reviewed_by,
    review_status,
    decision,
    label=None,
    reason=None,
    comment=None,
    case_id=None,
    rule_id=None,
):
    now = _rxdr_f1b_now()
    review_id = _rxdr_f1b_id("REV")
    doc = {
        "schema_version": "raqeeb.governance.review.v1",
        "review_id": review_id,
        "alert_id": alert_id,
        "case_id": case_id,
        "rule_id": rule_id,
        "review_type": review_type,
        "requested_by": requested_by,
        "reviewed_by": reviewed_by,
        "review_status": review_status,
        "decision": decision,
        "label": label,
        "reason": reason,
        "comment": comment,
        "created_at": now,
        "updated_at": now,
    }

    _rxdr_f1b_pg_exec(
        """
        INSERT INTO soc_lead_reviews
        (review_id, alert_id, case_id, rule_id, review_type, requested_by, reviewed_by,
         review_status, decision, label, reason, comment, created_at, updated_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """,
        [
            review_id, alert_id, case_id, rule_id, review_type, requested_by, reviewed_by,
            review_status, decision, label, reason, comment, now, now
        ],
    )

    os_result = _rxdr_f1b_index("sec-governance-000001", review_id, doc)
    return doc | {"opensearch": os_result}

def _rxdr_f1b_insert_ml_feedback(
    alert_id,
    analyst_label,
    source_review_id,
    approved_by,
    reason=None,
    comment=None,
    case_id=None,
    rule_id=None,
):
    now = _rxdr_f1b_now()
    feedback_id = _rxdr_f1b_id("MLFB")
    doc = {
        "schema_version": "raqeeb.ml.feedback.v1",
        "feedback_id": feedback_id,
        "alert_id": alert_id,
        "case_id": case_id,
        "rule_id": rule_id,
        "source_review_id": source_review_id,
        "analyst_label": analyst_label,
        "approved_by": approved_by,
        "reason": reason,
        "comment": comment,
        "status": "approved",
        "created_at": now,
        "training_use": "eligible_for_retraining_queue",
    }

    _rxdr_f1b_pg_exec(
        """
        INSERT INTO ml_feedback_queue
        (feedback_id, alert_id, case_id, rule_id, source_review_id, analyst_label,
         approved_by, reason, comment, status, created_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """,
        [
            feedback_id, alert_id, case_id, rule_id, source_review_id,
            analyst_label, approved_by, reason, comment, "approved", now
        ],
    )

    os_result = _rxdr_f1b_index("sec-ml-feedback-000001", feedback_id, doc)
    return doc | {"opensearch": os_result}

def _rxdr_f1b_insert_suppression_candidate(alert_id, rule_id, reason, proposed_by, approved_by):
    now = _rxdr_f1b_now()
    candidate_id = _rxdr_f1b_id("SUPC")
    doc = {
        "schema_version": "raqeeb.suppression.candidate.v1",
        "candidate_id": candidate_id,
        "alert_id": alert_id,
        "rule_id": rule_id,
        "reason": reason,
        "proposed_by": proposed_by,
        "approved_by": approved_by,
        "status": "approved_candidate",
        "created_at": now,
    }

    _rxdr_f1b_pg_exec(
        """
        INSERT INTO suppression_candidates
        (candidate_id, alert_id, rule_id, reason, proposed_by, approved_by, status, created_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """,
        [candidate_id, alert_id, rule_id, reason, proposed_by, approved_by, "approved_candidate", now],
    )

    os_result = _rxdr_f1b_index("sec-suppressions-000001", candidate_id, doc)
    return doc | {"opensearch": os_result}

@app.post("/api/governance/alerts/{alert_id}/submit-closure")
async def rxdr_f1b_submit_closure(alert_id: str, request: _rxdr_f1b_Request):
    payload = await _rxdr_f1b_payload(request)
    review = _rxdr_f1b_insert_review(
        alert_id=alert_id,
        case_id=payload.get("case_id"),
        rule_id=payload.get("rule_id"),
        review_type="closure",
        requested_by=payload.get("requested_by", "l1-analyst-01"),
        reviewed_by=None,
        review_status="pending_review",
        decision="closure_requested",
        label="true_positive_candidate",
        reason=payload.get("reason", "investigation_complete"),
        comment=payload.get("comment", "Analyst submitted alert for SOC lead closure review."),
    )
    return {
        "schema_version": "raqeeb.governance.submit_closure.v1",
        "status": "pending_review",
        "review": review,
    }

@app.post("/api/governance/alerts/{alert_id}/approve-closure")
async def rxdr_f1b_approve_closure(alert_id: str, request: _rxdr_f1b_Request):
    payload = await _rxdr_f1b_payload(request)
    review = _rxdr_f1b_insert_review(
        alert_id=alert_id,
        case_id=payload.get("case_id"),
        rule_id=payload.get("rule_id"),
        review_type="closure",
        requested_by=payload.get("requested_by", "l1-analyst-01"),
        reviewed_by=payload.get("reviewed_by", "soc-lead-01"),
        review_status="approved",
        decision="closure_approved",
        label="true_positive",
        reason=payload.get("reason", "validated_true_positive"),
        comment=payload.get("comment", "SOC lead approved closure as true positive."),
    )
    feedback = _rxdr_f1b_insert_ml_feedback(
        alert_id=alert_id,
        case_id=payload.get("case_id"),
        rule_id=payload.get("rule_id"),
        analyst_label="true_positive",
        source_review_id=review["review_id"],
        approved_by=payload.get("reviewed_by", "soc-lead-01"),
        reason=payload.get("reason", "validated_true_positive"),
        comment=payload.get("comment", "Closure approved as true positive."),
    )
    return {
        "schema_version": "raqeeb.governance.approve_closure.v1",
        "status": "approved",
        "review": review,
        "ml_feedback": feedback,
    }

@app.post("/api/governance/alerts/{alert_id}/reject-closure")
async def rxdr_f1b_reject_closure(alert_id: str, request: _rxdr_f1b_Request):
    payload = await _rxdr_f1b_payload(request)
    review = _rxdr_f1b_insert_review(
        alert_id=alert_id,
        case_id=payload.get("case_id"),
        rule_id=payload.get("rule_id"),
        review_type="closure",
        requested_by=payload.get("requested_by", "l1-analyst-01"),
        reviewed_by=payload.get("reviewed_by", "soc-lead-01"),
        review_status="rejected",
        decision="closure_rejected_return_to_investigation",
        label="needs_more_investigation",
        reason=payload.get("reason", "insufficient_evidence"),
        comment=payload.get("comment", "SOC lead rejected closure and returned to analyst."),
    )
    return {
        "schema_version": "raqeeb.governance.reject_closure.v1",
        "status": "rejected",
        "review": review,
    }

@app.post("/api/governance/alerts/{alert_id}/recommend-false-positive")
async def rxdr_f1b_recommend_false_positive(alert_id: str, request: _rxdr_f1b_Request):
    payload = await _rxdr_f1b_payload(request)
    review = _rxdr_f1b_insert_review(
        alert_id=alert_id,
        case_id=payload.get("case_id"),
        rule_id=payload.get("rule_id"),
        review_type="false_positive",
        requested_by=payload.get("requested_by", "l1-analyst-01"),
        reviewed_by=None,
        review_status="pending_review",
        decision="false_positive_recommended",
        label="false_positive_candidate",
        reason=payload.get("reason", "authorized_activity"),
        comment=payload.get("comment", "Analyst recommends false positive review."),
    )
    return {
        "schema_version": "raqeeb.governance.recommend_false_positive.v1",
        "status": "pending_review",
        "review": review,
    }

@app.post("/api/governance/alerts/{alert_id}/approve-false-positive")
async def rxdr_f1b_approve_false_positive(alert_id: str, request: _rxdr_f1b_Request):
    payload = await _rxdr_f1b_payload(request)
    reviewed_by = payload.get("reviewed_by", "soc-lead-01")
    reason = payload.get("reason", "authorized_activity")
    review = _rxdr_f1b_insert_review(
        alert_id=alert_id,
        case_id=payload.get("case_id"),
        rule_id=payload.get("rule_id"),
        review_type="false_positive",
        requested_by=payload.get("requested_by", "l1-analyst-01"),
        reviewed_by=reviewed_by,
        review_status="approved",
        decision="false_positive_approved",
        label="false_positive",
        reason=reason,
        comment=payload.get("comment", "SOC lead approved false positive decision."),
    )
    feedback = _rxdr_f1b_insert_ml_feedback(
        alert_id=alert_id,
        case_id=payload.get("case_id"),
        rule_id=payload.get("rule_id"),
        analyst_label="false_positive",
        source_review_id=review["review_id"],
        approved_by=reviewed_by,
        reason=reason,
        comment=payload.get("comment", "Approved false positive label for retraining queue."),
    )
    suppression = _rxdr_f1b_insert_suppression_candidate(
        alert_id=alert_id,
        rule_id=payload.get("rule_id"),
        reason=reason,
        proposed_by=payload.get("requested_by", "l1-analyst-01"),
        approved_by=reviewed_by,
    )
    return {
        "schema_version": "raqeeb.governance.approve_false_positive.v1",
        "status": "approved",
        "review": review,
        "ml_feedback": feedback,
        "suppression_candidate": suppression,
    }

@app.post("/api/governance/alerts/{alert_id}/reject-false-positive")
async def rxdr_f1b_reject_false_positive(alert_id: str, request: _rxdr_f1b_Request):
    payload = await _rxdr_f1b_payload(request)
    review = _rxdr_f1b_insert_review(
        alert_id=alert_id,
        case_id=payload.get("case_id"),
        rule_id=payload.get("rule_id"),
        review_type="false_positive",
        requested_by=payload.get("requested_by", "l1-analyst-01"),
        reviewed_by=payload.get("reviewed_by", "soc-lead-01"),
        review_status="rejected",
        decision="false_positive_rejected_return_to_investigation",
        label="needs_more_investigation",
        reason=payload.get("reason", "insufficient_evidence"),
        comment=payload.get("comment", "SOC lead rejected false positive decision."),
    )
    return {
        "schema_version": "raqeeb.governance.reject_false_positive.v1",
        "status": "rejected",
        "review": review,
    }

@app.get("/api/governance/lead-review/summary")
async def rxdr_f1b_lead_review_summary():
    _rxdr_f1b_bootstrap_tables()

    review_counts = _rxdr_f1b_pg_exec(
        """
        SELECT review_type, review_status, decision, COUNT(*)::int AS count
        FROM soc_lead_reviews
        GROUP BY review_type, review_status, decision
        ORDER BY review_type, review_status, decision
        """,
        fetch=True,
    )

    feedback_counts = _rxdr_f1b_pg_exec(
        """
        SELECT analyst_label, status, COUNT(*)::int AS count
        FROM ml_feedback_queue
        GROUP BY analyst_label, status
        ORDER BY analyst_label, status
        """,
        fetch=True,
    )

    suppression_counts = _rxdr_f1b_pg_exec(
        """
        SELECT status, COUNT(*)::int AS count
        FROM suppression_candidates
        GROUP BY status
        ORDER BY status
        """,
        fetch=True,
    )

    latest_reviews = _rxdr_f1b_pg_exec(
        """
        SELECT review_id, alert_id, case_id, rule_id, review_type, review_status,
               decision, label, requested_by, reviewed_by, reason, comment,
               created_at, updated_at
        FROM soc_lead_reviews
        ORDER BY created_at DESC
        LIMIT 10
        """,
        fetch=True,
    )

    return {
        "schema_version": "raqeeb.governance.lead_review_summary.v1",
        "phase": "flight1b",
        "status": "ready",
        "review_counts": review_counts,
        "ml_feedback_counts": feedback_counts,
        "suppression_counts": suppression_counts,
        "latest_reviews": latest_reviews,
    }

@app.get("/api/governance/ml-feedback")
async def rxdr_f1b_ml_feedback():
    _rxdr_f1b_bootstrap_tables()
    rows = _rxdr_f1b_pg_exec(
        """
        SELECT feedback_id, alert_id, case_id, rule_id, source_review_id,
               analyst_label, approved_by, reason, comment, status, created_at
        FROM ml_feedback_queue
        ORDER BY created_at DESC
        LIMIT 50
        """,
        fetch=True,
    )
    return {
        "schema_version": "raqeeb.governance.ml_feedback_list.v1",
        "phase": "flight1b",
        "count": len(rows),
        "feedback": rows,
    }

# ---------------------------------------------------------------------------
# End RXDR Flight 1B Governance Pack
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# RXDR Flight 2A Intelligence Pack
# Pipeline intelligence, noise reduction, storage/cost posture, XAI/ML demo APIs.
# ---------------------------------------------------------------------------

import os as _rxdr_f2a_os
import json as _rxdr_f2a_json
import uuid as _rxdr_f2a_uuid
import urllib.request as _rxdr_f2a_urllib_request
import urllib.parse as _rxdr_f2a_urllib_parse
from datetime import datetime as _rxdr_f2a_datetime, timezone as _rxdr_f2a_timezone

try:
    from fastapi import Request as _rxdr_f2a_Request
except Exception:
    _rxdr_f2a_Request = None

def _rxdr_f2a_now():
    return _rxdr_f2a_datetime.now(_rxdr_f2a_timezone.utc).isoformat().replace("+00:00", "Z")

def _rxdr_f2a_id(prefix):
    return f"{prefix}-{_rxdr_f2a_uuid.uuid4().hex[:16]}"

def _rxdr_f2a_os_url():
    try:
        return _rxdr_f1b_os_url()
    except Exception:
        return _rxdr_f2a_os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")

def _rxdr_f2a_http_json(method, path, body=None):
    url = _rxdr_f2a_os_url() + path
    data = None
    headers = {"Content-Type": "application/json"}
    if body is not None:
        data = _rxdr_f2a_json.dumps(body).encode("utf-8")
    req = _rxdr_f2a_urllib_request.Request(url, data=data, method=method, headers=headers)
    try:
        with _rxdr_f2a_urllib_request.urlopen(req, timeout=6) as resp:
            txt = resp.read().decode("utf-8")
            return _rxdr_f2a_json.loads(txt) if txt else {}
    except Exception as exc:
        return {"error": str(exc), "path": path}

def _rxdr_f2a_count(index):
    data = _rxdr_f2a_http_json("GET", f"/{index}/_count")
    return int(data.get("count", 0)) if isinstance(data, dict) and "count" in data else 0

def _rxdr_f2a_latest(index, size=5):
    body = {
        "size": size,
        "sort": [{"@timestamp": {"order": "desc", "unmapped_type": "date"}}],
        "query": {"match_all": {}}
    }
    data = _rxdr_f2a_http_json("POST", f"/{index}/_search", body)
    hits = data.get("hits", {}).get("hits", []) if isinstance(data, dict) else []
    return [h.get("_source", {}) | {"_id": h.get("_id")} for h in hits]

def _rxdr_f2a_index(index_name, doc_id, doc):
    try:
        return _rxdr_f1b_index(index_name, doc_id, doc)
    except Exception:
        return _rxdr_f2a_http_json("PUT", f"/{index_name}/_doc/{doc_id}", doc)

def _rxdr_f2a_pg_exec(sql, params=None, fetch=False):
    try:
        return _rxdr_f1b_pg_exec(sql, params=params, fetch=fetch)
    except Exception:
        return []

def _rxdr_f2a_bootstrap_tables():
    try:
        _rxdr_f1b_bootstrap_tables()
    except Exception:
        pass

    _rxdr_f2a_pg_exec("""
    CREATE TABLE IF NOT EXISTS ml_training_runs (
        run_id TEXT PRIMARY KEY,
        trigger_type TEXT NOT NULL,
        triggered_by TEXT NOT NULL,
        status TEXT NOT NULL,
        model_name TEXT,
        model_version_before TEXT,
        model_version_after TEXT,
        feedback_count INTEGER NOT NULL,
        true_positive_count INTEGER NOT NULL,
        false_positive_count INTEGER NOT NULL,
        validation_status TEXT NOT NULL,
        promotion_status TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL
    );
    """)

def _rxdr_f2a_safe_ratio(num, den):
    try:
        den = float(den)
        if den <= 0:
            return 0.0
        return round((float(num) / den) * 100.0, 2)
    except Exception:
        return 0.0

def _rxdr_f2a_feedback_counts():
    rows = _rxdr_f2a_pg_exec(
        """
        SELECT analyst_label, COUNT(*)::int AS count
        FROM ml_feedback_queue
        GROUP BY analyst_label
        """,
        fetch=True,
    )
    counts = {"true_positive": 0, "false_positive": 0}
    for r in rows or []:
        counts[str(r.get("analyst_label"))] = int(r.get("count", 0))
    return counts

def _rxdr_f2a_action_counts():
    rows = _rxdr_f2a_pg_exec(
        """
        SELECT status, COUNT(*)::int AS count
        FROM response_actions
        GROUP BY status
        """,
        fetch=True,
    )
    out = {}
    for r in rows or []:
        out[str(r.get("status"))] = int(r.get("count", 0))
    return out

def _rxdr_f2a_case_count():
    rows = _rxdr_f2a_pg_exec("SELECT COUNT(*)::int AS count FROM case_workflow_state", fetch=True)
    return int(rows[0]["count"]) if rows else 0

def _rxdr_f2a_review_counts():
    rows = _rxdr_f2a_pg_exec(
        """
        SELECT review_type, review_status, COUNT(*)::int AS count
        FROM soc_lead_reviews
        GROUP BY review_type, review_status
        """,
        fetch=True,
    )
    return rows or []

@app.get("/api/pipeline/intelligence/summary")
async def rxdr_f2a_pipeline_intelligence_summary():
    _rxdr_f2a_bootstrap_tables()

    counts = {
        "events": _rxdr_f2a_count("sec-events-000001"),
        "detections": _rxdr_f2a_count("sec-detections-000001"),
        "alerts": _rxdr_f2a_count("sec-alerts-000001"),
        "risk_records": _rxdr_f2a_count("sec-risk-000001"),
        "ti_matches": _rxdr_f2a_count("sec-ti-matches-000001"),
        "ml_findings": _rxdr_f2a_count("sec-ml-000001"),
        "xai_explanations": _rxdr_f2a_count("sec-xai-000001"),
        "cases": _rxdr_f2a_case_count(),
        "dlq_records": _rxdr_f2a_count("sec-dlq-000001"),
        "suppressed_records": _rxdr_f2a_count("sec-suppressed-000001"),
        "suppressions": _rxdr_f2a_count("sec-suppressions-000001"),
    }

    funnel = {
        "event_to_detection_pct": _rxdr_f2a_safe_ratio(counts["detections"], counts["events"]),
        "detection_to_alert_pct": _rxdr_f2a_safe_ratio(counts["alerts"], counts["detections"]),
        "alert_to_case_pct": _rxdr_f2a_safe_ratio(counts["cases"], counts["alerts"]),
        "ml_coverage_pct": _rxdr_f2a_safe_ratio(counts["ml_findings"], counts["events"]),
        "xai_coverage_pct": _rxdr_f2a_safe_ratio(counts["xai_explanations"], counts["ml_findings"]),
        "dlq_rate_pct": _rxdr_f2a_safe_ratio(counts["dlq_records"], counts["events"]),
    }

    feedback = _rxdr_f2a_feedback_counts()
    actions = _rxdr_f2a_action_counts()

    doc = {
        "schema_version": "raqeeb.pipeline.intelligence.summary.v1",
        "phase": "flight2a",
        "status": "ready",
        "generated_at": _rxdr_f2a_now(),
        "counts": counts,
        "funnel": funnel,
        "feedback": feedback,
        "response_actions_by_status": actions,
        "review_counts": _rxdr_f2a_review_counts(),
        "interpretation": {
            "noise_reduction": "Pipeline funnel shows how raw telemetry is reduced into detections, alerts, cases, and governed labels.",
            "ml_xai": "ML and XAI counts show whether model scoring and explanations are present for investigation support.",
            "data_quality": "DLQ rate indicates pipeline parsing/normalization failure pressure.",
            "ciso_value": "Combines SOC workload, evidence quality, ML feedback, and storage awareness into one operational posture."
        }
    }

    _rxdr_f2a_index("sec-reports-000001", _rxdr_f2a_id("PIPE"), doc)
    return doc

@app.get("/api/noise-reduction/summary")
async def rxdr_f2a_noise_reduction_summary():
    _rxdr_f2a_bootstrap_tables()

    events = _rxdr_f2a_count("sec-events-000001")
    detections = _rxdr_f2a_count("sec-detections-000001")
    alerts = _rxdr_f2a_count("sec-alerts-000001")
    cases = _rxdr_f2a_case_count()
    suppressed = _rxdr_f2a_count("sec-suppressed-000001")
    suppressions = _rxdr_f2a_count("sec-suppressions-000001")
    feedback = _rxdr_f2a_feedback_counts()

    noise_candidates = max(events - alerts, 0)
    case_reduction = max(alerts - cases, 0)

    doc = {
        "schema_version": "raqeeb.noise_reduction.summary.v1",
        "phase": "flight2a",
        "status": "ready",
        "generated_at": _rxdr_f2a_now(),
        "telemetry_in": events,
        "detections": detections,
        "alerts": alerts,
        "cases": cases,
        "suppressed_records": suppressed,
        "suppression_candidates": suppressions,
        "estimated_noise_filtered_before_alert": noise_candidates,
        "estimated_alerts_not_promoted_to_case": case_reduction,
        "event_to_alert_reduction_pct": round(100.0 - _rxdr_f2a_safe_ratio(alerts, events), 2) if events else 0.0,
        "alert_to_case_reduction_pct": round(100.0 - _rxdr_f2a_safe_ratio(cases, alerts), 2) if alerts else 0.0,
        "feedback_labels": feedback,
        "ciso_message": "Noise reduction is demonstrated by showing raw event volume versus detections, alerts, cases, suppressions, and approved analyst feedback labels."
    }

    _rxdr_f2a_index("sec-reports-000001", _rxdr_f2a_id("NOISE"), doc)
    return doc

@app.get("/api/xai/summary")
async def rxdr_f2a_xai_summary():
    ml_count = _rxdr_f2a_count("sec-ml-000001")
    xai_count = _rxdr_f2a_count("sec-xai-000001")
    latest_xai = _rxdr_f2a_latest("sec-xai-000001", 5)

    return {
        "schema_version": "raqeeb.xai.summary.v1",
        "phase": "flight2a",
        "status": "ready",
        "generated_at": _rxdr_f2a_now(),
        "ml_findings": ml_count,
        "xai_explanations": xai_count,
        "xai_coverage_pct": _rxdr_f2a_safe_ratio(xai_count, ml_count),
        "latest_explanations": latest_xai,
        "analyst_value": "XAI gives the analyst a reason trail behind ML scoring instead of a black-box anomaly number."
    }

@app.get("/api/storage/cost-optimization/summary")
async def rxdr_f2a_storage_cost_optimization_summary():
    indices = _rxdr_f2a_http_json("GET", "/_cat/indices?format=json&bytes=b")
    if not isinstance(indices, list):
        indices = []

    sec_indices = [i for i in indices if str(i.get("index", "")).startswith("sec-")]
    total_docs = 0
    total_store = 0
    index_rows = []

    for i in sec_indices:
        try:
            docs = int(i.get("docs.count") or 0)
        except Exception:
            docs = 0
        try:
            store = int(i.get("store.size") or 0)
        except Exception:
            store = 0

        total_docs += docs
        total_store += store

        name = i.get("index", "")
        if name in ["sec-alerts-000001", "sec-cases-000001", "sec-evidence-000001", "sec-governance-000001", "sec-ml-feedback-000001"]:
            retention_class = "governance_long_retention"
        elif name in ["sec-events-000001", "sec-detections-000001", "sec-ml-000001", "sec-xai-000001"]:
            retention_class = "hot_to_warm_candidate"
        else:
            retention_class = "standard_security_index"

        index_rows.append({
            "index": name,
            "docs": docs,
            "store_bytes": store,
            "retention_class": retention_class
        })

    return {
        "schema_version": "raqeeb.storage.cost_optimization.summary.v1",
        "phase": "flight2a",
        "status": "ready",
        "generated_at": _rxdr_f2a_now(),
        "security_index_count": len(sec_indices),
        "total_docs": total_docs,
        "total_store_bytes": total_store,
        "hot_days": 30,
        "warm_days": 180,
        "cold_days": 365,
        "tiers": {
            "hot": "OpenSearch recent searchable data for active SOC triage.",
            "warm": "Lower-cost searchable data for investigations and compliance lookback.",
            "cold": "MinIO/S3-style object archive for long-term retention and evidence packages."
        },
        "recommendations": [
            "Keep alerts, cases, evidence, governance, compliance, and ML feedback longer than noisy raw telemetry.",
            "Move verbose events from hot to warm after the active investigation period.",
            "Use suppression and false-positive feedback to reduce future alert volume.",
            "Use lifecycle snapshots to defend retention cost decisions to a CISO."
        ],
        "indices": index_rows[:50]
    }

@app.post("/api/ml/training/run")
async def rxdr_f2a_manual_training_run(request: _rxdr_f2a_Request):
    _rxdr_f2a_bootstrap_tables()

    payload = {}
    try:
        payload = await request.json()
    except Exception:
        payload = {}

    triggered_by = payload.get("triggered_by", "ml-engineer-01")
    trigger_type = payload.get("trigger_type", "manual")

    feedback = _rxdr_f2a_feedback_counts()
    tp = int(feedback.get("true_positive", 0))
    fp = int(feedback.get("false_positive", 0))
    total = tp + fp

    run_id = _rxdr_f2a_id("MLTRN")
    now = _rxdr_f2a_now()

    status = "completed_simulated" if total >= 2 else "insufficient_feedback"
    validation_status = "passed_demo_validation" if total >= 2 else "waiting_for_more_labels"
    promotion_status = "manual_promotion_required" if total >= 2 else "not_eligible"

    doc = {
        "schema_version": "raqeeb.ml.training_run.v1",
        "phase": "flight2a",
        "run_id": run_id,
        "trigger_type": trigger_type,
        "triggered_by": triggered_by,
        "status": status,
        "model_name": "raqeeb_isolation_forest",
        "model_version_before": "0.5.0-iforest",
        "model_version_after": "0.5.1-iforest-feedback-demo",
        "feedback_count": total,
        "true_positive_count": tp,
        "false_positive_count": fp,
        "validation_status": validation_status,
        "promotion_status": promotion_status,
        "created_at": now,
        "safety_note": "This records a governed retraining demonstration. It does not hot-swap production ML without validation and promotion."
    }

    _rxdr_f2a_pg_exec(
        """
        INSERT INTO ml_training_runs
        (run_id, trigger_type, triggered_by, status, model_name, model_version_before,
         model_version_after, feedback_count, true_positive_count, false_positive_count,
         validation_status, promotion_status, created_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """,
        [
            run_id, trigger_type, triggered_by, status, doc["model_name"],
            doc["model_version_before"], doc["model_version_after"],
            total, tp, fp, validation_status, promotion_status, now
        ],
    )

    _rxdr_f2a_index("sec-ml-feedback-000001", run_id, doc)

    return doc

@app.get("/api/ml/training/summary")
async def rxdr_f2a_training_summary():
    _rxdr_f2a_bootstrap_tables()

    runs = _rxdr_f2a_pg_exec(
        """
        SELECT run_id, trigger_type, triggered_by, status, model_name,
               model_version_before, model_version_after, feedback_count,
               true_positive_count, false_positive_count, validation_status,
               promotion_status, created_at
        FROM ml_training_runs
        ORDER BY created_at DESC
        LIMIT 10
        """,
        fetch=True,
    )

    feedback = _rxdr_f2a_feedback_counts()

    return {
        "schema_version": "raqeeb.ml.training_summary.v1",
        "phase": "flight2a",
        "status": "ready",
        "generated_at": _rxdr_f2a_now(),
        "feedback_counts": feedback,
        "latest_runs": runs or [],
        "governance": {
            "manual_train": "Allowed for demo/admin operation.",
            "auto_train": "Recommended later as scheduled retraining only when enough approved labels exist.",
            "promotion_gate": "Model must pass validation before production promotion."
        }
    }

@app.get("/api/ciso/value-summary")
async def rxdr_f2a_ciso_value_summary():
    pipeline = await rxdr_f2a_pipeline_intelligence_summary()
    noise = await rxdr_f2a_noise_reduction_summary()
    xai = await rxdr_f2a_xai_summary()
    training = await rxdr_f2a_training_summary()
    storage = await rxdr_f2a_storage_cost_optimization_summary()

    return {
        "schema_version": "raqeeb.ciso.value_summary.v1",
        "phase": "flight2a",
        "status": "ready",
        "generated_at": _rxdr_f2a_now(),
        "executive_messages": [
            "Raqeeb XDR demonstrates event-to-alert-to-case reduction rather than static alert display.",
            "SOC Lead governance creates auditable true-positive and false-positive labels.",
            "Approved false positives generate ML feedback and suppression candidates.",
            "Storage lifecycle posture supports cost-aware retention planning.",
            "XAI and model-card visibility reduce black-box ML risk."
        ],
        "pipeline": pipeline,
        "noise_reduction": noise,
        "xai": {
            "ml_findings": xai.get("ml_findings"),
            "xai_explanations": xai.get("xai_explanations"),
            "xai_coverage_pct": xai.get("xai_coverage_pct")
        },
        "training": training,
        "storage": {
            "security_index_count": storage.get("security_index_count"),
            "total_docs": storage.get("total_docs"),
            "total_store_bytes": storage.get("total_store_bytes"),
            "hot_days": storage.get("hot_days"),
            "warm_days": storage.get("warm_days"),
            "cold_days": storage.get("cold_days")
        }
    }

# ---------------------------------------------------------------------------
# End RXDR Flight 2A Intelligence Pack
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# RXDR Flight 2B Role Views Pack
# Role-based SOC queues, routing intelligence, CISO demo function summary.
# ---------------------------------------------------------------------------

import os as _rxdr_f2b_os
import json as _rxdr_f2b_json
import uuid as _rxdr_f2b_uuid
from datetime import datetime as _rxdr_f2b_datetime, timezone as _rxdr_f2b_timezone

def _rxdr_f2b_now():
    return _rxdr_f2b_datetime.now(_rxdr_f2b_timezone.utc).isoformat().replace("+00:00", "Z")

def _rxdr_f2b_id(prefix):
    return f"{prefix}-{_rxdr_f2b_uuid.uuid4().hex[:16]}"

def _rxdr_f2b_pg_safe(sql, params=None):
    try:
        return _rxdr_f2a_pg_exec(sql, params=params or [], fetch=True)
    except Exception as exc:
        return [{"_error": str(exc)}]

def _rxdr_f2b_count(index):
    try:
        return _rxdr_f2a_count(index)
    except Exception:
        return 0

def _rxdr_f2b_search(index, size=50):
    try:
        return _rxdr_f2a_latest(index, size)
    except Exception:
        return []

def _rxdr_f2b_workflow_map():
    rows = _rxdr_f2b_pg_safe("""
        SELECT alert_id, status, assigned_to, updated_at, version
        FROM alert_workflow_state
        ORDER BY updated_at DESC NULLS LAST
        LIMIT 500
    """)
    out = {}
    for r in rows:
        if r.get("_error"):
            continue
        out[str(r.get("alert_id"))] = r
    return out

def _rxdr_f2b_case_rows():
    rows = _rxdr_f2b_pg_safe("""
        SELECT case_id, status, assigned_to, severity, title, priority,
               source_alert_id, created_at, updated_at
        FROM case_workflow_state
        ORDER BY created_at DESC
        LIMIT 100
    """)
    return [r for r in rows if not r.get("_error")]

def _rxdr_f2b_pending_reviews():
    rows = _rxdr_f2b_pg_safe("""
        SELECT review_id, alert_id, case_id, rule_id, review_type,
               review_status, decision, label, requested_by, reviewed_by,
               reason, comment, created_at, updated_at
        FROM soc_lead_reviews
        WHERE review_status='pending_review'
        ORDER BY created_at DESC
        LIMIT 100
    """)
    return [r for r in rows if not r.get("_error")]

def _rxdr_f2b_pending_actions():
    rows = _rxdr_f2b_pg_safe("""
        SELECT action_id, case_id, playbook_id, action_type, title,
               status, requested_by, approved_by, approval_status,
               created_at, updated_at
        FROM response_actions
        WHERE status='pending_approval' OR approval_status='pending'
        ORDER BY created_at DESC
        LIMIT 100
    """)
    return [r for r in rows if not r.get("_error")]

def _rxdr_f2b_feedback_rows():
    rows = _rxdr_f2b_pg_safe("""
        SELECT feedback_id, alert_id, case_id, rule_id, analyst_label,
               approved_by, reason, comment, status, created_at
        FROM ml_feedback_queue
        ORDER BY created_at DESC
        LIMIT 50
    """)
    return [r for r in rows if not r.get("_error")]

def _rxdr_f2b_alerts():
    workflow = _rxdr_f2b_workflow_map()
    raw_alerts = _rxdr_f2b_search("sec-alerts-000001", 100)

    alerts = []

    for src in raw_alerts:
        display_id = src.get("display_id") or src.get("alert_id") or src.get("_id")
        wf = workflow.get(str(display_id), {})

        try:
            risk_score = float(src.get("risk_score") or 0)
        except Exception:
            risk_score = 0.0

        severity = str(src.get("severity") or "unknown").lower()
        status = wf.get("status") or src.get("status") or "new"
        assigned_to = wf.get("assigned_to")

        asset_criticality = src.get("asset_criticality_score") or 0
        user_privilege = src.get("user_privilege_score") or 0

        try:
            asset_criticality = float(asset_criticality)
        except Exception:
            asset_criticality = 0.0

        try:
            user_privilege = float(user_privilege)
        except Exception:
            user_privilege = 0.0

        routing = _rxdr_f2b_route_alert(
            severity=severity,
            risk_score=risk_score,
            status=status,
            asset_criticality=asset_criticality,
            user_privilege=user_privilege,
            assigned_to=assigned_to,
        )

        alerts.append({
            "alert_id": display_id,
            "timestamp": src.get("@timestamp"),
            "status": status,
            "assigned_to": assigned_to,
            "severity": severity,
            "risk_score": risk_score,
            "rule_id": src.get("rule_id"),
            "rule_name": src.get("rule_name"),
            "mitre": src.get("mitre"),
            "host": src.get("host"),
            "user": src.get("user"),
            "source": src.get("source"),
            "demo_run_id": src.get("demo_run_id"),
            "data_origin": src.get("data_origin"),
            "asset_criticality_score": asset_criticality,
            "user_privilege_score": user_privilege,
            "routing": routing,
            "workflow": wf,
        })

    return alerts

def _rxdr_f2b_route_alert(severity, risk_score, status, asset_criticality, user_privilege, assigned_to):
    reasons = []

    if status == "escalated":
        reasons.append("workflow_status_escalated")

    if severity == "critical":
        reasons.append("critical_severity")

    if risk_score >= 70:
        reasons.append("risk_score_ge_70")

    if asset_criticality >= 8:
        reasons.append("business_critical_asset")

    if user_privilege >= 7:
        reasons.append("privileged_user")

    if assigned_to and str(assigned_to).startswith("l2"):
        reasons.append("assigned_to_l2")

    if reasons:
        queue = "soc_l2"
        priority = "high"
    else:
        queue = "soc_l1"
        priority = "normal"

    return {
        "recommended_queue": queue,
        "priority": priority,
        "reasons": reasons or ["standard_l1_triage"]
    }

def _rxdr_f2b_group_counts(alerts):
    out = {
        "total_alerts": len(alerts),
        "l1_queue": 0,
        "l2_queue": 0,
        "new": 0,
        "investigating": 0,
        "escalated": 0,
        "high_or_critical": 0,
    }

    for a in alerts:
        if a["routing"]["recommended_queue"] == "soc_l1":
            out["l1_queue"] += 1
        if a["routing"]["recommended_queue"] == "soc_l2":
            out["l2_queue"] += 1
        if a["status"] == "new":
            out["new"] += 1
        if a["status"] == "investigating":
            out["investigating"] += 1
        if a["status"] == "escalated":
            out["escalated"] += 1
        if a["severity"] in ["high", "critical"]:
            out["high_or_critical"] += 1

    return out

@app.get("/api/roles/catalog")
async def rxdr_f2b_roles_catalog():
    return {
        "schema_version": "raqeeb.roles.catalog.v1",
        "phase": "flight2b",
        "status": "ready",
        "roles": [
            {
                "role": "soc_l1",
                "name": "SOC Analyst L1",
                "purpose": "Initial alert triage, assignment, notes, case creation, and escalation."
            },
            {
                "role": "soc_l2",
                "name": "SOC Analyst L2",
                "purpose": "Advanced investigation of escalated, high-risk, or privileged-user alerts."
            },
            {
                "role": "soc_lead",
                "name": "SOC Lead",
                "purpose": "Governance, review approvals, response approval, false-positive approval, workload control."
            },
            {
                "role": "incident_commander",
                "name": "Incident Commander",
                "purpose": "Major incident coordination for business-impacting or multi-case incidents."
            },
            {
                "role": "executive_ciso",
                "name": "Executive / CISO",
                "purpose": "Operational risk posture, noise reduction, compliance, cost, ML/XAI value."
            }
        ]
    }

@app.get("/api/routing/auto-escalation/preview")
async def rxdr_f2b_auto_escalation_preview():
    alerts = _rxdr_f2b_alerts()
    counts = _rxdr_f2b_group_counts(alerts)

    result = {
        "schema_version": "raqeeb.routing.auto_escalation_preview.v1",
        "phase": "flight2b",
        "status": "ready",
        "generated_at": _rxdr_f2b_now(),
        "policy": {
            "soc_l2_conditions": [
                "workflow status is escalated",
                "severity is critical",
                "risk score >= 70",
                "asset criticality >= 8",
                "user privilege score >= 7",
                "assigned to L2 analyst"
            ],
            "soc_l1_default": "All remaining new/triage/investigation alerts."
        },
        "counts": counts,
        "alerts": alerts[:50]
    }

    try:
        _rxdr_f2a_index("sec-reports-000001", _rxdr_f2b_id("ROUTE"), result)
    except Exception:
        pass

    return result

@app.get("/api/roles/view/{role_name}")
async def rxdr_f2b_role_view(role_name: str):
    role_name = role_name.strip().lower()
    alerts = _rxdr_f2b_alerts()
    counts = _rxdr_f2b_group_counts(alerts)

    cases = _rxdr_f2b_case_rows()
    pending_reviews = _rxdr_f2b_pending_reviews()
    pending_actions = _rxdr_f2b_pending_actions()
    feedback = _rxdr_f2b_feedback_rows()

    if role_name == "soc_l1":
        queue = [
            a for a in alerts
            if a["routing"]["recommended_queue"] == "soc_l1"
            or str(a.get("assigned_to") or "").startswith("l1")
        ]
        payload = {
            "role": role_name,
            "view_name": "SOC Analyst L1 Queue",
            "primary_queue": queue,
            "allowed_actions": [
                "assign_to_self",
                "set_investigating",
                "add_note",
                "create_case",
                "attach_evidence",
                "escalate_to_l2",
                "recommend_false_positive",
                "submit_closure"
            ],
            "decision_boundary": "L1 can recommend closure or false positive, but SOC Lead must approve final governance decisions."
        }

    elif role_name == "soc_l2":
        queue = [
            a for a in alerts
            if a["routing"]["recommended_queue"] == "soc_l2"
            or str(a.get("assigned_to") or "").startswith("l2")
        ]
        payload = {
            "role": role_name,
            "view_name": "SOC Analyst L2 Escalation Queue",
            "primary_queue": queue,
            "allowed_actions": [
                "take_ownership",
                "deep_investigation",
                "attach_evidence",
                "request_response_action",
                "recommend_closure",
                "recommend_false_positive",
                "escalate_to_soc_lead"
            ],
            "decision_boundary": "L2 performs deeper investigation but final closure/false-positive approval remains with SOC Lead."
        }

    elif role_name == "soc_lead":
        payload = {
            "role": role_name,
            "view_name": "SOC Lead Governance View",
            "pending_reviews": pending_reviews,
            "pending_response_actions": pending_actions,
            "recent_feedback": feedback,
            "case_queue": cases,
            "allowed_actions": [
                "approve_closure",
                "reject_closure",
                "approve_false_positive",
                "reject_false_positive",
                "approve_response_action",
                "reject_response_action",
                "reassign_alert",
                "review_workload"
            ],
            "decision_boundary": "SOC Lead is the governance gate for closure, false-positive approval, and response authorization."
        }

    elif role_name == "incident_commander":
        major_candidates = [
            a for a in alerts
            if a["severity"] == "critical"
            or a["risk_score"] >= 85
            or "business_critical_asset" in a["routing"]["reasons"]
        ]
        payload = {
            "role": role_name,
            "view_name": "Incident Commander Watch",
            "major_incident_candidates": major_candidates,
            "open_cases": cases,
            "trigger_conditions": [
                "critical severity",
                "risk score >= 85",
                "business critical asset",
                "multiple linked cases",
                "ransomware/exfiltration pattern",
                "executive-impact incident"
            ],
            "decision_boundary": "Incident Commander is not daily triage; this role coordinates major incident response."
        }

    elif role_name in ["executive", "executive_ciso", "ciso"]:
        try:
            value = await rxdr_f2a_ciso_value_summary()
        except Exception as exc:
            value = {"error": str(exc)}
        payload = {
            "role": "executive_ciso",
            "view_name": "Executive / CISO Value View",
            "ciso_value_summary": value,
            "risk_posture": counts,
            "governance": {
                "pending_reviews": len(pending_reviews),
                "pending_response_actions": len(pending_actions),
                "feedback_records": len(feedback)
            },
            "decision_boundary": "Executive view focuses on risk, governance, cost, compliance, and measurable SOC value."
        }

    else:
        return {
            "schema_version": "raqeeb.roles.view.v1",
            "phase": "flight2b",
            "status": "error",
            "error": "unknown_role",
            "allowed_roles": ["soc_l1", "soc_l2", "soc_lead", "incident_commander", "executive_ciso"]
        }

    result = {
        "schema_version": "raqeeb.roles.view.v1",
        "phase": "flight2b",
        "status": "ready",
        "generated_at": _rxdr_f2b_now(),
        "summary_counts": counts,
        **payload
    }

    try:
        _rxdr_f2a_index("sec-reports-000001", _rxdr_f2b_id("ROLE"), result)
    except Exception:
        pass

    return result

@app.get("/api/demo/core-functions/summary")
async def rxdr_f2b_core_functions_summary():
    alerts = _rxdr_f2b_alerts()
    counts = _rxdr_f2b_group_counts(alerts)
    cases = _rxdr_f2b_case_rows()
    pending_reviews = _rxdr_f2b_pending_reviews()
    pending_actions = _rxdr_f2b_pending_actions()
    feedback = _rxdr_f2b_feedback_rows()

    try:
        training = await rxdr_f2a_training_summary()
    except Exception:
        training = {}

    try:
        storage = await rxdr_f2a_storage_cost_optimization_summary()
    except Exception:
        storage = {}

    functions = [
        {
            "id": "core_01",
            "name": "Dynamic Alert Pipeline",
            "proof": "OpenSearch event/detection/alert/risk/ML/XAI counts",
            "status": "ready" if counts["total_alerts"] > 0 else "needs_data",
            "backend_routes": ["/api/soc/workbench", "/api/pipeline/intelligence/summary"]
        },
        {
            "id": "core_02",
            "name": "SOC Workflow and Case Management",
            "proof": "Alert workflow state, cases, case-alert links, evidence records",
            "status": "ready" if len(cases) > 0 else "needs_case",
            "backend_routes": ["/api/soc/workbench", "/api/cases"]
        },
        {
            "id": "core_03",
            "name": "Governed Response Actions",
            "proof": "Pending/approved/executed response actions",
            "status": "ready" if len(pending_actions) >= 0 else "unknown",
            "backend_routes": ["/api/response/actions"]
        },
        {
            "id": "core_04",
            "name": "SOC Lead Governance and ML Feedback",
            "proof": "Closure reviews, false-positive reviews, ML feedback queue, suppression candidates",
            "status": "ready" if len(feedback) > 0 else "needs_feedback",
            "backend_routes": ["/api/governance/lead-review/summary", "/api/governance/ml-feedback"]
        },
        {
            "id": "core_05",
            "name": "Noise Reduction and Pipeline Funnel",
            "proof": "Event-to-alert-to-case ratios and suppression candidates",
            "status": "ready",
            "backend_routes": ["/api/noise-reduction/summary"]
        },
        {
            "id": "core_06",
            "name": "XAI and ML Transparency",
            "proof": "ML model card, ML findings, XAI explanations, manual training run",
            "status": "ready" if training.get("latest_runs") else "ready_model_card_pending_training",
            "backend_routes": ["/api/ml/model-card", "/api/xai/summary", "/api/ml/training/summary"]
        },
        {
            "id": "core_07",
            "name": "Storage and Cost Optimization",
            "proof": "Hot/warm/cold retention posture and index inventory",
            "status": "ready" if storage.get("security_index_count", 0) > 0 else "needs_storage_inventory",
            "backend_routes": ["/api/storage/cost-optimization/summary", "/api/lifecycle/summary"]
        },
        {
            "id": "core_08",
            "name": "Role-Based SOC Operations",
            "proof": "L1/L2/SOC Lead/Incident Commander/Executive API views",
            "status": "ready",
            "backend_routes": [
                "/api/roles/catalog",
                "/api/roles/view/soc_l1",
                "/api/roles/view/soc_l2",
                "/api/roles/view/soc_lead",
                "/api/roles/view/incident_commander",
                "/api/roles/view/executive_ciso"
            ]
        }
    ]

    result = {
        "schema_version": "raqeeb.demo.core_functions_summary.v1",
        "phase": "flight2b",
        "status": "ready",
        "generated_at": _rxdr_f2b_now(),
        "summary_counts": counts,
        "core_functions": functions,
        "demo_guidance": {
            "front_end_validation_later": True,
            "recommended_demo_flow": [
                "Run brute-force demo",
                "Open SOC Analyst L1 view",
                "Select alert and investigate",
                "Create case and evidence",
                "Create response action",
                "Switch to SOC Lead and approve",
                "Approve true/false-positive decision",
                "Show ML feedback and manual training run",
                "Show CISO value summary and storage posture"
            ]
        }
    }

    try:
        _rxdr_f2a_index("sec-reports-000001", _rxdr_f2b_id("CORE"), result)
    except Exception:
        pass

    return result

# ---------------------------------------------------------------------------
# End RXDR Flight 2B Role Views Pack
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# RXDR Flight 2C Clean Role Workflow Pack
# ---------------------------------------------------------------------------

from typing import Optional as _rxdr_f2c_Optional
import uuid as _rxdr_f2c_uuid
from datetime import datetime as _rxdr_f2c_datetime, timezone as _rxdr_f2c_timezone

try:
    from fastapi import Request as _rxdr_f2c_Request, Query as _rxdr_f2c_Query
except Exception:
    _rxdr_f2c_Request = None
    _rxdr_f2c_Query = None

def _rxdr_f2c_now():
    return _rxdr_f2c_datetime.now(_rxdr_f2c_timezone.utc).isoformat().replace("+00:00", "Z")

def _rxdr_f2c_id(prefix):
    return f"{prefix}-{_rxdr_f2c_uuid.uuid4().hex[:16]}"

def _rxdr_f2c_pg(sql, params=None, fetch=False):
    try:
        return _rxdr_f1b_pg_exec(sql, params=params or [], fetch=fetch)
    except Exception:
        return [] if fetch else []

def _rxdr_f2c_alerts():
    try:
        return _rxdr_f2b_alerts()
    except Exception:
        return []

def _rxdr_f2c_current_pending_reviews():
    rows = _rxdr_f2c_pg("""
        SELECT p.review_id, p.alert_id, p.case_id, p.rule_id, p.review_type,
               p.review_status, p.decision, p.label, p.requested_by, p.reviewed_by,
               p.reason, p.comment, p.created_at, p.updated_at
        FROM soc_lead_reviews p
        WHERE p.review_status='pending_review'
        AND NOT EXISTS (
            SELECT 1
            FROM soc_lead_reviews r
            WHERE r.alert_id=p.alert_id
              AND r.review_type=p.review_type
              AND r.created_at > p.created_at
              AND r.review_status IN ('approved','rejected')
        )
        ORDER BY p.created_at DESC
        LIMIT 100
    """, fetch=True)
    return rows or []

def _rxdr_f2c_has_pending(alert_id):
    rows = _rxdr_f2c_pg("""
        SELECT COUNT(*)::int AS count
        FROM soc_lead_reviews p
        WHERE p.alert_id=%s
          AND p.review_status='pending_review'
          AND NOT EXISTS (
              SELECT 1
              FROM soc_lead_reviews r
              WHERE r.alert_id=p.alert_id
                AND r.review_type=p.review_type
                AND r.created_at > p.created_at
                AND r.review_status IN ('approved','rejected')
          )
    """, [alert_id], fetch=True)
    return bool(rows and int(rows[0].get("count", 0)) > 0)

def _rxdr_f2c_upsert_workflow(alert_id, status, assigned_to=None):
    now = _rxdr_f2c_now()
    _rxdr_f2c_pg("""
        INSERT INTO alert_workflow_state(alert_id, status, assigned_to, updated_at, version)
        VALUES (%s, %s, %s, %s, 1)
        ON CONFLICT (alert_id)
        DO UPDATE SET
          status=EXCLUDED.status,
          assigned_to=COALESCE(EXCLUDED.assigned_to, alert_workflow_state.assigned_to),
          updated_at=EXCLUDED.updated_at,
          version=COALESCE(alert_workflow_state.version, 0) + 1
    """, [alert_id, status, assigned_to, now], fetch=False)

    return {
        "alert_id": alert_id,
        "status": status,
        "assigned_to": assigned_to,
        "updated_at": now
    }

def _rxdr_f2c_pending_actions():
    return _rxdr_f2c_pg("""
        SELECT action_id, case_id, playbook_id, action_type, title,
               status, requested_by, approved_by, approval_status,
               created_at, updated_at
        FROM response_actions
        WHERE status='pending_approval' OR approval_status='pending'
        ORDER BY created_at DESC
        LIMIT 100
    """, fetch=True) or []

def _rxdr_f2c_filter_queue(role):
    alerts = _rxdr_f2c_alerts()
    pending_ids = {r.get("alert_id") for r in _rxdr_f2c_current_pending_reviews()}

    for a in alerts:
        a["submitted_to_lead"] = a.get("alert_id") in pending_ids

    if role == "soc_l1":
        queue = alerts

    elif role == "soc_l2":
        queue = [
            a for a in alerts
            if a.get("status") == "escalated"
            or str(a.get("assigned_to") or "").startswith("l2")
        ]

    elif role == "soc_lead":
        queue = [
            a for a in alerts
            if a.get("submitted_to_lead")
            or a.get("status") == "escalated"
            or str(a.get("assigned_to") or "").startswith("l2")
        ]

    else:
        queue = []

    return queue

def _rxdr_f2c_counts():
    alerts = _rxdr_f2c_alerts()
    pending = _rxdr_f2c_current_pending_reviews()
    pending_ids = {r.get("alert_id") for r in pending}

    def norm(value):
        return str(value or "").strip().lower()

    def is_closed(a):
        status = norm(a.get("status"))
        raw_status = norm(a.get("raw_status"))
        lock = norm(a.get("lock") or a.get("lock_reason"))
        return (
            status in {"resolved", "closed", "closed_approved", "closed_false_positive", "false_positive"}
            or raw_status in {"resolved", "closed", "closed_approved", "closed_false_positive", "false_positive"}
            or "closed archive" in lock
        )

    l2 = [
        a for a in alerts
        if a.get("status") == "escalated"
        or str(a.get("assigned_to") or "").startswith("l2")
    ]

    escalated_to_l2 = [
        a for a in alerts
        if not is_closed(a)
        and a.get("alert_id") not in pending_ids
        and (
            norm(a.get("status")) == "escalated"
            or norm(a.get("raw_status")) == "escalated"
            or str(a.get("assigned_to") or a.get("assigned") or a.get("assignee") or "").startswith("l2")
        )
    ]

    return {
        "total_alerts": len(alerts),
        "l1_visible": len(alerts),
        "l2_visible": len(l2),
        "escalated_to_l2": len(escalated_to_l2),
        "l1_escalated_to_l2": len(escalated_to_l2),
        "pending_lead_reviews": len(pending),
        "pending_response_actions": len(_rxdr_f2c_pending_actions()),
    }

@app.get("/api/soc/role-workflow/queue")
async def rxdr_f2c_role_workflow_queue(role: str = "soc_l1"):
    role = role.strip().lower()

    if role not in ["soc_l1", "soc_l2", "soc_lead"]:
        return {
            "schema_version": "raqeeb.soc.role_workflow.queue.v1",
            "phase": "flight2c",
            "status": "error",
            "error": "invalid_role",
            "allowed_roles": ["soc_l1", "soc_l2", "soc_lead"]
        }

    payload = {
        "schema_version": "raqeeb.soc.role_workflow.queue.v1",
        "phase": "flight2c",
        "status": "ready",
        "generated_at": _rxdr_f2c_now(),
        "role": role,
        "counts": _rxdr_f2c_counts(),
        "allowed_roles": ["soc_l1", "soc_l2", "soc_lead"],
        "allowed_statuses": ["new", "investigating", "resolved"],
    }

    if role == "soc_lead":
        payload["queue"] = _rxdr_f2c_filter_queue(role)
        payload["pending_reviews"] = _rxdr_f2c_current_pending_reviews()
        payload["pending_response_actions"] = _rxdr_f2c_pending_actions()
        payload["actions"] = [
            "lead_assign_l1",
            "lead_assign_l2",
            "lead_set_investigating",
            "lead_approve_closure",
            "lead_approve_false_positive",
            "lead_reject_return"
        ]
    else:
        payload["queue"] = _rxdr_f2c_filter_queue(role)
        payload["pending_reviews"] = []
        payload["pending_response_actions"] = []
        payload["actions"] = [
            "set_investigating",
            "submit_resolved",
            "submit_false_positive"
        ]
        if role == "soc_l1":
            payload["actions"].append("escalate_to_l2")

    return payload

@app.post("/api/soc/role-workflow/alerts/{alert_id}/action")
async def rxdr_f2c_role_workflow_action(alert_id: str, request: _rxdr_f2c_Request):
    try:
        payload = await request.json()
    except Exception:
        payload = {}

    role = str(payload.get("role", "")).strip().lower()
    action = str(payload.get("action", "")).strip().lower()
    note = payload.get("note") or ""
    reason = payload.get("reason") or "analyst_decision"
    requested_by = payload.get("requested_by") or ("soc-lead-01" if role == "soc_lead" else "l1-analyst-01")
    reviewed_by = payload.get("reviewed_by") or "soc-lead-01"
    assignee = payload.get("assigned_to")

    if role not in ["soc_l1", "soc_l2", "soc_lead"]:
        return {
            "schema_version": "raqeeb.soc.role_workflow.action.v1",
            "status": "error",
            "error": "invalid_role",
            "allowed_roles": ["soc_l1", "soc_l2", "soc_lead"]
        }

    if role in ["soc_l1", "soc_l2"] and _rxdr_f2c_has_pending(alert_id):
        return {
            "schema_version": "raqeeb.soc.role_workflow.action.v1",
            "status": "blocked",
            "alert_id": alert_id,
            "reason": "submitted_to_soc_lead"
        }

    result = {
        "schema_version": "raqeeb.soc.role_workflow.action.v1",
        "phase": "flight2c",
        "status": "accepted",
        "alert_id": alert_id,
        "role": role,
        "action": action,
        "created_at": _rxdr_f2c_now(),
        "workflow": None,
        "review": None,
        "ml_feedback": None,
        "suppression_candidate": None
    }

    if action == "set_investigating" and role in ["soc_l1", "soc_l2"]:
        result["workflow"] = _rxdr_f2c_upsert_workflow(alert_id, "investigating", None)

    elif action == "escalate_to_l2" and role in ["soc_l1", "soc_lead"]:
        result["workflow"] = _rxdr_f2c_upsert_workflow(alert_id, "escalated", assignee or "l2-analyst-01")

    elif action == "submit_resolved" and role in ["soc_l1", "soc_l2"]:
        result["workflow"] = _rxdr_f2c_upsert_workflow(alert_id, "resolved", None)
        result["review"] = _rxdr_f1b_insert_review(
            alert_id=alert_id,
            case_id=payload.get("case_id"),
            rule_id=payload.get("rule_id") or "RXDR-RULE-0001",
            review_type="closure",
            requested_by=requested_by,
            reviewed_by=None,
            review_status="pending_review",
            decision="closure_requested",
            label="true_positive_candidate",
            reason=reason,
            comment=note or "Submitted for SOC Lead closure review."
        )

    elif action == "submit_false_positive" and role in ["soc_l1", "soc_l2"]:
        result["workflow"] = _rxdr_f2c_upsert_workflow(alert_id, "resolved", None)
        result["review"] = _rxdr_f1b_insert_review(
            alert_id=alert_id,
            case_id=payload.get("case_id"),
            rule_id=payload.get("rule_id") or "RXDR-RULE-0001",
            review_type="false_positive",
            requested_by=requested_by,
            reviewed_by=None,
            review_status="pending_review",
            decision="false_positive_recommended",
            label="false_positive_candidate",
            reason=reason,
            comment=note or "Submitted as false positive candidate."
        )

    elif action == "lead_assign_l1" and role == "soc_lead":
        result["workflow"] = _rxdr_f2c_upsert_workflow(alert_id, "assigned", assignee or "l1-analyst-01")

    elif action == "lead_assign_l2" and role == "soc_lead":
        result["workflow"] = _rxdr_f2c_upsert_workflow(alert_id, "escalated", assignee or "l2-analyst-01")

    elif action == "lead_set_investigating" and role == "soc_lead":
        result["workflow"] = _rxdr_f2c_upsert_workflow(alert_id, "investigating", assignee)

    elif action == "lead_approve_closure" and role == "soc_lead":
        result["workflow"] = _rxdr_f2c_upsert_workflow(alert_id, "resolved", assignee)
        result["review"] = _rxdr_f1b_insert_review(
            alert_id=alert_id,
            case_id=payload.get("case_id"),
            rule_id=payload.get("rule_id") or "RXDR-RULE-0001",
            review_type="closure",
            requested_by=payload.get("requested_by") or "analyst",
            reviewed_by=reviewed_by,
            review_status="approved",
            decision="closure_approved",
            label="true_positive",
            reason=reason,
            comment=note or "SOC Lead approved closure."
        )
        result["ml_feedback"] = _rxdr_f1b_insert_ml_feedback(
            alert_id=alert_id,
            analyst_label="true_positive",
            source_review_id=result["review"]["review_id"],
            approved_by=reviewed_by,
            reason=reason,
            comment=note or "True positive approved.",
            case_id=payload.get("case_id"),
            rule_id=payload.get("rule_id") or "RXDR-RULE-0001"
        )

    elif action == "lead_approve_false_positive" and role == "soc_lead":
        result["workflow"] = _rxdr_f2c_upsert_workflow(alert_id, "resolved", assignee)
        result["review"] = _rxdr_f1b_insert_review(
            alert_id=alert_id,
            case_id=payload.get("case_id"),
            rule_id=payload.get("rule_id") or "RXDR-RULE-0001",
            review_type="false_positive",
            requested_by=payload.get("requested_by") or "analyst",
            reviewed_by=reviewed_by,
            review_status="approved",
            decision="false_positive_approved",
            label="false_positive",
            reason=reason,
            comment=note or "SOC Lead approved false positive."
        )
        result["ml_feedback"] = _rxdr_f1b_insert_ml_feedback(
            alert_id=alert_id,
            analyst_label="false_positive",
            source_review_id=result["review"]["review_id"],
            approved_by=reviewed_by,
            reason=reason,
            comment=note or "False positive approved.",
            case_id=payload.get("case_id"),
            rule_id=payload.get("rule_id") or "RXDR-RULE-0001"
        )
        result["suppression_candidate"] = _rxdr_f1b_insert_suppression_candidate(
            alert_id=alert_id,
            rule_id=payload.get("rule_id") or "RXDR-RULE-0001",
            reason=reason,
            proposed_by=payload.get("requested_by") or "analyst",
            approved_by=reviewed_by
        )

    elif action == "lead_reject_return" and role == "soc_lead":
        result["workflow"] = _rxdr_f2c_upsert_workflow(alert_id, "investigating", assignee or "l1-analyst-01")
        result["review"] = _rxdr_f1b_insert_review(
            alert_id=alert_id,
            case_id=payload.get("case_id"),
            rule_id=payload.get("rule_id") or "RXDR-RULE-0001",
            review_type=payload.get("review_type") or "closure",
            requested_by=payload.get("requested_by") or "analyst",
            reviewed_by=reviewed_by,
            review_status="rejected",
            decision="returned_to_investigation",
            label="needs_more_investigation",
            reason=reason,
            comment=note or "Returned to analyst for more investigation."
        )

    else:
        return {
            "schema_version": "raqeeb.soc.role_workflow.action.v1",
            "phase": "flight2c",
            "status": "error",
            "alert_id": alert_id,
            "role": role,
            "action": action,
            "error": "action_not_allowed"
        }

    try:
        _rxdr_f2a_index("sec-governance-000001", _rxdr_f2c_id("ROLEACT"), result)
    except Exception:
        pass

    return result

# ---------------------------------------------------------------------------
# End RXDR Flight 2C Clean Role Workflow Pack
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# RXDR Case Governance Final Pack
# Auto-case on SOC Lead submission, baseline evidence, resolved view,
# selected-alert context, soft response-governance gating.
# ---------------------------------------------------------------------------

import re as _rxdr_case_re
import uuid as _rxdr_case_uuid
import json as _rxdr_case_json
from datetime import datetime as _rxdr_case_datetime, timezone as _rxdr_case_timezone

def _rxdr_case_now():
    return _rxdr_case_datetime.now(_rxdr_case_timezone.utc).isoformat().replace("+00:00", "Z")

def _rxdr_case_id(prefix):
    return f"{prefix}-{_rxdr_case_uuid.uuid4().hex[:16]}"

def _rxdr_case_pg(sql, params=None, fetch=False):
    try:
        return _rxdr_f1b_pg_exec(sql, params=params or [], fetch=fetch)
    except Exception:
        return [] if fetch else []

def _rxdr_case_cols(table):
    rows = _rxdr_case_pg(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema='public' AND table_name=%s
        """,
        [table],
        fetch=True
    )
    return {r["column_name"] for r in rows or []}

def _rxdr_case_insert_dynamic(table, values):
    cols = _rxdr_case_cols(table)
    usable = {k: v for k, v in values.items() if k in cols}
    if not usable:
        return False

    names = list(usable.keys())
    placeholders = ",".join(["%s"] * len(names))
    sql = f"INSERT INTO {table} ({','.join(names)}) VALUES ({placeholders})"
    _rxdr_case_pg(sql, [usable[n] for n in names], fetch=False)
    return True

def _rxdr_case_update_dynamic(table, key_col, key_val, values):
    cols = _rxdr_case_cols(table)
    usable = {k: v for k, v in values.items() if k in cols}
    if not usable or key_col not in cols:
        return False

    assigns = ",".join([f"{k}=%s" for k in usable])
    sql = f"UPDATE {table} SET {assigns} WHERE {key_col}=%s"
    _rxdr_case_pg(sql, list(usable.values()) + [key_val], fetch=False)
    return True

def _rxdr_case_bootstrap():
    try:
        _rxdr_f1b_bootstrap_tables()
    except Exception:
        pass

    _rxdr_case_pg("""
    CREATE TABLE IF NOT EXISTS soc_lead_return_notes (
        note_id TEXT PRIMARY KEY,
        alert_id TEXT NOT NULL,
        case_id TEXT,
        returned_to TEXT NOT NULL,
        returned_by TEXT NOT NULL,
        reason TEXT,
        comment TEXT,
        created_at TIMESTAMPTZ NOT NULL
    );
    """)
    _rxdr_case_pg("CREATE INDEX IF NOT EXISTS idx_soc_lead_return_notes_alert ON soc_lead_return_notes(alert_id);")

def _rxdr_case_find_case(alert_id):
    """
    Return an explicit Case & Evidence case for an alert.

    Workflow-only rows created by SOC submit/approval are intentionally ignored.
    """
    alert_id = str(alert_id or "").strip()

    if not alert_id:
        return None

    try:
        rows = _rxdr_case_pg("""
            SELECT
                c.case_id,
                c.status,
                c.assigned_to,
                c.severity,
                c.title,
                c.priority,
                c.source_alert_id,
                c.created_at,
                c.updated_at,
                c.version,
                COALESCE(c.explicit_case, false) AS explicit_case
            FROM case_workflow_state c
            JOIN case_alerts ca
              ON ca.case_id = c.case_id
            WHERE ca.alert_id = %s
              AND COALESCE(c.explicit_case, false) = true
            ORDER BY c.updated_at DESC NULLS LAST, c.created_at DESC NULLS LAST
            LIMIT 1;
        """, [alert_id], fetch=True)

        if rows:
            row = rows[0]
            row["workflow_only"] = False
            return row

        return None

    except Exception as e:
        print("RXDR explicit case find warning:", alert_id, e)
        return None


def _rxdr_case_evidence_count(case_id):
    rows = _rxdr_case_pg(
        "SELECT COUNT(*)::int AS count FROM case_evidence WHERE case_id=%s",
        [case_id],
        fetch=True
    )
    return int(rows[0]["count"]) if rows else 0

def _rxdr_case_latest_return_note(alert_id):
    rows = _rxdr_case_pg(
        """
        SELECT note_id, alert_id, case_id, returned_to, returned_by, reason, comment, created_at
        FROM soc_lead_return_notes
        WHERE alert_id=%s
        ORDER BY created_at DESC
        LIMIT 1
        """,
        [alert_id],
        fetch=True
    )
    return rows[0] if rows else None

def _rxdr_case_get_workflow(alert_id):
    rows = _rxdr_case_pg(
        """
        SELECT alert_id, status, assigned_to, updated_at, version
        FROM alert_workflow_state
        WHERE alert_id=%s
        LIMIT 1
        """,
        [alert_id],
        fetch=True
    )
    return rows[0] if rows else None

def _rxdr_case_get_reviews(alert_id):
    return _rxdr_case_pg(
        """
        SELECT review_id, alert_id, case_id, rule_id, review_type, review_status,
               decision, label, requested_by, reviewed_by, reason, comment,
               created_at, updated_at
        FROM soc_lead_reviews
        WHERE alert_id=%s
        ORDER BY created_at DESC
        LIMIT 20
        """,
        [alert_id],
        fetch=True
    ) or []

def _rxdr_case_get_evidence(case_id):
    if not case_id:
        return []
    return _rxdr_case_pg(
        """
        SELECT *
        FROM case_evidence
        WHERE case_id=%s
        ORDER BY created_at DESC NULLS LAST
        LIMIT 20
        """,
        [case_id],
        fetch=True
    ) or []

def _rxdr_case_ensure_case(alert_id, requested_by="analyst", status="pending_lead_review", reason="governance_submission", comment=None):
    _rxdr_case_bootstrap()

    existing = _rxdr_case_find_case(alert_id)
    now = _rxdr_case_now()

    if existing:
        _rxdr_case_update_dynamic(
            "case_workflow_state",
            "case_id",
            existing,
            {
                "status": status,
                "updated_at": now,
            }
        )
        case_id = existing
        created = False
    else:
        case_id = _rxdr_case_id("CASE")
        created = True

        _rxdr_case_insert_dynamic(
            "case_workflow_state",
            {
                "case_id": case_id,
                "status": status,
                "assigned_to": requested_by,
                "severity": "high",
                "title": f"Investigation for {alert_id}",
                "priority": "P2",
                "source_alert_id": alert_id,
                "created_at": now,
                "updated_at": now,
            }
        )

        _rxdr_case_insert_dynamic(
            "case_alerts",
            {
                "case_id": case_id,
                "alert_id": alert_id,
                "relationship": "primary_alert",
                "created_at": now,
            }
        )

    evidence_payload = {
        "alert_id": alert_id,
        "case_id": case_id,
        "evidence_source": "auto_baseline",
        "reason": reason,
        "comment": comment or "Baseline evidence auto-attached during SOC Lead submission.",
        "created_by": requested_by,
        "created_at": now,
    }

    # Always attach baseline evidence when auto-ensuring during submission.
    # Dynamic insert adapts to the current schema.
    _rxdr_case_insert_dynamic(
        "case_evidence",
        {
            "evidence_id": _rxdr_case_id("EVD"),
            "case_id": case_id,
            "alert_id": alert_id,
            "evidence_type": "auto_baseline",
            "title": "Baseline alert evidence",
            "description": _rxdr_case_json.dumps(evidence_payload),
            "content": _rxdr_case_json.dumps(evidence_payload),
            "created_by": requested_by,
            "created_at": now,
        }
    )

    # Attach newly created case_id to pending reviews and ML feedback where missing.
    _rxdr_case_pg(
        """
        UPDATE soc_lead_reviews
        SET case_id=%s, updated_at=%s
        WHERE alert_id=%s AND (case_id IS NULL OR case_id='')
        """,
        [case_id, now, alert_id],
        fetch=False
    )

    _rxdr_case_pg(
        """
        UPDATE ml_feedback_queue
        SET case_id=%s
        WHERE alert_id=%s AND (case_id IS NULL OR case_id='')
        """,
        [case_id, alert_id],
        fetch=False
    )

    try:
        _rxdr_f2a_index(
            "sec-evidence-000001",
            _rxdr_case_id("CASEEVD"),
            {
                "schema_version": "raqeeb.case.auto_evidence.v1",
                "case_id": case_id,
                "alert_id": alert_id,
                "created": created,
                "status": status,
                "reason": reason,
                "comment": comment,
                "created_at": now,
            }
        )
    except Exception:
        pass

    return {
        "case_id": case_id,
        "created": created,
        "status": status,
        "evidence_count": _rxdr_case_evidence_count(case_id),
    }

def _rxdr_case_record_return(alert_id, case_id, returned_to, returned_by, reason, comment):
    _rxdr_case_bootstrap()
    now = _rxdr_case_now()
    note_id = _rxdr_case_id("RETNOTE")

    _rxdr_case_pg(
        """
        INSERT INTO soc_lead_return_notes
        (note_id, alert_id, case_id, returned_to, returned_by, reason, comment, created_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """,
        [note_id, alert_id, case_id, returned_to, returned_by, reason, comment, now],
        fetch=False
    )

    _rxdr_case_insert_dynamic(
        "case_evidence",
        {
            "evidence_id": _rxdr_case_id("EVD"),
            "case_id": case_id,
            "alert_id": alert_id,
            "evidence_type": "soc_lead_return_note",
            "title": "SOC Lead return note",
            "description": comment,
            "content": comment,
            "created_by": returned_by,
            "created_at": now,
        }
    )

    return {
        "note_id": note_id,
        "alert_id": alert_id,
        "case_id": case_id,
        "returned_to": returned_to,
        "returned_by": returned_by,
        "reason": reason,
        "comment": comment,
        "created_at": now,
    }

@app.middleware("http")
async def rxdr_case_governance_middleware(request, call_next):
    path = str(request.url.path)
    method = str(request.method).upper()

    body_payload = {}
    alert_id = None

    if method == "POST" and path.startswith("/api/soc/role-workflow/alerts/") and path.endswith("/action"):
        try:
            raw = await request.body()
            body_payload = _rxdr_case_json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            body_payload = {}

        m = _rxdr_case_re.search(r"/api/soc/role-workflow/alerts/([^/]+)/action", path)
        if m:
            alert_id = m.group(1)

    response = await call_next(request)

    try:
        if alert_id and response.status_code < 400:
            action = str(body_payload.get("action", "")).strip().lower()
            role = str(body_payload.get("role", "")).strip().lower()
            note = body_payload.get("note") or ""
            reason = body_payload.get("reason") or "workflow_action"
            requested_by = body_payload.get("requested_by") or ("l2-analyst-01" if role == "soc_l2" else "l1-analyst-01")
            reviewed_by = body_payload.get("reviewed_by") or "soc-lead-01"

            if action in ["submit_resolved", "submit_false_positive"]:
                _rxdr_case_ensure_case(
                    alert_id=alert_id,
                    requested_by=requested_by,
                    status="pending_lead_review",
                    reason=reason,
                    comment=note or f"{action} submitted to SOC Lead."
                )

            elif action in ["lead_approve_closure", "lead_approve_false_positive"]:
                final_status = "closed_false_positive" if action == "lead_approve_false_positive" else "closed_approved"
                _rxdr_case_ensure_case(
                    alert_id=alert_id,
                    requested_by=reviewed_by,
                    status=final_status,
                    reason=reason,
                    comment=note or f"{action} approved by SOC Lead."
                )

            elif action == "lead_reject_return":
                assigned_to = body_payload.get("assigned_to") or "l1-analyst-01"
                case_info = _rxdr_case_ensure_case(
                    alert_id=alert_id,
                    requested_by=reviewed_by,
                    status="returned_to_investigation",
                    reason=reason,
                    comment=note or "Returned by SOC Lead for more investigation."
                )
                _rxdr_case_record_return(
                    alert_id=alert_id,
                    case_id=case_info["case_id"],
                    returned_to=assigned_to,
                    returned_by=reviewed_by,
                    reason=reason,
                    comment=note or "Returned by SOC Lead for more investigation."
                )
    except Exception as exc:
        # Middleware must not break the main SOC workflow.
        print("RXDR case governance middleware warning:", str(exc))

    return response

@app.get("/api/cases/by-alert/{alert_id}")
async def rxdr_case_by_alert(alert_id: str):
    _rxdr_case_bootstrap()
    case_id = _rxdr_case_find_case(alert_id)
    workflow = _rxdr_case_get_workflow(alert_id)
    reviews = _rxdr_case_get_reviews(alert_id)
    return_note = _rxdr_case_latest_return_note(alert_id)

    if not case_id:
        return {
            "schema_version": "raqeeb.case.by_alert.v1",
            "status": "no_case",
            "alert_id": alert_id,
            "case_exists": False,
            "message": "No linked case exists yet. Create or link a case before requesting a response action.",
            "workflow": workflow,
            "reviews": reviews,
            "latest_return_note": return_note,
            "evidence": [],
            "evidence_count": 0,
        }

    evidence = _rxdr_case_get_evidence(case_id)

    rows = _rxdr_case_pg(
        "SELECT * FROM case_workflow_state WHERE case_id=%s LIMIT 1",
        [case_id],
        fetch=True
    )

    return {
        "schema_version": "raqeeb.case.by_alert.v1",
        "status": "ready",
        "alert_id": alert_id,
        "case_exists": True,
        "case_id": case_id,
        "case": rows[0] if rows else {"case_id": case_id},
        "workflow": workflow,
        "reviews": reviews,
        "latest_return_note": return_note,
        "evidence": evidence,
        "evidence_count": len(evidence),
    }

def _rxdr_selected_alert_os_url():
    try:
        import os
        value = globals().get("OPENSEARCH_URL") or os.getenv("OPENSEARCH_URL", "http://opensearch:9200")
        return str(value).rstrip("/")
    except Exception:
        return "http://opensearch:9200"


def _rxdr_selected_alert_identifiers(alert_id, alert_doc=None):
    ids = set()

    def add(value):
        value = str(value or "").strip()
        if value:
            ids.add(value)

    add(alert_id)

    if isinstance(alert_doc, dict):
        add(alert_doc.get("_id"))
        add(alert_doc.get("alert_id"))
        add(alert_doc.get("display_id"))
        add(alert_doc.get("raw_alert_id"))

    return sorted(ids)


def _rxdr_selected_alert_search(index, identifiers, source_fields=None, sort_latest=True):
    if not identifiers:
        return {}

    try:
        import requests

        should = []
        for value in identifiers:
            should.extend([
                {"ids": {"values": [value]}},
                {"term": {"alert_id.keyword": value}},
                {"term": {"display_id.keyword": value}},
                {"term": {"raw_alert_id.keyword": value}},
            ])

        body = {
            "size": 1,
            "query": {
                "bool": {
                    "should": should,
                    "minimum_should_match": 1,
                }
            },
        }

        if source_fields:
            body["_source"] = source_fields

        if sort_latest:
            body["sort"] = [{"@timestamp": {"order": "desc", "unmapped_type": "date"}}]

        response = requests.post(
            f"{_rxdr_selected_alert_os_url()}/{index}/_search",
            json=body,
            timeout=5,
        )
        response.raise_for_status()

        hits = response.json().get("hits", {}).get("hits", [])
        if not hits:
            return {}

        hit = hits[0]
        src = hit.get("_source") or {}
        if not isinstance(src, dict):
            return {}

        src.setdefault("_id", hit.get("_id"))
        return src

    except Exception:
        return {}


def _rxdr_selected_alert_load_alert(alert_id):
    fields = [
        "alert_id",
        "display_id",
        "raw_alert_id",
        "@timestamp",
        "timestamp",
        "status",
        "workflow_status",
        "raw_status",
        "assigned_to",
        "assigned",
        "assignee",
        "queue",
        "owner_queue",
        "severity",
        "risk_score",
        "risk_band",
        "risk_level",
        "priority",
        "risk_formula_version",
        "risk_components",
        "ml",
        "xai_summary",
        "risk_explanation",
        "top_risk_drivers",
        "rule_id",
        "rule_name",
        "mitre",
        "host",
        "user",
        "source",
        "event",
        "demo_run_id",
        "data_origin",
        "event_count",
        "event_ids",
        "latest_event_id",
        "dedupe_key",
        "correlation_scope",
        "detection_id",
        "routing",
        "workflow",
        "authoritative_workflow",
    ]

    return _rxdr_selected_alert_search(
        "sec-alerts-000001",
        _rxdr_selected_alert_identifiers(alert_id),
        source_fields=fields,
        sort_latest=True,
    )


def _rxdr_selected_alert_load_related(index, alert_id, alert_doc):
    fields = [
        "alert_id",
        "display_id",
        "risk_id",
        "xai_id",
        "risk_score",
        "risk_band",
        "risk_level",
        "severity",
        "priority",
        "risk_formula_version",
        "risk_components",
        "components",
        "ml",
        "xai_summary",
        "risk_explanation",
        "top_risk_drivers",
        "@timestamp",
    ]

    return _rxdr_selected_alert_search(
        index,
        _rxdr_selected_alert_identifiers(alert_id, alert_doc),
        source_fields=fields,
        sort_latest=True,
    )


def _rxdr_selected_alert_risk_context(alert_doc, risk_doc, xai_doc):
    alert_doc = alert_doc or {}
    risk_doc = risk_doc or {}
    xai_doc = xai_doc or {}

    def pick(key, default=None):
        for src in (alert_doc, risk_doc, xai_doc):
            if isinstance(src, dict) and src.get(key) not in (None, ""):
                return src.get(key)
        return default

    return {
        "risk_score": pick("risk_score"),
        "risk_band": pick("risk_band"),
        "risk_level": pick("risk_level"),
        "severity": pick("severity"),
        "priority": pick("priority"),
        "risk_formula_version": pick("risk_formula_version"),
        "risk_components": pick("risk_components", {}) or pick("components", {}) or {},
        "ml": pick("ml", {}) or {},
        "xai_summary": pick("xai_summary", ""),
        "risk_explanation": pick("risk_explanation", []) or [],
        "top_risk_drivers": pick("top_risk_drivers", []) or [],
    }

@app.get("/api/selected-alert/context")
async def rxdr_selected_alert_context(alert_id: str):
    alert_doc = _rxdr_selected_alert_load_alert(alert_id)
    risk_doc = _rxdr_selected_alert_load_related("sec-risk-000001", alert_id, alert_doc)
    xai_doc = _rxdr_selected_alert_load_related("sec-xai-000001", alert_id, alert_doc)
    risk_context = _rxdr_selected_alert_risk_context(alert_doc, risk_doc, xai_doc)

    case_ctx = await rxdr_case_by_alert(alert_id)

    return {
        "schema_version": "raqeeb.selected_alert.context.v1",
        "status": "ready",
        "alert_id": alert_id,
        "display_id": alert_doc.get("display_id") or alert_id,
        "raw_alert_id": alert_doc.get("alert_id") or alert_doc.get("_id"),
        "generated_at": _rxdr_case_now(),
        "alert": alert_doc,
        "risk_context": risk_context,
        "risk_document": risk_doc,
        "xai_context": xai_doc,
        "case_context": case_ctx,
        "response_governance": await rxdr_response_recommendations_by_alert(alert_id),
    }

@app.get("/api/response/recommendations/by-alert/{alert_id}")
async def rxdr_response_recommendations_by_alert(alert_id: str):
    case_id = _rxdr_case_find_case(alert_id)

    if not case_id:
        return {
            "schema_version": "raqeeb.response.recommendations.by_alert.v1",
            "status": "case_required",
            "alert_id": alert_id,
            "case_exists": False,
            "message": "Create or link a case to request a response action.",
            "recommended_playbooks": [],
        }

    return {
        "schema_version": "raqeeb.response.recommendations.by_alert.v1",
        "status": "ready",
        "alert_id": alert_id,
        "case_exists": True,
        "case_id": case_id,
        "message": "Case linked. Response actions can be requested with SOC Lead approval.",
        "recommended_playbooks": [
            {
                "playbook_id": "PBK-disable-user-session",
                "title": "Disable suspicious user session",
                "risk": "medium",
                "approval_required": True
            },
            {
                "playbook_id": "PBK-block-source-ip",
                "title": "Block source IP at firewall",
                "risk": "medium",
                "approval_required": True
            },
            {
                "playbook_id": "PBK-isolate-host",
                "title": "Isolate affected endpoint",
                "risk": "high",
                "approval_required": True
            }
        ],
    }

@app.get("/api/soc/lead/resolved")
async def rxdr_soc_lead_resolved():
    _rxdr_case_bootstrap()

    rows = _rxdr_case_pg(
        """
        SELECT r.review_id, r.alert_id, r.case_id, r.rule_id, r.review_type,
               r.review_status, r.decision, r.label, r.requested_by, r.reviewed_by,
               r.reason, r.comment, r.created_at, r.updated_at
        FROM soc_lead_reviews r
        WHERE r.review_status='approved'
        ORDER BY r.created_at DESC
        LIMIT 100
        """,
        fetch=True
    ) or []

    tp = [r for r in rows if r.get("label") == "true_positive"]
    fp = [r for r in rows if r.get("label") == "false_positive"]

    return {
        "schema_version": "raqeeb.soc.lead.resolved.v1",
        "status": "ready",
        "generated_at": _rxdr_case_now(),
        "total_resolved": len(rows),
        "true_positive_approved": len(tp),
        "false_positive_approved": len(fp),
        "resolved": rows,
    }

# ---------------------------------------------------------------------------
# End RXDR Case Governance Final Pack
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# RXDR Case Evidence Registry Fix
# Durable baseline evidence registry for auto-created/linked cases.
# ---------------------------------------------------------------------------

def _rxdr_case_registry_bootstrap():
    try:
        _rxdr_case_bootstrap()
    except Exception:
        pass

    _rxdr_case_pg("""
    CREATE TABLE IF NOT EXISTS case_evidence_registry (
        evidence_id TEXT PRIMARY KEY,
        case_id TEXT NOT NULL,
        alert_id TEXT NOT NULL,
        evidence_type TEXT NOT NULL,
        title TEXT NOT NULL,
        description TEXT,
        created_by TEXT,
        created_at TIMESTAMPTZ NOT NULL
    );
    """)
    _rxdr_case_pg("CREATE INDEX IF NOT EXISTS idx_case_evidence_registry_case ON case_evidence_registry(case_id);")
    _rxdr_case_pg("CREATE INDEX IF NOT EXISTS idx_case_evidence_registry_alert ON case_evidence_registry(alert_id);")

def _rxdr_case_registry_count(case_id):
    _rxdr_case_registry_bootstrap()
    rows = _rxdr_case_pg(
        "SELECT COUNT(*)::int AS count FROM case_evidence_registry WHERE case_id=%s",
        [case_id],
        fetch=True
    )
    return int(rows[0]["count"]) if rows else 0

def _rxdr_case_registry_insert(case_id, alert_id, evidence_type, title, description, created_by):
    _rxdr_case_registry_bootstrap()
    evidence_id = _rxdr_case_id("EVD")
    now = _rxdr_case_now()

    doc = {
        "evidence_id": evidence_id,
        "case_id": case_id,
        "alert_id": alert_id,
        "evidence_type": evidence_type,
        "title": title,
        "description": description,
        "created_by": created_by,
        "created_at": now,
    }

    _rxdr_case_pg(
        """
        INSERT INTO case_evidence_registry
        (evidence_id, case_id, alert_id, evidence_type, title, description, created_by, created_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (evidence_id) DO NOTHING
        """,
        [
            evidence_id,
            case_id,
            alert_id,
            evidence_type,
            title,
            description,
            created_by,
            now,
        ],
        fetch=False
    )

    try:
        _rxdr_f2a_index(
            "sec-evidence-000001",
            evidence_id,
            {
                "schema_version": "raqeeb.case.evidence_registry.v1",
                **doc
            }
        )
    except Exception:
        pass

    return doc

# Preserve earlier helpers, then override with registry-aware versions.
try:
    _rxdr_case_ensure_case_v1 = _rxdr_case_ensure_case
except Exception:
    _rxdr_case_ensure_case_v1 = None

try:
    _rxdr_case_get_evidence_v1 = _rxdr_case_get_evidence
except Exception:
    _rxdr_case_get_evidence_v1 = None

try:
    _rxdr_case_evidence_count_v1 = _rxdr_case_evidence_count
except Exception:
    _rxdr_case_evidence_count_v1 = None

try:
    _rxdr_case_record_return_v1 = _rxdr_case_record_return
except Exception:
    _rxdr_case_record_return_v1 = None

def _rxdr_case_get_evidence(case_id):
    _rxdr_case_registry_bootstrap()

    legacy = []
    if _rxdr_case_get_evidence_v1:
        try:
            legacy = _rxdr_case_get_evidence_v1(case_id) or []
        except Exception:
            legacy = []

    registry = _rxdr_case_pg(
        """
        SELECT evidence_id, case_id, alert_id, evidence_type, title,
               description, created_by, created_at
        FROM case_evidence_registry
        WHERE case_id=%s
        ORDER BY created_at DESC
        LIMIT 50
        """,
        [case_id],
        fetch=True
    ) or []

    # Registry evidence first because it is normalized and demo-safe.
    return registry + legacy

def _rxdr_case_evidence_count(case_id):
    try:
        return len(_rxdr_case_get_evidence(case_id))
    except Exception:
        return _rxdr_case_registry_count(case_id)

def _rxdr_case_ensure_case(alert_id, requested_by="analyst", status="pending_lead_review", reason="governance_submission", comment=None):
    """
    Workflow-only ensure function.

    This function is used by SOC workflow submit/approval middleware.
    It must NOT create or attach Case & Evidence cases.

    Explicit case creation is handled only by:
      POST /api/cases/from-alert/{alert_id}
    """
    from datetime import datetime, timezone

    alert_id = str(alert_id or "").strip()
    requested_by = str(requested_by or "analyst").strip()
    status = str(status or "pending_lead_review").strip()

    if not alert_id:
        return {}

    case_id = _case_id_from_alert(alert_id)
    now = datetime.now(timezone.utc)

    assigned_to = requested_by
    if not assigned_to or assigned_to == "analyst":
        assigned_to = "l1-analyst-01"

    title = f"Investigation for {alert_id}"

    try:
        with _pg_connect() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    ALTER TABLE case_workflow_state
                    ADD COLUMN IF NOT EXISTS explicit_case boolean NOT NULL DEFAULT false;
                """)

                cur.execute(
                    """
                    INSERT INTO case_workflow_state (
                        case_id,
                        status,
                        assigned_to,
                        severity,
                        created_at,
                        updated_at,
                        title,
                        priority,
                        source_alert_id,
                        version,
                        explicit_case
                    )
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,1,false)
                    ON CONFLICT (case_id) DO UPDATE SET
                        status = EXCLUDED.status,
                        assigned_to = EXCLUDED.assigned_to,
                        updated_at = EXCLUDED.updated_at,
                        source_alert_id = EXCLUDED.source_alert_id,
                        explicit_case = COALESCE(case_workflow_state.explicit_case, false),
                        version = COALESCE(case_workflow_state.version, 0) + 1
                    RETURNING
                        case_id,
                        status,
                        assigned_to,
                        created_at,
                        updated_at,
                        source_alert_id,
                        explicit_case;
                    """,
                    (
                        case_id,
                        status,
                        assigned_to,
                        "medium",
                        now,
                        now,
                        title,
                        "medium",
                        alert_id,
                    ),
                )

                cols = [d[0] for d in cur.description]
                row = dict(zip(cols, cur.fetchone()))

            conn.commit()

        return {
            "case_id": row.get("case_id"),
            "alert_id": alert_id,
            "source_alert_id": row.get("source_alert_id"),
            "status": row.get("status"),
            "assigned_to": row.get("assigned_to"),
            "explicit_case": bool(row.get("explicit_case")),
            "workflow_only": True,
        }

    except Exception as e:
        print("RXDR workflow-only ensure warning:", alert_id, e)
        return {
            "case_id": case_id,
            "alert_id": alert_id,
            "status": status,
            "assigned_to": assigned_to,
            "explicit_case": False,
            "workflow_only": True,
            "warning": str(e),
        }


def _rxdr_case_record_return(alert_id, case_id, returned_to, returned_by, reason, comment):
    if _rxdr_case_record_return_v1:
        try:
            result = _rxdr_case_record_return_v1(
                alert_id=alert_id,
                case_id=case_id,
                returned_to=returned_to,
                returned_by=returned_by,
                reason=reason,
                comment=comment
            )
        except Exception:
            result = None
    else:
        result = None

    _rxdr_case_registry_insert(
        case_id=case_id,
        alert_id=alert_id,
        evidence_type="soc_lead_return_note",
        title="SOC Lead return note",
        description=comment or "Returned by SOC Lead for more investigation.",
        created_by=returned_by
    )

    return result or {
        "alert_id": alert_id,
        "case_id": case_id,
        "returned_to": returned_to,
        "returned_by": returned_by,
        "reason": reason,
        "comment": comment,
        "created_at": _rxdr_case_now(),
    }

@app.post("/api/cases/evidence/backfill")
async def rxdr_case_evidence_registry_backfill():
    _rxdr_case_registry_bootstrap()

    rows = _rxdr_case_pg(
        """
        SELECT c.case_id,
               COALESCE(c.source_alert_id, ca.alert_id) AS alert_id,
               c.status,
               c.assigned_to,
               c.title
        FROM case_workflow_state c
        LEFT JOIN case_alerts ca ON c.case_id=ca.case_id
        ORDER BY c.created_at DESC NULLS LAST
        LIMIT 200
        """,
        fetch=True
    ) or []

    created = []

    for r in rows:
        case_id = r.get("case_id")
        alert_id = r.get("alert_id")

        if not case_id or not alert_id:
            continue

        if _rxdr_case_registry_count(case_id) == 0:
            created.append(
                _rxdr_case_registry_insert(
                    case_id=case_id,
                    alert_id=alert_id,
                    evidence_type="auto_baseline_backfill",
                    title="Backfilled baseline alert evidence",
                    description=f"Backfilled baseline evidence for linked alert {alert_id}.",
                    created_by="system-backfill"
                )
            )

    return {
        "schema_version": "raqeeb.case.evidence_backfill.v1",
        "status": "ready",
        "created_count": len(created),
        "created": created[:20],
    }

# ---------------------------------------------------------------------------
# End RXDR Case Evidence Registry Fix
# ---------------------------------------------------------------------------


# ============================================================
# RXDR Workflow Polish Chunk 1
# - default L1 assignment
# - pending_lead_review semantics
# - case governance context
# - duplicate-case archive
# - completed history endpoint
# ============================================================

import json as _rxdr_polish_json
import uuid as _rxdr_polish_uuid
from datetime import datetime as _rxdr_polish_datetime, timezone as _rxdr_polish_timezone

try:
    import requests as _rxdr_polish_requests
except Exception:
    _rxdr_polish_requests = None


def _rxdr_polish_now():
    return _rxdr_polish_datetime.now(_rxdr_polish_timezone.utc).isoformat()


def _rxdr_polish_pg():
    if "_rxdr_case_pg" in globals():
        return _rxdr_case_pg()
    if "_rxdr_f1b_pg_conn" in globals():
        return _rxdr_f1b_pg_conn()
    raise RuntimeError("No RXDR PostgreSQL helper available")


def _rxdr_polish_bootstrap():
    try:
        conn = _rxdr_polish_pg()
        cur = conn.cursor()

        cur.execute("""
        CREATE TABLE IF NOT EXISTS case_archives (
            archive_id TEXT PRIMARY KEY,
            case_id TEXT NOT NULL,
            archived_by TEXT,
            reason TEXT,
            archived_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """)

        cur.execute("""
        UPDATE case_workflow_state
        SET assigned_to = 'l1-analyst-01',
            updated_at = NOW()
        WHERE assigned_to IS NULL OR assigned_to = '' OR assigned_to = 'unassigned';
        """)

        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print("RXDR workflow polish bootstrap warning:", e)


try:
    _rxdr_polish_bootstrap()
except Exception as e:
    print("RXDR workflow polish bootstrap startup warning:", e)


def _rxdr_polish_upsert_workflow(alert_id, status, assigned_to):
    try:
        conn = _rxdr_polish_pg()
        cur = conn.cursor()

        cur.execute("""
        INSERT INTO case_workflow_state(alert_id, status, assigned_to, updated_at, version)
        VALUES (%s, %s, %s, NOW(), 1)
        ON CONFLICT (alert_id)
        DO UPDATE SET
            status = EXCLUDED.status,
            assigned_to = EXCLUDED.assigned_to,
            updated_at = NOW(),
            version = COALESCE(case_workflow_state.version, 0) + 1;
        """, (alert_id, status, assigned_to))

        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print("RXDR workflow upsert warning:", alert_id, status, assigned_to, e)


def _rxdr_polish_latest_review_requester(alert_id):
    try:
        rows = _rxdr_polish_rows("""
            SELECT requested_by
            FROM soc_lead_reviews
            WHERE alert_id=%s
              AND COALESCE(requested_by, '') <> ''
            ORDER BY
              CASE WHEN review_status='pending_review' THEN 0 ELSE 1 END,
              updated_at DESC,
              created_at DESC
            LIMIT 1;
        """, (alert_id,))

        if rows:
            requester = str(rows[0].get("requested_by") or "").strip()
            if requester.startswith("l1-") or requester.startswith("l2-"):
                return requester
    except Exception as e:
        print("RXDR polish latest review requester warning:", alert_id, e)

    return ""


def _rxdr_polish_apply_role_action(alert_id, payload):
    action = str(payload.get("action") or "").strip()
    role = str(payload.get("role") or "").strip().lower()

    if not alert_id or not action:
        return

    if action in ["set_investigating", "lead_set_investigating"]:
        assignee = "l2-analyst-01" if role == "soc_l2" else "l1-analyst-01"
        _rxdr_polish_upsert_workflow(alert_id, "investigating", assignee)
        return

    if action == "escalate_to_l2":
        _rxdr_polish_upsert_workflow(alert_id, "escalated_to_l2", "l2-analyst-01")
        return

    if action in ["submit_resolved", "submit_false_positive"]:
        # Analyst submission is not final resolution.
        # It is a recommendation waiting for SOC Lead decision.
        _rxdr_polish_upsert_workflow(alert_id, "pending_lead_review", "soc-lead-01")
        return

    if action in ["lead_approve_closure"]:
        _rxdr_polish_upsert_workflow(alert_id, "resolved", "soc-lead-01")
        return

    if action in ["lead_approve_false_positive"]:
        _rxdr_polish_upsert_workflow(alert_id, "false_positive", "soc-lead-01")
        return

    if action == "lead_reject_return":
        # RXDR FIX: Return to the analyst who submitted the review.
        # Do not hardcode SOC Lead returns to L1; L2 submissions must return to L2.
        assignee = (
            str(payload.get("assigned_to") or "").strip()
            or _rxdr_polish_latest_review_requester(alert_id)
            or str(payload.get("requested_by") or "").strip()
            or "l1-analyst-01"
        )

        if assignee == "soc-lead-01" or not (assignee.startswith("l1-") or assignee.startswith("l2-")):
            assignee = "l1-analyst-01"

        _rxdr_polish_upsert_workflow(alert_id, "returned_to_investigation", assignee)
        return

    if action == "lead_assign_l1":
        _rxdr_polish_upsert_workflow(alert_id, "returned_to_investigation", "l1-analyst-01")
        return

    if action == "lead_assign_l2":
        _rxdr_polish_upsert_workflow(alert_id, "returned_to_investigation", "l2-analyst-01")
        return


@app.middleware("http")
async def rxdr_workflow_polish_middleware(request, call_next):
    path = str(request.url.path)

    if request.method.upper() == "POST" and "/api/soc/role-workflow/alerts/" in path and path.endswith("/action"):
        body = await request.body()

        try:
            payload = _rxdr_polish_json.loads(body.decode("utf-8") or "{}")
        except Exception:
            payload = {}

        async def receive():
            return {"type": "http.request", "body": body, "more_body": False}

        request._receive = receive

        response = await call_next(request)

        try:
            alert_id = path.split("/api/soc/role-workflow/alerts/", 1)[1].split("/action", 1)[0]
            if response.status_code < 400:
                _rxdr_polish_apply_role_action(alert_id, payload)
        except Exception as e:
            print("RXDR workflow polish middleware warning:", e)

        return response

    return await call_next(request)


def _rxdr_polish_fetch_alert(alert_id):
    if not alert_id or not _rxdr_polish_requests:
        return {}

    bodies = [
        {
            "query": {
                "bool": {
                    "should": [
                        {"term": {"display_id.keyword": alert_id}},
                        {"term": {"alert_id.keyword": alert_id}},
                        {"term": {"_id": alert_id}}
                    ],
                    "minimum_should_match": 1
                }
            },
            "size": 1
        },
        {"query": {"match": {"display_id": alert_id}}, "size": 1}
    ]

    for base in ["http://opensearch:9200", "http://localhost:9200"]:
        for body in bodies:
            try:
                r = _rxdr_polish_requests.post(f"{base}/sec-alerts-000001/_search", json=body, timeout=2)
                if r.ok:
                    hits = r.json().get("hits", {}).get("hits", [])
                    if hits:
                        doc = hits[0].get("_source", {})
                        doc["_id"] = hits[0].get("_id")
                        return doc
            except Exception:
                pass

    return {}


def _rxdr_polish_case_alert_id(case_id):
    try:
        conn = _rxdr_polish_pg()
        cur = conn.cursor()
        cur.execute("SELECT alert_id FROM case_alerts WHERE case_id=%s LIMIT 1;", (case_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        return row[0] if row else None
    except Exception:
        return None


def _rxdr_polish_rows(query, params=()):
    try:
        conn = _rxdr_polish_pg()
        cur = conn.cursor()
        cur.execute(query, params)
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        cur.close()
        conn.close()
        return rows
    except Exception as e:
        return [{"_error": str(e)}]


@app.get("/api/cases/{case_id}/governance-context")
def rxdr_case_governance_context(case_id: str):
    alert_id = _rxdr_polish_case_alert_id(case_id)

    workflow = []
    reviews = []
    evidence = []
    response_actions = []

    if alert_id:
        workflow = _rxdr_polish_rows("""
            SELECT alert_id, status, assigned_to, updated_at, version
            FROM case_workflow_state
            WHERE alert_id=%s;
        """, (alert_id,))

        reviews = _rxdr_polish_rows("""
            SELECT review_id, alert_id, case_id, review_type, review_status, decision,
                   label, requested_by, reviewed_by, reason, comment, created_at, updated_at
            FROM soc_lead_reviews
            WHERE alert_id=%s OR case_id=%s
            ORDER BY created_at DESC
            LIMIT 25;
        """, (alert_id, case_id))
    else:
        reviews = _rxdr_polish_rows("""
            SELECT review_id, alert_id, case_id, review_type, review_status, decision,
                   label, requested_by, reviewed_by, reason, comment, created_at, updated_at
            FROM soc_lead_reviews
            WHERE case_id=%s
            ORDER BY created_at DESC
            LIMIT 25;
        """, (case_id,))

    evidence = _rxdr_polish_rows("""
        SELECT evidence_id, case_id, alert_id, evidence_type, title, description, created_by, created_at
        FROM case_evidence_registry
        WHERE case_id=%s
        ORDER BY created_at DESC
        LIMIT 50;
    """, (case_id,))

    response_actions = _rxdr_polish_rows("""
        SELECT action_id, case_id, playbook_id, action_type, title, status, approval_status,
               requested_by, approved_by, rejected_by, executed_by, created_at, updated_at, executed_at
        FROM response_actions
        WHERE case_id=%s
        ORDER BY created_at DESC
        LIMIT 50;
    """, (case_id,))

    alert_doc = _rxdr_polish_fetch_alert(alert_id) if alert_id else {}

    timeline = []

    for w in workflow:
        if "_error" not in w:
            timeline.append({
                "type": "workflow_state",
                "time": str(w.get("updated_at") or ""),
                "actor": w.get("assigned_to"),
                "summary": f"Workflow state: {w.get('status')} assigned to {w.get('assigned_to')}"
            })

    for r in reviews:
        if "_error" not in r:
            timeline.append({
                "type": "soc_lead_review",
                "time": str(r.get("created_at") or r.get("updated_at") or ""),
                "actor": r.get("reviewed_by") or r.get("requested_by"),
                "summary": f"{r.get('review_type')} / {r.get('review_status')} / {r.get('decision')}: {r.get('comment') or r.get('reason') or ''}"
            })

    for e in evidence:
        if "_error" not in e:
            timeline.append({
                "type": "evidence",
                "time": str(e.get("created_at") or ""),
                "actor": e.get("created_by"),
                "summary": f"Evidence: {e.get('title') or e.get('evidence_type')}"
            })

    for a in response_actions:
        if "_error" not in a:
            timeline.append({
                "type": "response_action",
                "time": str(a.get("created_at") or a.get("updated_at") or a.get("executed_at") or ""),
                "actor": a.get("requested_by") or a.get("approved_by") or a.get("executed_by"),
                "summary": f"Response action {a.get('action_id')} / {a.get('playbook_id')} / {a.get('approval_status')} / {a.get('status')}"
            })

    timeline = sorted(timeline, key=lambda x: str(x.get("time") or ""), reverse=True)

    return {
        "schema_version": "raqeeb.case.governance_context.v1",
        "status": "ready",
        "case_id": case_id,
        "source_alert_id": alert_id,
        "source_alert": alert_doc,
        "workflow": workflow,
        "soc_lead_reviews": reviews,
        "evidence": evidence,
        "response_actions": response_actions,
        "timeline": timeline,
        "counts": {
            "workflow": len([x for x in workflow if "_error" not in x]),
            "reviews": len([x for x in reviews if "_error" not in x]),
            "evidence": len([x for x in evidence if "_error" not in x]),
            "response_actions": len([x for x in response_actions if "_error" not in x])
        }
    }


@app.post("/api/cases/{case_id}/archive")
def rxdr_archive_case(case_id: str, payload: dict = None):
    payload = payload or {}
    actor = payload.get("actor") or payload.get("archived_by") or "soc-lead-01"
    reason = payload.get("reason") or "duplicate_or_test_case"
    archive_id = "ARCH-" + _rxdr_polish_uuid.uuid4().hex[:16]

    try:
        conn = _rxdr_polish_pg()
        cur = conn.cursor()

        cur.execute("""
            INSERT INTO case_archives(archive_id, case_id, archived_by, reason, archived_at)
            VALUES (%s, %s, %s, %s, NOW());
        """, (archive_id, case_id, actor, reason))

        try:
            cur.execute("""
                UPDATE cases
                SET status='archived_duplicate', updated_at=NOW()
                WHERE case_id=%s;
            """, (case_id,))
        except Exception:
            pass

        conn.commit()
        cur.close()
        conn.close()

        return {
            "schema_version": "raqeeb.case.archive.v1",
            "status": "archived",
            "archive_id": archive_id,
            "case_id": case_id,
            "archived_by": actor,
            "reason": reason
        }
    except Exception as e:
        return {
            "schema_version": "raqeeb.case.archive.v1",
            "status": "error",
            "case_id": case_id,
            "error": str(e)
        }


@app.get("/api/soc/completed-history")
def rxdr_soc_completed_history(role: str = "all", limit: int = 100):
    role = str(role or "all").lower()

    rows = _rxdr_polish_rows("""
        SELECT review_id, alert_id, case_id, rule_id, review_type, review_status,
               decision, label, requested_by, reviewed_by, reason, comment,
               created_at, updated_at
        FROM soc_lead_reviews
        WHERE review_status='approved'
        ORDER BY updated_at DESC NULLS LAST, created_at DESC
        LIMIT %s;
    """, (limit,))

    def keep(row):
        requested_by = str(row.get("requested_by") or "").lower()
        if role in ["soc_l1", "l1"]:
            return "l1" in requested_by or "analyst" in requested_by
        if role in ["soc_l2", "l2"]:
            return "l2" in requested_by
        return True

    filtered = [r for r in rows if "_error" not in r and keep(r)]

    return {
        "schema_version": "raqeeb.soc.completed_history.v1",
        "status": "ready",
        "role": role,
        "count": len(filtered),
        "items": filtered
    }



# ============================================================
# RXDR FIX 1 Workflow Status Semantics
# Analyst submit != resolved.
# L1/L2 submit -> pending_lead_review.
# SOC Lead approve -> resolved / false_positive.
# Handles existing case_workflow_state schemas that do not have alert_id.
# ============================================================

def _rxdr_fix1_pg():
    if "_rxdr_case_pg" in globals():
        return _rxdr_case_pg()
    if "_rxdr_f1b_pg_conn" in globals():
        return _rxdr_f1b_pg_conn()
    return _rxdr_polish_pg()


def _rxdr_fix1_cols(table_name):
    conn = _rxdr_fix1_pg()
    cur = conn.cursor()
    cur.execute("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_name=%s;
    """, (table_name,))
    cols = {r[0] for r in cur.fetchall()}
    cur.close()
    conn.close()
    return cols


def _rxdr_fix1_bootstrap():
    try:
        cols = _rxdr_fix1_cols("case_workflow_state")

        conn = _rxdr_fix1_pg()
        cur = conn.cursor()

        if "alert_id" not in cols:
            cur.execute("ALTER TABLE case_workflow_state ADD COLUMN IF NOT EXISTS alert_id TEXT;")

        # Backfill alert_id from case_alerts where possible.
        cur.execute("""
            UPDATE case_workflow_state w
            SET alert_id = ca.alert_id
            FROM case_alerts ca
            WHERE w.alert_id IS NULL
              AND w.case_id = ca.case_id;
        """)

        # Normalize any unassigned rows.
        cur.execute("""
            UPDATE case_workflow_state
            SET assigned_to='l1-analyst-01',
                updated_at=NOW()
            WHERE assigned_to IS NULL OR assigned_to='' OR assigned_to='unassigned';
        """)

        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print("RXDR FIX1 bootstrap warning:", e)


try:
    _rxdr_fix1_bootstrap()
except Exception as e:
    print("RXDR FIX1 startup warning:", e)


def _rxdr_fix1_case_id_for_alert(alert_id):
    try:
        conn = _rxdr_fix1_pg()
        cur = conn.cursor()
        cur.execute("""
            SELECT case_id
            FROM case_alerts
            WHERE alert_id=%s
            ORDER BY linked_at DESC NULLS LAST
            LIMIT 1;
        """, (alert_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        return row[0] if row else None
    except Exception:
        return None


def _rxdr_fix1_latest_review(alert_id):
    try:
        conn = _rxdr_fix1_pg()
        cur = conn.cursor()
        cur.execute("""
            SELECT review_type, review_status, decision, label, requested_by, reviewed_by, comment, reason, created_at, updated_at
            FROM soc_lead_reviews
            WHERE alert_id=%s
            ORDER BY updated_at DESC NULLS LAST, created_at DESC NULLS LAST
            LIMIT 1;
        """, (alert_id,))
        row = cur.fetchone()
        cols = [d[0] for d in cur.description]
        cur.close()
        conn.close()
        return dict(zip(cols, row)) if row else {}
    except Exception:
        return {}


def _rxdr_fix1_effective_status(alert_id, raw_status):
    raw = str(raw_status or "").lower()
    review = _rxdr_fix1_latest_review(alert_id)

    review_status = str(review.get("review_status") or "").lower()
    review_type = str(review.get("review_type") or "").lower()
    decision = str(review.get("decision") or "").lower()
    label = str(review.get("label") or "").lower()

    if review_status == "approved":
        if "false" in review_type or "false" in decision or "false" in label:
            return "false_positive"
        return "resolved"

    if review and review_status != "approved":
        return "pending_lead_review"

    if raw == "resolved":
        # Defensive correction: analyst-side resolved without SOC Lead approval is not final.
        return "pending_lead_review"

    if raw in ["submitted", "submitted_to_lead", "closure_requested", "false_positive_requested"]:
        return "pending_lead_review"

    return raw or "new"


def _rxdr_fix1_write_workflow(alert_id, status, assigned_to):
    if not alert_id:
        return

    status = str(status or "new")
    assigned_to = str(assigned_to or "l1-analyst-01")

    try:
        _rxdr_fix1_bootstrap()
        case_id = _rxdr_fix1_case_id_for_alert(alert_id)

        conn = _rxdr_fix1_pg()
        cur = conn.cursor()

        cols = _rxdr_fix1_cols("case_workflow_state")

        # Update by alert_id first.
        if "alert_id" in cols:
            cur.execute("""
                UPDATE case_workflow_state
                SET status=%s,
                    assigned_to=%s,
                    updated_at=NOW(),
                    version=COALESCE(version,0)+1
                WHERE alert_id=%s;
            """, (status, assigned_to, alert_id))

            if cur.rowcount > 0:
                conn.commit()
                cur.close()
                conn.close()
                return

        # Update by linked case if the table is case-keyed.
        if case_id and "case_id" in cols:
            cur.execute("""
                UPDATE case_workflow_state
                SET status=%s,
                    assigned_to=%s,
                    alert_id=%s,
                    updated_at=NOW(),
                    version=COALESCE(version,0)+1
                WHERE case_id=%s;
            """, (status, assigned_to, alert_id, case_id))

            if cur.rowcount > 0:
                conn.commit()
                cur.close()
                conn.close()
                return

        # Insert only if we have the minimum fields required.
        insert_cols = []
        values = []

        if "case_id" in cols:
            if not case_id:
                # Do not create fake workflow rows without a linked case.
                conn.commit()
                cur.close()
                conn.close()
                return
            insert_cols.append("case_id")
            values.append(case_id)

        if "alert_id" in cols:
            insert_cols.append("alert_id")
            values.append(alert_id)

        if "status" in cols:
            insert_cols.append("status")
            values.append(status)

        if "assigned_to" in cols:
            insert_cols.append("assigned_to")
            values.append(assigned_to)

        if "updated_at" in cols:
            insert_cols.append("updated_at")
            values.append("NOW()")

        if "version" in cols:
            insert_cols.append("version")
            values.append(1)

        placeholders = []
        final_values = []
        for v in values:
            if v == "NOW()":
                placeholders.append("NOW()")
            else:
                placeholders.append("%s")
                final_values.append(v)

        if insert_cols:
            cur.execute(
                "INSERT INTO case_workflow_state (" + ",".join(insert_cols) + ") VALUES (" + ",".join(placeholders) + ");",
                tuple(final_values)
            )

        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print("RXDR FIX1 write workflow warning:", alert_id, status, assigned_to, e)


# Override the previous polish updater if present.
def _rxdr_polish_upsert_workflow(alert_id, status, assigned_to=None):
    _rxdr_fix1_write_workflow(alert_id, status, assigned_to or "l1-analyst-01")


# Override selected-alert workflow helper used by selected-alert context.
def _rxdr_case_get_workflow(alert_id):
    try:
        _rxdr_fix1_bootstrap()

        conn = _rxdr_fix1_pg()
        cur = conn.cursor()

        cur.execute("""
            SELECT w.*
            FROM case_workflow_state w
            WHERE w.alert_id=%s
            ORDER BY w.updated_at DESC NULLS LAST
            LIMIT 1;
        """, (alert_id,))
        row = cur.fetchone()

        if not row:
            cur.execute("""
                SELECT w.*
                FROM case_workflow_state w
                JOIN case_alerts ca ON ca.case_id = w.case_id
                WHERE ca.alert_id=%s
                ORDER BY w.updated_at DESC NULLS LAST
                LIMIT 1;
            """, (alert_id,))
            row = cur.fetchone()

        if row:
            cols = [d[0] for d in cur.description]
            data = dict(zip(cols, row))
        else:
            data = {
                "alert_id": alert_id,
                "status": "new",
                "assigned_to": "l1-analyst-01",
                "version": 1
            }

        cur.close()
        conn.close()

        raw_status = data.get("status")
        data["raw_status"] = raw_status
        data["status"] = _rxdr_fix1_effective_status(alert_id, raw_status)

        if not data.get("assigned_to") or str(data.get("assigned_to")).lower() == "unassigned":
            data["assigned_to"] = "l1-analyst-01"

        return data

    except Exception as e:
        return {
            "alert_id": alert_id,
            "status": "new",
            "assigned_to": "l1-analyst-01",
            "error": str(e)
        }



# ============================================================
# RXDR FIX 1B Source Alert Workflow Semantics
# Actual case_workflow_state schema uses source_alert_id, not alert_id.
# Analyst submit -> pending_lead_review.
# SOC Lead approve -> resolved / false_positive.
# ============================================================

def _rxdr_fix1b_pg():
    if "_rxdr_case_pg" in globals():
        return _rxdr_case_pg()
    if "_rxdr_f1b_pg_conn" in globals():
        return _rxdr_f1b_pg_conn()
    return _rxdr_polish_pg()


def _rxdr_fix1b_cols(table_name):
    conn = _rxdr_fix1b_pg()
    cur = conn.cursor()
    cur.execute("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_name=%s;
    """, (table_name,))
    cols = {r[0] for r in cur.fetchall()}
    cur.close()
    conn.close()
    return cols


def _rxdr_fix1b_bootstrap():
    try:
        conn = _rxdr_fix1b_pg()
        cur = conn.cursor()

        # Backfill source_alert_id from case_alerts where possible.
        cur.execute("""
            UPDATE case_workflow_state w
            SET source_alert_id = ca.alert_id
            FROM case_alerts ca
            WHERE (w.source_alert_id IS NULL OR w.source_alert_id = '')
              AND w.case_id = ca.case_id;
        """)

        # Default assignment should not be unassigned.
        cur.execute("""
            UPDATE case_workflow_state
            SET assigned_to='l1-analyst-01',
                updated_at=NOW()
            WHERE assigned_to IS NULL OR assigned_to='' OR assigned_to='unassigned';
        """)

        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print("RXDR FIX1B bootstrap warning:", e)


try:
    _rxdr_fix1b_bootstrap()
except Exception as e:
    print("RXDR FIX1B startup warning:", e)


def _rxdr_fix1b_case_id_for_alert(alert_id):
    try:
        conn = _rxdr_fix1b_pg()
        cur = conn.cursor()
        cur.execute("""
            SELECT case_id
            FROM case_alerts
            WHERE alert_id=%s
            ORDER BY linked_at DESC NULLS LAST
            LIMIT 1;
        """, (alert_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        return row[0] if row else None
    except Exception:
        return None


def _rxdr_fix1b_latest_review(alert_id):
    try:
        conn = _rxdr_fix1b_pg()
        cur = conn.cursor()
        cur.execute("""
            SELECT review_type, review_status, decision, label,
                   requested_by, reviewed_by, comment, reason,
                   created_at, updated_at
            FROM soc_lead_reviews
            WHERE alert_id=%s
            ORDER BY updated_at DESC NULLS LAST, created_at DESC NULLS LAST
            LIMIT 1;
        """, (alert_id,))
        row = cur.fetchone()
        cols = [d[0] for d in cur.description]
        cur.close()
        conn.close()
        return dict(zip(cols, row)) if row else {}
    except Exception:
        return {}


def _rxdr_fix1b_effective_status(alert_id, raw_status):
    raw = str(raw_status or "").lower()
    review = _rxdr_fix1b_latest_review(alert_id)

    review_status = str(review.get("review_status") or "").lower()
    review_type = str(review.get("review_type") or "").lower()
    decision = str(review.get("decision") or "").lower()
    label = str(review.get("label") or "").lower()

    if review_status == "approved":
        if "false" in review_type or "false" in decision or "false" in label:
            return "false_positive"
        return "resolved"

    if review:
        return "pending_lead_review"

    if raw in ["resolved", "submitted", "submitted_to_lead", "closure_requested", "false_positive_requested"]:
        return "pending_lead_review"

    return raw or "new"


def _rxdr_fix1b_write_workflow(alert_id, status, assigned_to):
    if not alert_id:
        return

    status = str(status or "new")
    assigned_to = str(assigned_to or "l1-analyst-01")

    try:
        _rxdr_fix1b_bootstrap()

        case_id = _rxdr_fix1b_case_id_for_alert(alert_id)

        conn = _rxdr_fix1b_pg()
        cur = conn.cursor()

        # Update existing workflow row by source_alert_id.
        cur.execute("""
            UPDATE case_workflow_state
            SET status=%s,
                assigned_to=%s,
                source_alert_id=%s,
                updated_at=NOW(),
                version=COALESCE(version,0)+1
            WHERE source_alert_id=%s;
        """, (status, assigned_to, alert_id, alert_id))

        if cur.rowcount > 0:
            conn.commit()
            cur.close()
            conn.close()
            return

        # If no source_alert_id match, update by linked case.
        if case_id:
            cur.execute("""
                UPDATE case_workflow_state
                SET status=%s,
                    assigned_to=%s,
                    source_alert_id=%s,
                    updated_at=NOW(),
                    version=COALESCE(version,0)+1
                WHERE case_id=%s;
            """, (status, assigned_to, alert_id, case_id))

            if cur.rowcount > 0:
                conn.commit()
                cur.close()
                conn.close()
                return

            # Insert if linked case exists but no workflow row exists.
            cur.execute("""
                INSERT INTO case_workflow_state(
                    case_id, status, assigned_to, severity,
                    created_at, updated_at, title, priority, source_alert_id, version
                )
                VALUES (
                    %s, %s, %s, 'high',
                    NOW(), NOW(), %s, 'high', %s, 1
                );
            """, (
                case_id,
                status,
                assigned_to,
                "Investigation workflow for " + alert_id,
                alert_id
            ))

        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print("RXDR FIX1B write workflow warning:", alert_id, status, assigned_to, e)


# Override old workflow writer again, now using actual source_alert_id schema.
def _rxdr_polish_upsert_workflow(alert_id, status, assigned_to=None):
    _rxdr_fix1b_write_workflow(alert_id, status, assigned_to or "l1-analyst-01")


# Override selected-alert context workflow reader again.
def _rxdr_case_get_workflow(alert_id):
    try:
        _rxdr_fix1b_bootstrap()

        conn = _rxdr_fix1b_pg()
        cur = conn.cursor()

        cur.execute("""
            SELECT case_id, status, assigned_to, severity, created_at, updated_at,
                   title, priority, source_alert_id, version
            FROM case_workflow_state
            WHERE source_alert_id=%s
            ORDER BY updated_at DESC NULLS LAST
            LIMIT 1;
        """, (alert_id,))
        row = cur.fetchone()

        if not row:
            cur.execute("""
                SELECT w.case_id, w.status, w.assigned_to, w.severity, w.created_at, w.updated_at,
                       w.title, w.priority, w.source_alert_id, w.version
                FROM case_workflow_state w
                JOIN case_alerts ca ON ca.case_id = w.case_id
                WHERE ca.alert_id=%s
                ORDER BY w.updated_at DESC NULLS LAST
                LIMIT 1;
            """, (alert_id,))
            row = cur.fetchone()

        if row:
            cols = [d[0] for d in cur.description]
            data = dict(zip(cols, row))
        else:
            data = {
                "case_id": None,
                "source_alert_id": alert_id,
                "status": "new",
                "assigned_to": "l1-analyst-01",
                "version": 1
            }

        cur.close()
        conn.close()

        raw_status = data.get("status")
        data["raw_status"] = raw_status
        data["status"] = _rxdr_fix1b_effective_status(alert_id, raw_status)

        if not data.get("assigned_to") or str(data.get("assigned_to")).lower() == "unassigned":
            data["assigned_to"] = "l1-analyst-01"

        return data

    except Exception as e:
        return {
            "case_id": None,
            "source_alert_id": alert_id,
            "status": "new",
            "assigned_to": "l1-analyst-01",
            "error": str(e)
        }



# ============================================================
# RXDR FIX 1C Selected Alert Workflow Reader
# Fixes selected-alert context workflow lookup.
# Uses _rxdr_f1b_pg_conn connection helper, not _rxdr_case_pg(sql).
# Reads case_workflow_state.source_alert_id.
# ============================================================

def _rxdr_fix1c_conn():
    if "_rxdr_f1b_pg_conn" in globals():
        return _rxdr_f1b_pg_conn()

    # Last-resort fallback only if the normal helper is unavailable.
    try:
        import psycopg2
        return psycopg2.connect(
            host="postgres",
            port=5432,
            dbname="raqeebxdr",
            user="raqeeb",
            password="raqeeb"
        )
    except Exception as e:
        raise RuntimeError(f"No usable PostgreSQL connection helper for FIX1C: {e}")


def _rxdr_fix1c_latest_review(alert_id):
    try:
        conn = _rxdr_fix1c_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT review_type, review_status, decision, label,
                   requested_by, reviewed_by, comment, reason,
                   created_at, updated_at
            FROM soc_lead_reviews
            WHERE alert_id=%s
            ORDER BY updated_at DESC NULLS LAST, created_at DESC NULLS LAST
            LIMIT 1;
        """, (alert_id,))
        row = cur.fetchone()
        cols = [d[0] for d in cur.description]
        cur.close()
        conn.close()
        return dict(zip(cols, row)) if row else {}
    except Exception as e:
        return {"_error": str(e)}


def _rxdr_fix1c_effective_status(alert_id, raw_status):
    raw = str(raw_status or "").lower()
    review = _rxdr_fix1c_latest_review(alert_id)

    if review.get("_error"):
        # Do not hide the DB status if review lookup fails.
        if raw in ["resolved", "submitted", "submitted_to_lead", "closure_requested", "false_positive_requested"]:
            return "pending_lead_review"
        return raw or "new"

    review_status = str(review.get("review_status") or "").lower()
    review_type = str(review.get("review_type") or "").lower()
    decision = str(review.get("decision") or "").lower()
    label = str(review.get("label") or "").lower()

    if review_status == "approved":
        if "false" in review_type or "false" in decision or "false" in label:
            return "false_positive"
        return "resolved"

    if review:
        return "pending_lead_review"

    if raw in ["resolved", "submitted", "submitted_to_lead", "closure_requested", "false_positive_requested"]:
        return "pending_lead_review"

    return raw or "new"


# Override selected-alert context workflow reader.
def _rxdr_case_get_workflow(alert_id):
    try:
        conn = _rxdr_fix1c_conn()
        cur = conn.cursor()

        cur.execute("""
            SELECT case_id, status, assigned_to, severity, created_at, updated_at,
                   title, priority, source_alert_id, version
            FROM case_workflow_state
            WHERE source_alert_id=%s
            ORDER BY updated_at DESC NULLS LAST
            LIMIT 1;
        """, (alert_id,))
        row = cur.fetchone()

        if not row:
            cur.execute("""
                SELECT w.case_id, w.status, w.assigned_to, w.severity, w.created_at, w.updated_at,
                       w.title, w.priority, w.source_alert_id, w.version
                FROM case_workflow_state w
                JOIN case_alerts ca ON ca.case_id = w.case_id
                WHERE ca.alert_id=%s
                ORDER BY w.updated_at DESC NULLS LAST
                LIMIT 1;
            """, (alert_id,))
            row = cur.fetchone()

        if row:
            cols = [d[0] for d in cur.description]
            data = dict(zip(cols, row))
        else:
            data = {
                "case_id": None,
                "source_alert_id": alert_id,
                "status": "new",
                "assigned_to": "l1-analyst-01",
                "version": 1
            }

        cur.close()
        conn.close()

        raw_status = data.get("status")
        data["raw_status"] = raw_status
        data["status"] = _rxdr_fix1c_effective_status(alert_id, raw_status)

        if not data.get("assigned_to") or str(data.get("assigned_to")).lower() == "unassigned":
            data["assigned_to"] = "l1-analyst-01"

        return data

    except Exception as e:
        return {
            "case_id": None,
            "source_alert_id": alert_id,
            "status": "new",
            "assigned_to": "l1-analyst-01",
            "error": str(e)
        }



# ============================================================
# RXDR FIX 5 Authoritative Role Queue Middleware
# Normalizes /api/soc/role-workflow/queue at the API response source.
# This prevents frontend bounce: stale resolved/unassigned -> corrected later.
# ============================================================

from fastapi.responses import JSONResponse as _rxdr_fix5_JSONResponse
import json as _rxdr_fix5_json

def _rxdr_fix5_conn():
    if "_rxdr_f1b_pg_conn" in globals():
        return _rxdr_f1b_pg_conn()

    try:
        import psycopg2
        return psycopg2.connect(
            host="postgres",
            port=5432,
            dbname="raqeebxdr",
            user="raqeeb",
            password="raqeeb"
        )
    except Exception as e:
        raise RuntimeError(f"No usable PostgreSQL connection helper for FIX5: {e}")


def _rxdr_fix5_one(sql, params):
    conn = _rxdr_fix5_conn()
    cur = conn.cursor()
    cur.execute(sql, params)
    row = cur.fetchone()
    cols = [d[0] for d in cur.description] if cur.description else []
    cur.close()
    conn.close()
    return dict(zip(cols, row)) if row else {}


def _rxdr_fix5_effective(alert_id, existing=None, requested_role=""):
    existing = existing or {}
    requested_role = str(requested_role or "").lower()

    workflow = {}
    review = {}

    try:
        workflow = _rxdr_fix5_one("""
            SELECT case_id, status, assigned_to, source_alert_id, updated_at, version
            FROM case_workflow_state
            WHERE source_alert_id=%s
            ORDER BY updated_at DESC NULLS LAST
            LIMIT 1;
        """, (alert_id,))
    except Exception as e:
        workflow = {"_error": str(e)}

    try:
        review = _rxdr_fix5_one("""
            SELECT review_type, review_status, decision, label,
                   requested_by, reviewed_by, comment, reason,
                   created_at, updated_at
            FROM soc_lead_reviews
            WHERE alert_id=%s
            ORDER BY updated_at DESC NULLS LAST, created_at DESC NULLS LAST
            LIMIT 1;
        """, (alert_id,))
    except Exception as e:
        review = {"_error": str(e)}

    raw_status = str(
        workflow.get("status")
        or existing.get("workflow_status")
        or existing.get("status")
        or "new"
    ).lower()

    review_status = str(review.get("review_status") or "").lower()
    review_type = str(review.get("review_type") or "").lower()
    decision = str(review.get("decision") or "").lower()
    label = str(review.get("label") or "").lower()

    if review and not review.get("_error") and review_status == "approved":
        if "false" in review_type or "false" in decision or "false" in label:
            status = "false_positive"
        else:
            status = "resolved"
    elif review and not review.get("_error"):
        status = "pending_lead_review"
    elif raw_status in ["resolved", "submitted", "submitted_to_lead", "closure_requested", "false_positive_requested"]:
        status = "pending_lead_review"
    else:
        status = raw_status or "new"

    assigned = str(
        workflow.get("assigned_to")
        or existing.get("assigned_to")
        or existing.get("assigned")
        or existing.get("assignee")
        or ""
    ).strip()

    if not assigned or assigned.lower() == "unassigned":
        queue_hint = str(existing.get("queue") or existing.get("role") or requested_role or "").lower()
        if "l2" in queue_hint or "l2" in status or raw_status in ["escalated_to_l2"]:
            assigned = "l2-analyst-01"
        else:
            assigned = "l1-analyst-01"

    queue = str(existing.get("queue") or requested_role or "").lower()
    if not queue:
        queue = "soc_l2" if assigned == "l2-analyst-01" else "soc_l1"

    lock = existing.get("lock") or existing.get("lock_reason") or existing.get("workflow_lock") or ""
    if status == "pending_lead_review":
        lock = "submitted to lead"

    return {
        "status": status,
        "raw_status": raw_status,
        "assigned_to": assigned,
        "queue": queue,
        "lock": lock,
        "workflow": workflow,
        "review": review
    }


def _rxdr_fix5_patch_object(obj, requested_role=""):
    if isinstance(obj, list):
        for item in obj:
            _rxdr_fix5_patch_object(item, requested_role)
        return obj

    if not isinstance(obj, dict):
        return obj

    alert_id = (
        obj.get("display_id")
        or obj.get("alert_id")
        or obj.get("_id")
        or obj.get("id")
        or ""
    )

    if isinstance(alert_id, str) and alert_id.startswith("RXDR-ALERT-"):
        info = _rxdr_fix5_effective(alert_id, obj, requested_role)

        obj["status"] = info["status"]
        obj["workflow_status"] = info["status"]
        obj["raw_status"] = info["raw_status"]
        obj["assigned_to"] = info["assigned_to"]
        obj["assigned"] = info["assigned_to"]
        obj["assignee"] = info["assigned_to"]
        obj["queue"] = info["queue"]
        obj["lock"] = info["lock"]
        obj["lock_reason"] = info["lock"]
        obj["authoritative_workflow"] = {
            "status": info["status"],
            "raw_status": info["raw_status"],
            "assigned_to": info["assigned_to"],
            "queue": info["queue"],
            "lock": info["lock"]
        }

    for value in list(obj.values()):
        if isinstance(value, (dict, list)):
            _rxdr_fix5_patch_object(value, requested_role)

    return obj


@app.middleware("http")
async def rxdr_fix5_authoritative_role_queue_middleware(request, call_next):
    path = str(request.url.path)

    if request.method.upper() == "GET" and path == "/api/soc/role-workflow/queue":
        response = await call_next(request)

        try:
            body = b""
            async for chunk in response.body_iterator:
                body += chunk

            data = _rxdr_fix5_json.loads(body.decode("utf-8") or "{}")
            requested_role = request.query_params.get("role", "")

            _rxdr_fix5_patch_object(data, requested_role)

            return _rxdr_fix5_JSONResponse(
                data,
                status_code=response.status_code,
                headers={
                    "Cache-Control": "no-store",
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
                    "Access-Control-Allow-Headers": "*"
                }
            )
        except Exception as e:
            return _rxdr_fix5_JSONResponse(
                {
                    "schema_version": "raqeeb.soc.role_workflow.queue.fix5_error",
                    "status": "error",
                    "error": str(e)
                },
                status_code=500,
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
                    "Access-Control-Allow-Headers": "*"
                }
            )

    return await call_next(request)



# RXDR FIX 5B Role Queue CORS restored


# ============================================================
# RXDR FIX 10 Batch Role Queue Enrichment
# Overrides _rxdr_fix5_patch_object to avoid N+1 DB lookups.
# One queue response now uses batch workflow/review queries.
# ============================================================

def _rxdr_fix10_conn():
    if "_rxdr_f1b_pg_conn" in globals():
        return _rxdr_f1b_pg_conn()

    try:
        import psycopg2
        return psycopg2.connect(
            host="postgres",
            port=5432,
            dbname="raqeebxdr",
            user="raqeeb",
            password="raqeeb"
        )
    except Exception as e:
        raise RuntimeError(f"No usable PostgreSQL connection helper for FIX10: {e}")


def _rxdr_fix10_collect_alert_objects(obj, out):
    if isinstance(obj, list):
        for item in obj:
            _rxdr_fix10_collect_alert_objects(item, out)
        return

    if not isinstance(obj, dict):
        return

    alert_id = (
        obj.get("display_id")
        or obj.get("alert_id")
        or obj.get("_id")
        or obj.get("id")
        or ""
    )

    if isinstance(alert_id, str) and "RXDR-ALERT-" in alert_id:
        out.append((alert_id, obj))

    for value in list(obj.values()):
        if isinstance(value, (dict, list)):
            _rxdr_fix10_collect_alert_objects(value, out)


def _rxdr_fix10_batch_workflows(alert_ids):
    if not alert_ids:
        return {}

    conn = _rxdr_fix10_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT DISTINCT ON (source_alert_id)
               source_alert_id, case_id, status, assigned_to, updated_at, version
        FROM case_workflow_state
        WHERE source_alert_id = ANY(%s)
        ORDER BY source_alert_id, updated_at DESC NULLS LAST;
    """, (list(alert_ids),))

    cols = [d[0] for d in cur.description]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]

    cur.close()
    conn.close()

    return {r.get("source_alert_id"): r for r in rows if r.get("source_alert_id")}


def _rxdr_fix10_batch_reviews(alert_ids):
    if not alert_ids:
        return {}

    conn = _rxdr_fix10_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT DISTINCT ON (alert_id)
               alert_id, review_type, review_status, decision, label,
               requested_by, reviewed_by, comment, reason,
               created_at, updated_at
        FROM soc_lead_reviews
        WHERE alert_id = ANY(%s)
        ORDER BY alert_id, updated_at DESC NULLS LAST, created_at DESC NULLS LAST;
    """, (list(alert_ids),))

    cols = [d[0] for d in cur.description]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]

    cur.close()
    conn.close()

    return {r.get("alert_id"): r for r in rows if r.get("alert_id")}


def _rxdr_fix10_status(alert_id, existing, workflow, review):
    raw = str(
        (workflow or {}).get("status")
        or existing.get("workflow_status")
        or existing.get("status")
        or "new"
    ).lower()

    review = review or {}

    review_status = str(review.get("review_status") or "").lower()
    review_type = str(review.get("review_type") or "").lower()
    decision = str(review.get("decision") or "").lower()
    label = str(review.get("label") or "").lower()

    if review_status == "approved":
        if "false" in review_type or "false" in decision or "false" in label:
            return "false_positive", raw

        return "resolved", raw

    if review:
        return "pending_lead_review", raw

    if raw in ["resolved", "submitted", "submitted_to_lead", "closure_requested", "false_positive_requested"]:
        return "pending_lead_review", raw

    return raw or "new", raw


def _rxdr_fix10_assigned(existing, workflow, status, requested_role):
    workflow = workflow or {}

    assigned = str(
        workflow.get("assigned_to")
        or existing.get("assigned_to")
        or existing.get("assigned")
        or existing.get("assignee")
        or ""
    ).strip()

    if assigned and assigned.lower() != "unassigned":
        return assigned

    queue_hint = str(existing.get("queue") or existing.get("role") or requested_role or "").lower()
    status_l = str(status or "").lower()

    if "l2" in queue_hint or "l2" in status_l or "escalated" in status_l:
        return "l2-analyst-01"

    return "l1-analyst-01"


def _rxdr_fix5_patch_object(obj, requested_role=""):
    alert_objects = []
    _rxdr_fix10_collect_alert_objects(obj, alert_objects)

    alert_ids = sorted(set(aid for aid, _ in alert_objects))

    try:
        workflows = _rxdr_fix10_batch_workflows(alert_ids)
    except Exception as e:
        workflows = {}
        print("RXDR FIX10 workflow batch warning:", e)

    try:
        reviews = _rxdr_fix10_batch_reviews(alert_ids)
    except Exception as e:
        reviews = {}
        print("RXDR FIX10 review batch warning:", e)

    for alert_id, item in alert_objects:
        workflow = workflows.get(alert_id, {})
        review = reviews.get(alert_id, {})

        status, raw_status = _rxdr_fix10_status(alert_id, item, workflow, review)
        assigned = _rxdr_fix10_assigned(item, workflow, status, requested_role)

        queue = str(item.get("queue") or requested_role or "").lower()
        if not queue:
            queue = "soc_l2" if assigned == "l2-analyst-01" else "soc_l1"

        lock = item.get("lock") or item.get("lock_reason") or ""
        if status == "pending_lead_review":
            lock = "submitted to lead"

        item["status"] = status
        item["workflow_status"] = status
        item["raw_status"] = raw_status
        item["assigned_to"] = assigned
        item["assigned"] = assigned
        item["assignee"] = assigned
        item["queue"] = queue
        item["lock"] = lock
        item["lock_reason"] = lock
        item["authoritative_workflow"] = {
            "status": status,
            "raw_status": raw_status,
            "assigned_to": assigned,
            "queue": queue,
            "lock": lock
        }

    return obj


# RXDR FIX 10 Batch Role Queue Enrichment


# ============================================================
# RXDR FIX 15 Role Queue Closed Archive Source
# Adds closed/resolved workflow rows back into role queue API.
# This makes SOC L1/L2 Closed filters and SOC Lead Closed Archive functional.
# ============================================================

import json as _rxdr_fix15_json
from fastapi.responses import JSONResponse as _rxdr_fix15_JSONResponse
from starlette.responses import Response as _rxdr_fix15_Response


def _rxdr_fix15_conn():
    if "_rxdr_f1b_pg_conn" in globals():
        return _rxdr_f1b_pg_conn()

    import psycopg2
    return psycopg2.connect(
        host="postgres",
        port=5432,
        dbname="raqeebxdr",
        user="raqeeb",
        password="raqeeb"
    )


def _rxdr_fix15_iso(v):
    try:
        return v.isoformat()
    except Exception:
        return v


def _rxdr_fix15_owner_role(row):
    assigned = str(row.get("assigned_to") or "").lower()
    requested = str(row.get("requested_by") or "").lower()

    if assigned.startswith("l2") or requested.startswith("l2"):
        return "soc_l2"

    return "soc_l1"


def _rxdr_fix15_status(row):
    wf_status = str(row.get("workflow_status") or row.get("status") or "").lower()
    review_type = str(row.get("review_type") or "").lower()
    decision = str(row.get("decision") or "").lower()

    if "false" in wf_status or "false" in review_type or "false" in decision:
        return "false_positive"

    return "resolved"



def _rxdr_fix15_fetch_alert_risk_context(alert_id):
    if not alert_id:
        return {}

    try:
        import os
        import requests

        os_url = globals().get("OPENSEARCH_URL") or os.getenv("OPENSEARCH_URL", "http://opensearch:9200")
        os_url = str(os_url).rstrip("/")

        body = {
            "size": 1,
            "query": {
                "bool": {
                    "should": [
                        {"ids": {"values": [alert_id]}},
                        {"term": {"alert_id.keyword": alert_id}},
                        {"term": {"display_id.keyword": alert_id}},
                    ],
                    "minimum_should_match": 1,
                }
            },
            "_source": [
                "alert_id",
                "display_id",
                "risk_score",
                "risk_band",
                "risk_level",
                "severity",
                "priority",
                "risk_formula_version",
                "risk_components",
                "ml",
                "xai_summary",
                "risk_explanation",
                "top_risk_drivers",
                "event_count",
                "event_ids",
                "latest_event_id",
                "dedupe_key",
                "correlation_scope",
                "detection_id",
            ],
        }

        response = requests.post(
            f"{os_url}/sec-alerts-000001/_search",
            json=body,
            timeout=5,
        )
        response.raise_for_status()

        hits = response.json().get("hits", {}).get("hits", [])
        if not hits:
            return {}

        src = hits[0].get("_source") or {}
        if isinstance(src, dict):
            return src

    except Exception:
        return {}

    return {}

def _rxdr_fix15_fetch_closed_archive_rows(role):
    conn = _rxdr_fix15_conn()
    cur = conn.cursor()

    cur.execute("""
        WITH latest_wf AS (
            SELECT DISTINCT ON (source_alert_id)
                   source_alert_id,
                   case_id,
                   status,
                   assigned_to,
                   severity,
                   title,
                   priority,
                   updated_at,
                   version
            FROM case_workflow_state
            WHERE source_alert_id IS NOT NULL
            ORDER BY source_alert_id, updated_at DESC NULLS LAST
        ),
        latest_approved AS (
            SELECT DISTINCT ON (alert_id)
                   alert_id,
                   case_id,
                   rule_id,
                   review_type,
                   review_status,
                   decision,
                   label,
                   requested_by,
                   reviewed_by,
                   reason,
                   comment,
                   created_at,
                   updated_at
            FROM soc_lead_reviews
            WHERE review_status = 'approved'
            ORDER BY alert_id, updated_at DESC NULLS LAST, created_at DESC NULLS LAST
        )
        SELECT
            wf.source_alert_id,
            wf.case_id AS workflow_case_id,
            wf.status AS workflow_status,
            wf.assigned_to,
            wf.severity,
            wf.title,
            wf.priority,
            wf.updated_at AS workflow_updated_at,
            wf.version,
            ar.case_id AS review_case_id,
            ar.rule_id,
            ar.review_type,
            ar.review_status,
            ar.decision,
            ar.label,
            ar.requested_by,
            ar.reviewed_by,
            ar.reason,
            ar.comment,
            ar.created_at AS review_created_at,
            ar.updated_at AS review_updated_at
        FROM latest_wf wf
        LEFT JOIN latest_approved ar
          ON ar.alert_id = wf.source_alert_id
        WHERE
            wf.status IN ('closed_approved', 'closed_false_positive', 'resolved', 'false_positive')
            OR ar.review_status = 'approved'
        ORDER BY COALESCE(ar.updated_at, wf.updated_at) DESC NULLS LAST;
    """)

    cols = [d[0] for d in cur.description]
    db_rows = [dict(zip(cols, r)) for r in cur.fetchall()]

    cur.close()
    conn.close()

    out = []

    for row in db_rows:
        owner_role = _rxdr_fix15_owner_role(row)

        if role in ("soc_l1", "soc_l2") and owner_role != role:
            continue

        alert_id = row.get("source_alert_id")
        if not alert_id:
            continue

        final_status = _rxdr_fix15_status(row)
        assigned_to = row.get("assigned_to") or (
            "l2-analyst-01" if owner_role == "soc_l2" else "l1-analyst-01"
        )

        case_id = row.get("review_case_id") or row.get("workflow_case_id")
        risk_ctx = _rxdr_fix15_fetch_alert_risk_context(alert_id)

        item = {
            "alert_id": alert_id,
            "display_id": risk_ctx.get("display_id") or alert_id,
            "raw_alert_id": risk_ctx.get("alert_id") or alert_id,
            "case_id": case_id,
            "status": final_status,
            "workflow_status": final_status,
            "raw_status": row.get("workflow_status"),
            "assigned_to": assigned_to,
            "assigned": assigned_to,
            "assignee": assigned_to,
            "severity": risk_ctx.get("severity") or row.get("severity") or "",
            "priority": risk_ctx.get("priority") or row.get("priority") or "",
            "risk_score": risk_ctx.get("risk_score", ""),
            "risk_band": risk_ctx.get("risk_band", ""),
            "risk_level": risk_ctx.get("risk_level", ""),
            "risk_formula_version": risk_ctx.get("risk_formula_version", ""),
            "risk_components": risk_ctx.get("risk_components", {}),
            "ml": risk_ctx.get("ml", {}),
            "xai_summary": risk_ctx.get("xai_summary", ""),
            "risk_explanation": risk_ctx.get("risk_explanation", []),
            "top_risk_drivers": risk_ctx.get("top_risk_drivers", []),
            "event_count": risk_ctx.get("event_count"),
            "event_ids": risk_ctx.get("event_ids", []),
            "latest_event_id": risk_ctx.get("latest_event_id"),
            "dedupe_key": risk_ctx.get("dedupe_key"),
            "correlation_scope": risk_ctx.get("correlation_scope"),
            "detection_id": risk_ctx.get("detection_id"),
            "rule_id": row.get("rule_id") or "",
            "rule_name": row.get("title") or "Closed SOC workflow alert",
            "queue": owner_role,
            "routing": {
                "recommended_queue": owner_role,
                "priority": risk_ctx.get("priority") or row.get("priority") or "closed",
                "reasons": ["closed_archive"]
            },
            "lock": "closed archive",
            "lock_reason": "closed archive",
            "review_type": row.get("review_type"),
            "review_status": row.get("review_status"),
            "decision": row.get("decision"),
            "label": row.get("label"),
            "submitted_by": row.get("requested_by"),
            "requested_by": row.get("requested_by"),
            "approved_by": row.get("reviewed_by") or "soc-lead-01",
            "reviewed_by": row.get("reviewed_by") or "soc-lead-01",
            "resolved_by_role": owner_role,
            "resolved_by": assigned_to,
            "closed_at": _rxdr_fix15_iso(row.get("review_updated_at") or row.get("workflow_updated_at")),
            "updated_at": _rxdr_fix15_iso(row.get("review_updated_at") or row.get("workflow_updated_at")),
            "authoritative_workflow": {
                "status": final_status,
                "raw_status": row.get("workflow_status"),
                "assigned_to": assigned_to,
                "queue": owner_role,
                "lock": "closed archive",
                "case_id": case_id,
                "approved_by": row.get("reviewed_by") or "soc-lead-01",
                "submitted_by": row.get("requested_by"),
                "resolved_by_role": owner_role
            }
        }

        out.append(item)

    return out


def _rxdr_fix15_is_closed_item(item):
    st = str(
        item.get("workflow_status")
        or item.get("status")
        or (item.get("authoritative_workflow") or {}).get("status")
        or ""
    ).lower()

    raw = str(
        item.get("raw_status")
        or (item.get("authoritative_workflow") or {}).get("raw_status")
        or ""
    ).lower()

    return st in ("resolved", "false_positive", "closed", "closed_approved", "closed_false_positive") or \
           raw in ("resolved", "false_positive", "closed_approved", "closed_false_positive")


def _rxdr_fix15_item_id(item):
    return item.get("alert_id") or item.get("display_id") or item.get("_id") or item.get("id") or ""


def _rxdr_fix15_patch_queue_response(data, role):
    if not isinstance(data, dict):
        return data

    original_queue = data.get("queue")
    if not isinstance(original_queue, list):
        original_queue = []

    archive_rows = _rxdr_fix15_fetch_closed_archive_rows(role)
    archive_by_id = {_rxdr_fix15_item_id(x): x for x in archive_rows if _rxdr_fix15_item_id(x)}

    merged = []
    seen = set()

    for item in original_queue:
        if not isinstance(item, dict):
            continue

        aid = _rxdr_fix15_item_id(item)
        if not aid:
            continue

        archive_item = archive_by_id.get(aid)

        if _rxdr_fix15_is_closed_item(item):
            if archive_item:
                owner_role = archive_item.get("resolved_by_role")
                if role in ("soc_l1", "soc_l2") and owner_role != role:
                    continue

                item.update(archive_item)

        if aid not in seen:
            merged.append(item)
            seen.add(aid)

    for item in archive_rows:
        aid = _rxdr_fix15_item_id(item)
        if aid and aid not in seen:
            merged.append(item)
            seen.add(aid)

    data["queue"] = merged
    data["closed_archive"] = archive_rows

    counts = data.get("counts")
    if not isinstance(counts, dict):
        counts = {}

    counts["closed_archive"] = len(archive_rows)
    counts["queue_total_after_archive_merge"] = len(merged)
    data["counts"] = counts

    data["archive_source"] = {
        "schema_version": "raqeeb.soc.role_workflow.archive.fix15",
        "role": role,
        "closed_archive_count": len(archive_rows),
        "queue_total_after_archive_merge": len(merged)
    }

    return data


@app.middleware("http")
async def _rxdr_fix15_role_queue_closed_archive_middleware(request, call_next):
    response = await call_next(request)

    try:
        if request.method.upper() != "GET":
            return response

        if request.url.path != "/api/soc/role-workflow/queue":
            return response

        role = request.query_params.get("role") or "soc_l1"
        if role not in ("soc_l1", "soc_l2", "soc_lead"):
            return response

        body = b""
        async for chunk in response.body_iterator:
            body += chunk

        try:
            data = _rxdr_fix15_json.loads(body.decode("utf-8"))
        except Exception:
            headers = dict(response.headers)
            headers.pop("content-length", None)
            return _rxdr_fix15_Response(
                content=body,
                status_code=response.status_code,
                headers=headers,
                media_type=getattr(response, "media_type", None)
            )

        data = _rxdr_fix15_patch_queue_response(data, role)

        return _rxdr_fix15_JSONResponse(
            data,
            status_code=response.status_code,
            headers={
                "Cache-Control": "no-store",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
                "Access-Control-Allow-Headers": "*"
            }
        )

    except Exception as e:
        return _rxdr_fix15_JSONResponse(
            {
                "schema_version": "raqeeb.soc.role_workflow.archive.fix15_error",
                "status": "error",
                "error": str(e)
            },
            status_code=500,
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
                "Access-Control-Allow-Headers": "*"
            }
        )


# RXDR FIX 15 Role Queue Closed Archive Source

# RXDR FIX 20A SOC LEAD DECISION SEMANTICS START
# Backend-first SOC Lead workflow correction:
# - Approve Closure / False Positive closes the review and clears stale pending reviews.
# - Return to Analyst returns to the requesting analyst, not SOC Lead.
# - Assign L1/L2 explicitly reassigns ownership.
# - Closed archive should not be returned through lead_reject_return; use future reopen flow.
import os as _rxdr20_os
import re as _rxdr20_re
import json as _rxdr20_json
import uuid as _rxdr20_uuid
from fastapi.responses import JSONResponse as _RXDR20JSONResponse

_RXDR20_ACTIONS = {
    "lead_approve_closure",
    "lead_approve_false_positive",
    "lead_reject_return",
    "lead_assign_l1",
    "lead_assign_l2",
    "lead_reopen_investigation",
}

_RXDR20_COL_CACHE = {}


def _rxdr20_dsn():
    dsn = (
        _rxdr20_os.getenv("DATABASE_URL")
        or _rxdr20_os.getenv("POSTGRES_DSN")
        or _rxdr20_os.getenv("RXDR_DATABASE_URL")
    )

    if dsn:
        dsn = dsn.replace("postgresql+asyncpg://", "postgresql://")
        dsn = dsn.replace("postgres+asyncpg://", "postgresql://")
        return dsn

    user = _rxdr20_os.getenv("POSTGRES_USER", "raqeeb")
    password = _rxdr20_os.getenv("POSTGRES_PASSWORD", "raqeeb")
    host = _rxdr20_os.getenv("POSTGRES_HOST", "postgres")
    port = _rxdr20_os.getenv("POSTGRES_PORT", "5432")
    db = _rxdr20_os.getenv("POSTGRES_DB", "raqeebxdr")

    return f"postgresql://{user}:{password}@{host}:{port}/{db}"



def _rxdr20_json_safe(value):
    import datetime as _dt
    import decimal as _decimal
    import uuid as _uuid

    if value is None:
        return None

    if isinstance(value, (_dt.datetime, _dt.date, _dt.time)):
        return value.isoformat()

    if isinstance(value, _decimal.Decimal):
        return float(value)

    if isinstance(value, _uuid.UUID):
        return str(value)

    if isinstance(value, dict):
        return {str(k): _rxdr20_json_safe(v) for k, v in value.items()}

    if isinstance(value, (list, tuple, set)):
        return [_rxdr20_json_safe(v) for v in value]

    return value


async def _rxdr20_connect():
    import asyncpg
    return await asyncpg.connect(_rxdr20_dsn())


async def _rxdr20_columns(conn, table_name):
    if table_name in _RXDR20_COL_CACHE:
        return _RXDR20_COL_CACHE[table_name]

    rows = await conn.fetch(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = $1
        """,
        table_name,
    )

    cols = {r["column_name"] for r in rows}
    _RXDR20_COL_CACHE[table_name] = cols
    return cols


def _rxdr20_action_from_request(path, payload):
    for key in ("action", "workflow_action", "data_buyer_action", "soc_action"):
        value = payload.get(key)
        if isinstance(value, str) and value in _RXDR20_ACTIONS:
            return value

    for action in _RXDR20_ACTIONS:
        if action in path:
            return action

    return None


def _rxdr20_alert_from_request(path, payload):
    for key in ("alert_id", "display_id", "selected_alert", "alertId", "id"):
        value = payload.get(key)
        if isinstance(value, str) and value.startswith("RXDR-ALERT-"):
            return value

    m = _rxdr20_re.search(r"RXDR-ALERT-[A-Z0-9]+", path)
    if m:
        return m.group(0)

    return None


def _rxdr20_queue_for_assignee(assignee):
    assignee = str(assignee or "")

    if assignee.startswith("l2-"):
        return "soc_l2"

    if assignee.startswith("l1-"):
        return "soc_l1"

    if assignee == "soc-lead-01":
        return "soc_lead"

    return "soc_l1"


async def _rxdr20_latest_workflow(conn, alert_id):
    rows = await conn.fetch(
        """
        SELECT *
        FROM case_workflow_state
        WHERE source_alert_id = $1
        ORDER BY updated_at DESC NULLS LAST, version DESC NULLS LAST, case_id DESC NULLS LAST
        LIMIT 1
        """,
        alert_id,
    )
    return dict(rows[0]) if rows else None


async def _rxdr20_latest_review(conn, alert_id, pending_only=False):
    where = "WHERE alert_id = $1"
    if pending_only:
        where += " AND review_status = 'pending_review'"

    rows = await conn.fetch(
        f"""
        SELECT *
        FROM soc_lead_reviews
        {where}
        ORDER BY updated_at DESC NULLS LAST, created_at DESC NULLS LAST, review_id DESC NULLS LAST
        LIMIT 1
        """,
        alert_id,
    )
    return dict(rows[0]) if rows else None


async def _rxdr20_clear_stale_pending_reviews(conn, alert_id, keep_review_id=None):
    if keep_review_id:
        await conn.execute(
            """
            UPDATE soc_lead_reviews
            SET review_status = 'superseded',
                decision = 'superseded_by_later_lead_decision',
                reviewed_by = COALESCE(reviewed_by, 'soc-lead-01'),
                comment = CASE
                    WHEN COALESCE(comment, '') = '' THEN 'Superseded by later SOC Lead decision.'
                    ELSE comment
                END,
                updated_at = NOW()
            WHERE alert_id = $1
              AND review_status = 'pending_review'
              AND review_id <> $2
            """,
            alert_id,
            keep_review_id,
        )
    else:
        await conn.execute(
            """
            UPDATE soc_lead_reviews
            SET review_status = 'superseded',
                decision = 'superseded_by_later_lead_decision',
                reviewed_by = COALESCE(reviewed_by, 'soc-lead-01'),
                comment = CASE
                    WHEN COALESCE(comment, '') = '' THEN 'Superseded by later SOC Lead decision.'
                    ELSE comment
                END,
                updated_at = NOW()
            WHERE alert_id = $1
              AND review_status = 'pending_review'
            """,
            alert_id,
        )


async def _rxdr20_set_review_decision(
    conn,
    alert_id,
    action,
    reviewed_by,
    reason,
    comment,
):
    latest_pending = await _rxdr20_latest_review(conn, alert_id, pending_only=True)
    latest_any = await _rxdr20_latest_review(conn, alert_id, pending_only=False)
    target = latest_pending or latest_any

    if not target:
        return None

    review_id = target.get("review_id")

    if action == "lead_approve_closure":
        review_status = "approved"
        decision = "closure_approved"
        label = "true_positive"
        review_type = "closure"
    elif action == "lead_approve_false_positive":
        review_status = "approved"
        decision = "false_positive_approved"
        label = "false_positive"
        review_type = "false_positive"
    elif action in {"lead_reject_return", "lead_assign_l1", "lead_assign_l2"}:
        review_status = "rejected"
        decision = "returned_to_investigation"
        label = target.get("label") or "returned_to_investigation"
        review_type = target.get("review_type") or "closure"
    elif action == "lead_reopen_investigation":
        review_status = "reopened"
        decision = "reopen_requested"
        label = "reopened_investigation"
        review_type = target.get("review_type") or "reopen"
    else:
        return target

    await _rxdr20_clear_stale_pending_reviews(conn, alert_id, keep_review_id=review_id)

    await conn.execute(
        """
        UPDATE soc_lead_reviews
        SET review_status = $2,
            decision = $3,
            label = $4,
            review_type = $5,
            reviewed_by = $6,
            reason = COALESCE(NULLIF($7, ''), reason),
            comment = COALESCE(NULLIF($8, ''), comment),
            updated_at = NOW()
        WHERE review_id = $1
        """,
        review_id,
        review_status,
        decision,
        label,
        review_type,
        reviewed_by,
        reason,
        comment,
    )

    updated = await conn.fetchrow(
        """
        SELECT *
        FROM soc_lead_reviews
        WHERE review_id = $1
        """,
        review_id,
    )

    return dict(updated) if updated else target


async def _rxdr20_update_workflow(
    conn,
    alert_id,
    status,
    assigned_to,
    queue,
    lock_text,
    raw_status=None,
    closure_disposition=None,
    case_id=None,
):
    cols = await _rxdr20_columns(conn, "case_workflow_state")

    set_exprs = []
    args = [alert_id]
    i = 2

    def add(col, val):
        nonlocal i
        if col in cols:
            set_exprs.append(f"{col} = ${i}")
            args.append(val)
            i += 1

    add("status", status)
    add("assigned_to", assigned_to)
    add("queue", queue)
    add("lock", lock_text)
    add("raw_status", raw_status or status)
    add("closure_disposition", closure_disposition)

    if "updated_at" in cols:
        set_exprs.append("updated_at = NOW()")

    if "version" in cols:
        set_exprs.append("version = COALESCE(version, 0) + 1")

    if not set_exprs:
        return {"updated": 0, "inserted": 0}

    sql = f"""
        UPDATE case_workflow_state
        SET {", ".join(set_exprs)}
        WHERE source_alert_id = $1
    """

    result = await conn.execute(sql, *args)
    updated = int(result.split()[-1]) if result.startswith("UPDATE ") else 0

    if updated > 0:
        return {"updated": updated, "inserted": 0}

    insert_cols = []
    insert_vals = []
    insert_args = []

    def insert(col, val):
        if col in cols:
            insert_cols.append(col)
            insert_args.append(val)
            insert_vals.append(f"${len(insert_args)}")

    insert("source_alert_id", alert_id)
    insert("case_id", case_id or f"CASE-{_rxdr20_uuid.uuid4().hex[:16]}")
    insert("status", status)
    insert("assigned_to", assigned_to)
    insert("queue", queue)
    insert("lock", lock_text)
    insert("raw_status", raw_status or status)
    insert("closure_disposition", closure_disposition)
    insert("version", 1)

    if "created_at" in cols:
        insert_cols.append("created_at")
        insert_vals.append("NOW()")

    if "updated_at" in cols:
        insert_cols.append("updated_at")
        insert_vals.append("NOW()")

    if insert_cols:
        await conn.execute(
            f"""
            INSERT INTO case_workflow_state ({", ".join(insert_cols)})
            VALUES ({", ".join(insert_vals)})
            """,
            *insert_args,
        )
        return {"updated": 0, "inserted": 1}

    return {"updated": 0, "inserted": 0}


async def _rxdr20_insert_ml_feedback(conn, review, label, approved_by, reason, comment):
    cols = await _rxdr20_columns(conn, "ml_feedback_queue")
    if not cols:
        return None

    values = {
        "feedback_id": "MLFB-" + _rxdr20_uuid.uuid4().hex[:16],
        "alert_id": review.get("alert_id"),
        "case_id": review.get("case_id"),
        "rule_id": review.get("rule_id") or "RXDR-RULE-0001",
        "source_review_id": review.get("review_id"),
        "analyst_label": label,
        "approved_by": approved_by,
        "reason": reason,
        "comment": comment,
        "status": "approved",
        "training_use": "eligible_for_retraining_queue",
    }

    insert_cols = []
    insert_vals = []
    args = []

    for col, val in values.items():
        if col in cols:
            insert_cols.append(col)
            args.append(val)
            insert_vals.append(f"${len(args)}")

    if "created_at" in cols:
        insert_cols.append("created_at")
        insert_vals.append("NOW()")

    if not insert_cols:
        return None

    await conn.execute(
        f"""
        INSERT INTO ml_feedback_queue ({", ".join(insert_cols)})
        VALUES ({", ".join(insert_vals)})
        """,
        *args,
    )

    os_doc = {
        "schema_version": "raqeeb.ml.approved_feedback.v1",
        "@timestamp": _rxdr_f1b_now(),
        "evidence_type": "approved_soc_feedback",
        "source_table": "ml_feedback_queue",
        **values,
        "ml_usage": {
            "used_for": [
                "model_evaluation",
                "future_retraining_candidate",
                "threshold_tuning",
                "feedback_governance"
            ],
            "production_model_changed": False,
            "promotion_required": True
        }
    }

    try:
        values["opensearch"] = _rxdr_f2a_index(
            "sec-ml-feedback-000001",
            values["feedback_id"],
            os_doc
        )
    except Exception as exc:
        values["opensearch"] = {
            "status": "index_failed",
            "error": str(exc)
        }

    return values


async def _rxdr20_insert_suppression_candidate(conn, review, approved_by, reason):
    cols = await _rxdr20_columns(conn, "suppression_candidates")
    if not cols:
        return None

    values = {
        "candidate_id": "SUPC-" + _rxdr20_uuid.uuid4().hex[:16],
        "alert_id": review.get("alert_id"),
        "rule_id": review.get("rule_id") or "RXDR-RULE-0001",
        "reason": reason,
        "proposed_by": review.get("requested_by") or "unknown",
        "approved_by": approved_by,
        "status": "approved_candidate",
    }

    insert_cols = []
    insert_vals = []
    args = []

    for col, val in values.items():
        if col in cols:
            insert_cols.append(col)
            args.append(val)
            insert_vals.append(f"${len(args)}")

    if "created_at" in cols:
        insert_cols.append("created_at")
        insert_vals.append("NOW()")

    if not insert_cols:
        return None

    await conn.execute(
        f"""
        INSERT INTO suppression_candidates ({", ".join(insert_cols)})
        VALUES ({", ".join(insert_vals)})
        """,
        *args,
    )

    os_doc = {
        "schema_version": "raqeeb.ml.suppression_candidate.v1",
        "@timestamp": _rxdr_f1b_now(),
        "evidence_type": "suppression_candidate",
        "source_table": "suppression_candidates",
        **values,
        "ml_usage": {
            "used_for": [
                "noise_reduction_review",
                "suppression_review",
                "false_positive_reduction"
            ],
            "rule_changed": False,
            "requires_detection_engineering_review": True
        }
    }

    try:
        values["opensearch"] = _rxdr_f2a_index(
            "sec-suppressions-000001",
            values["candidate_id"],
            os_doc
        )
    except Exception as exc:
        values["opensearch"] = {
            "status": "index_failed",
            "error": str(exc)
        }

    return values



def _rxdr20_cors_headers():
    return {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET,POST,PUT,PATCH,DELETE,OPTIONS",
        "Access-Control-Allow-Headers": "*",
        "Access-Control-Max-Age": "86400",
    }


async def _rxdr20_apply_lead_action(payload, path):
    action = _rxdr20_action_from_request(path, payload)
    alert_id = _rxdr20_alert_from_request(path, payload)

    if action not in _RXDR20_ACTIONS:
        return None

    if not alert_id:
        return {
            "status_code": 400,
            "schema_version": "raqeeb.soc.lead_action.fix20a.v1",
            "status": "error",
            "error": "missing_alert_id",
            "action": action,
        }

    reviewed_by = payload.get("reviewed_by") or payload.get("lead") or "soc-lead-01"
    reason = payload.get("reason") or "soc_lead_decision"
    comment = payload.get("comment") or ""

    conn = await _rxdr20_connect()

    try:
        async with conn.transaction():
            latest_workflow = await _rxdr20_latest_workflow(conn, alert_id)
            latest_pending = await _rxdr20_latest_review(conn, alert_id, pending_only=True)
            latest_review = await _rxdr20_latest_review(conn, alert_id, pending_only=False)

            current_status = str((latest_workflow or {}).get("status") or "").lower()

            # Closed Archive is read-only for normal return/assign.
            # Reopening will be a separate explicit lifecycle event.
            if action in {"lead_reject_return", "lead_assign_l1", "lead_assign_l2"}:
                if current_status in {
                    "closed_approved",
                    "closed_false_positive",
                    "resolved",
                    "false_positive",
                } and not latest_pending:
                    return {
                        "status_code": 409,
                        "schema_version": "raqeeb.soc.lead_action.fix20a.v1",
                        "status": "blocked",
                        "error": "closed_archive_requires_reopen",
                        "message": "Closed alerts cannot be returned directly. Use Reopen Investigation first.",
                        "action": action,
                        "alert_id": alert_id,
                    }

            review = None

            if action in {
                "lead_approve_closure",
                "lead_approve_false_positive",
                "lead_reject_return",
                "lead_assign_l1",
                "lead_assign_l2",
                "lead_reopen_investigation",
            }:
                review = await _rxdr20_set_review_decision(
                    conn,
                    alert_id,
                    action,
                    reviewed_by,
                    reason,
                    comment,
                )

            requested_by = (
                payload.get("requested_by")
                or (review or {}).get("requested_by")
                or (latest_pending or {}).get("requested_by")
                or (latest_review or {}).get("requested_by")
                or (latest_workflow or {}).get("assigned_to")
                or "l1-analyst-01"
            )

            if requested_by == "soc-lead-01":
                requested_by = "l1-analyst-01"

            case_id = (
                payload.get("case_id")
                or (review or {}).get("case_id")
                or (latest_pending or {}).get("case_id")
                or (latest_workflow or {}).get("case_id")
            )

            ml_feedback = None
            suppression_candidate = None

            if action == "lead_approve_closure":
                assigned_to = requested_by
                workflow = await _rxdr20_update_workflow(
                    conn,
                    alert_id,
                    status="closed_approved",
                    assigned_to=assigned_to,
                    queue="closed",
                    lock_text="closed archive",
                    raw_status="closed_approved",
                    closure_disposition="true_positive_resolved",
                    case_id=case_id,
                )

                if review:
                    ml_feedback = await _rxdr20_insert_ml_feedback(
                        conn,
                        review,
                        "true_positive",
                        reviewed_by,
                        reason,
                        comment or "SOC Lead approved closure as true positive.",
                    )

            elif action == "lead_approve_false_positive":
                assigned_to = requested_by
                workflow = await _rxdr20_update_workflow(
                    conn,
                    alert_id,
                    status="closed_false_positive",
                    assigned_to=assigned_to,
                    queue="closed",
                    lock_text="closed archive",
                    raw_status="closed_false_positive",
                    closure_disposition="false_positive",
                    case_id=case_id,
                )

                if review:
                    ml_feedback = await _rxdr20_insert_ml_feedback(
                        conn,
                        review,
                        "false_positive",
                        reviewed_by,
                        reason,
                        comment or "SOC Lead approved false positive.",
                    )
                    suppression_candidate = await _rxdr20_insert_suppression_candidate(
                        conn,
                        review,
                        reviewed_by,
                        reason,
                    )

            elif action == "lead_reject_return":
                assigned_to = requested_by
                queue = _rxdr20_queue_for_assignee(assigned_to)

                workflow = await _rxdr20_update_workflow(
                    conn,
                    alert_id,
                    status="returned_to_investigation",
                    assigned_to=assigned_to,
                    queue=queue,
                    lock_text="",
                    raw_status="returned_to_investigation",
                    closure_disposition=None,
                    case_id=case_id,
                )

            elif action == "lead_assign_l1":
                assigned_to = "l1-analyst-01"

                workflow = await _rxdr20_update_workflow(
                    conn,
                    alert_id,
                    status="returned_to_investigation",
                    assigned_to=assigned_to,
                    queue="soc_l1",
                    lock_text="",
                    raw_status="returned_to_investigation",
                    closure_disposition=None,
                    case_id=case_id,
                )

            elif action == "lead_assign_l2":
                assigned_to = "l2-analyst-01"

                workflow = await _rxdr20_update_workflow(
                    conn,
                    alert_id,
                    status="escalated",
                    assigned_to=assigned_to,
                    queue="soc_l2",
                    lock_text="",
                    raw_status="escalated",
                    closure_disposition=None,
                    case_id=case_id,
                )

            elif action == "lead_reopen_investigation":
                assigned_to = "soc-lead-01"

                workflow = await _rxdr20_update_workflow(
                    conn,
                    alert_id,
                    status="reopened_pending_assignment",
                    assigned_to=assigned_to,
                    queue="soc_lead",
                    lock_text="pending assignment",
                    raw_status="reopened_pending_assignment",
                    closure_disposition="reopened",
                    case_id=case_id,
                )

            else:
                workflow = {}

            return {
                "status_code": 200,
                "schema_version": "raqeeb.soc.lead_action.fix20a.v1",
                "status": "ok",
                "action": action,
                "alert_id": alert_id,
                "assigned_to": assigned_to,
                "queue": _rxdr20_queue_for_assignee(assigned_to) if assigned_to != "soc-lead-01" else "soc_lead",
                "review": review,
                "workflow": workflow,
                "ml_feedback": ml_feedback,
                "suppression_candidate": suppression_candidate,
            }

    finally:
        await conn.close()


@app.middleware("http")
async def rxdr_fix20a_soc_lead_action_middleware(request, call_next):
    path = request.url.path

    if request.method.upper() != "POST":
        return await call_next(request)

    if not (
        path.startswith("/api/soc/")
        or path.startswith("/api/governance/")
        or "role-workflow" in path
    ):
        return await call_next(request)

    try:
        raw = await request.body()
        payload = _rxdr20_json.loads(raw.decode("utf-8") or "{}") if raw else {}
        if not isinstance(payload, dict):
            payload = {}
    except Exception:
        payload = {}

    action = _rxdr20_action_from_request(path, payload)

    if action not in _RXDR20_ACTIONS:
        return await call_next(request)

    try:
        result = await _rxdr20_apply_lead_action(payload, path)

        if result is None:
            return await call_next(request)

        status_code = int(result.pop("status_code", 200))
        return _RXDR20JSONResponse(
            _rxdr20_json_safe(result),
            status_code=status_code,
            headers=_rxdr20_cors_headers(),
        )

    except Exception as exc:
        return _RXDR20JSONResponse(
            _rxdr20_json_safe({
                "schema_version": "raqeeb.soc.lead_action.fix20a.v1",
                "status": "error",
                "error": "fix20a_lead_action_failed",
                "detail": str(exc),
                "action": action,
            }),
            status_code=500,
            headers=_rxdr20_cors_headers(),
        )
# RXDR FIX 20A SOC LEAD DECISION SEMANTICS END

# RXDR FIX 20A-3 AUTHORITATIVE ROLE QUEUE STATUS START
# Corrects role queue API rows so authoritative_workflow.status comes from
# latest case_workflow_state, not stale review/alert fields.
from fastapi.responses import JSONResponse as _RXDR20A3JSONResponse
from starlette.responses import Response as _RXDR20A3Response
import json as _rxdr20a3_json
import os as _rxdr20a3_os
import datetime as _rxdr20a3_datetime
import decimal as _rxdr20a3_decimal
import uuid as _rxdr20a3_uuid


def _rxdr20a3_safe(value):
    if value is None:
        return None

    if isinstance(value, (_rxdr20a3_datetime.datetime, _rxdr20a3_datetime.date, _rxdr20a3_datetime.time)):
        return value.isoformat()

    if isinstance(value, _rxdr20a3_decimal.Decimal):
        return float(value)

    if isinstance(value, _rxdr20a3_uuid.UUID):
        return str(value)

    if isinstance(value, dict):
        return {str(k): _rxdr20a3_safe(v) for k, v in value.items()}

    if isinstance(value, (list, tuple, set)):
        return [_rxdr20a3_safe(v) for v in value]

    return value


def _rxdr20a3_alert_id(row):
    if not isinstance(row, dict):
        return ""

    value = (
        row.get("alert_id")
        or row.get("display_id")
        or row.get("_id")
        or row.get("id")
        or ""
    )

    return str(value).strip()


def _rxdr20a3_queue_for_assignee(assignee):
    assignee = str(assignee or "")

    if assignee.startswith("l2-"):
        return "soc_l2"

    if assignee.startswith("l1-"):
        return "soc_l1"

    if assignee == "soc-lead-01":
        return "soc_lead"

    return "soc_l1"


def _rxdr20a3_is_closed_status(status):
    status = str(status or "").lower()

    return status in {
        "closed",
        "closed_approved",
        "closed_false_positive",
        "resolved",
        "false_positive",
    }


def _rxdr20a3_lock_for_status(status):
    status = str(status or "").lower()

    if status in {
        "pending_lead_review",
        "pending_review",
        "submitted",
        "submitted_to_lead",
        "closure_requested",
        "false_positive_requested",
    }:
        return "submitted to lead"

    if _rxdr20a3_is_closed_status(status):
        return "closed archive"

    if status == "reopened_pending_assignment":
        return "pending assignment"

    return ""


def _rxdr20a3_display_status(status, row):
    status = str(status or "").lower()

    if status == "closed_false_positive":
        return "false_positive"

    if status == "closed_approved":
        return "resolved"

    return status


async def _rxdr20a3_connect():
    try:
        return await _rxdr20_connect()
    except NameError:
        import asyncpg

        dsn = (
            _rxdr20a3_os.getenv("DATABASE_URL")
            or _rxdr20a3_os.getenv("POSTGRES_DSN")
            or _rxdr20a3_os.getenv("RXDR_DATABASE_URL")
        )

        if dsn:
            dsn = dsn.replace("postgresql+asyncpg://", "postgresql://")
            dsn = dsn.replace("postgres+asyncpg://", "postgresql://")
        else:
            user = _rxdr20a3_os.getenv("POSTGRES_USER", "raqeeb")
            password = _rxdr20a3_os.getenv("POSTGRES_PASSWORD", "raqeeb")
            host = _rxdr20a3_os.getenv("POSTGRES_HOST", "postgres")
            port = _rxdr20a3_os.getenv("POSTGRES_PORT", "5432")
            db = _rxdr20a3_os.getenv("POSTGRES_DB", "raqeebxdr")
            dsn = f"postgresql://{user}:{password}@{host}:{port}/{db}"

        return await asyncpg.connect(dsn)


async def _rxdr20a3_columns(conn, table_name):
    try:
        return await _rxdr20_columns(conn, table_name)
    except NameError:
        rows = await conn.fetch(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = $1
            """,
            table_name,
        )
        return {r["column_name"] for r in rows}


async def _rxdr20a3_latest_workflows(conn, alert_ids):
    if not alert_ids:
        return {}

    cols = await _rxdr20a3_columns(conn, "case_workflow_state")

    required = ["source_alert_id"]
    optional = [
        "case_id",
        "status",
        "raw_status",
        "assigned_to",
        "closure_disposition",
        "updated_at",
        "version",
    ]

    select_cols = required + [c for c in optional if c in cols]

    order_bits = ["source_alert_id"]

    if "updated_at" in cols:
        order_bits.append("updated_at DESC NULLS LAST")

    if "version" in cols:
        order_bits.append("version DESC NULLS LAST")

    if "case_id" in cols:
        order_bits.append("case_id DESC NULLS LAST")

    sql = f"""
        SELECT DISTINCT ON (source_alert_id)
          {", ".join(select_cols)}
        FROM case_workflow_state
        WHERE source_alert_id = ANY($1::text[])
        ORDER BY {", ".join(order_bits)}
    """

    rows = await conn.fetch(sql, alert_ids)

    return {r["source_alert_id"]: dict(r) for r in rows}


async def _rxdr20a3_pending_review_ids(conn, alert_ids):
    if not alert_ids:
        return set()

    rows = await conn.fetch(
        """
        SELECT DISTINCT alert_id
        FROM soc_lead_reviews
        WHERE alert_id = ANY($1::text[])
          AND review_status = 'pending_review'
        """,
        alert_ids,
    )

    return {r["alert_id"] for r in rows}


def _rxdr20a3_apply_workflow_to_row(row, wf, pending_ids):
    if not isinstance(row, dict):
        return row

    alert_id = _rxdr20a3_alert_id(row)
    aw = dict(row.get("authoritative_workflow") or {})

    if not wf:
        return row

    db_status = str(wf.get("status") or "").strip().lower()
    db_raw_status = str(wf.get("raw_status") or db_status or "").strip().lower()
    assigned_to = str(wf.get("assigned_to") or row.get("assigned_to") or row.get("assigned") or row.get("assignee") or "").strip()

    # Pending review should only win if there is still an actual pending review row.
    if alert_id in pending_ids and db_status in {
        "pending_lead_review",
        "pending_review",
        "submitted",
        "submitted_to_lead",
        "closure_requested",
        "false_positive_requested",
    }:
        canonical_status = "pending_lead_review"
    else:
        canonical_status = db_status or str(row.get("workflow_status") or row.get("status") or "").lower()

    display_status = _rxdr20a3_display_status(canonical_status, row)
    lock_text = _rxdr20a3_lock_for_status(canonical_status)

    owner_queue = _rxdr20a3_queue_for_assignee(assigned_to)

    if canonical_status in {"pending_lead_review", "pending_review", "submitted", "submitted_to_lead"}:
        owner_queue = "soc_lead"

    if canonical_status == "escalated":
        owner_queue = "soc_l2"

    # Keep closed rows attributable to the resolving analyst queue for archive display.
    if _rxdr20a3_is_closed_status(canonical_status):
        owner_queue = _rxdr20a3_queue_for_assignee(assigned_to)

    aw["status"] = display_status
    aw["raw_status"] = db_raw_status or canonical_status
    aw["assigned_to"] = assigned_to
    aw["queue"] = owner_queue
    aw["lock"] = lock_text
    aw["case_id"] = wf.get("case_id") or aw.get("case_id")
    aw["closure_disposition"] = wf.get("closure_disposition") or aw.get("closure_disposition")
    aw["updated_at"] = _rxdr20a3_safe(wf.get("updated_at"))

    row["authoritative_workflow"] = aw
    row["workflow_status"] = display_status
    row["status"] = display_status

    if assigned_to:
        row["assigned_to"] = assigned_to

    row["lock_reason"] = lock_text
    row["lock"] = lock_text
    row["queue"] = owner_queue

    routing = dict(row.get("routing") or {})
    routing["recommended_queue"] = owner_queue
    row["routing"] = routing

    if wf.get("closure_disposition"):
        row["closure_disposition"] = wf.get("closure_disposition")

    return row


async def _rxdr20a3_canonicalize_role_queue_payload(data):
    if not isinstance(data, dict):
        return data

    role = str(data.get("role") or "").strip().lower()

    queue = data.get("queue")
    reviews = data.get("pending_reviews")

    if not isinstance(queue, list):
        queue = []

    if not isinstance(reviews, list):
        reviews = []

    alert_ids = []

    for row in queue + reviews:
        alert_id = _rxdr20a3_alert_id(row)
        if alert_id and alert_id not in alert_ids:
            alert_ids.append(alert_id)

    if not alert_ids:
        return data

    conn = await _rxdr20a3_connect()

    try:
        workflows = await _rxdr20a3_latest_workflows(conn, alert_ids)
        pending_ids = await _rxdr20a3_pending_review_ids(conn, alert_ids)
    finally:
        await conn.close()

    def _rxdr20a3_row_status(row):
        aw = row.get("authoritative_workflow") or {}
        wf = row.get("workflow") or {}
        return str(
            aw.get("status")
            or row.get("workflow_status")
            or row.get("status")
            or wf.get("status")
            or wf.get("workflow_status")
            or ""
        ).strip().lower()

    def _rxdr20a3_row_assigned(row):
        aw = row.get("authoritative_workflow") or {}
        wf = row.get("workflow") or {}
        return str(
            aw.get("assigned_to")
            or row.get("assigned_to")
            or row.get("assigned")
            or row.get("assignee")
            or wf.get("assigned_to")
            or wf.get("assigned")
            or wf.get("assignee")
            or ""
        ).strip().lower()

    def _rxdr20a3_row_visible_for_role(row):
        """
        Canonical SOC role visibility.

        Global contract:
        - L1 sees only L1-owned, L1-submitted, or new/unassigned L1 intake rows.
        - L2 sees only L2-owned or L2-routed rows, including closed archive.
        - Lead sees all supervisory rows.
        """
        row = row or {}
        aw = row.get("authoritative_workflow") or {}
        routing = row.get("routing") or {}

        st = _rxdr20a3_row_status(row)

        assigned = str(
            aw.get("assigned_to")
            or row.get("assigned_to")
            or row.get("assigned")
            or row.get("assignee")
            or ""
        ).strip().lower()

        queue = str(
            aw.get("queue")
            or row.get("queue")
            or routing.get("recommended_queue")
            or row.get("resolved_by_role")
            or ""
        ).strip().lower()

        requested_by = str(
            row.get("requested_by")
            or row.get("submitted_by")
            or row.get("analyst")
            or ""
        ).strip().lower()

        if role == "soc_lead":
            return True

        # Reopened pending assignment is SOC Lead-owned until reassigned.
        if st == "reopened_pending_assignment":
            return False

        if role == "soc_l2":
            if assigned.startswith("l2-"):
                return True
            if queue == "soc_l2" and not assigned.startswith("l1-") and assigned != "soc-lead-01":
                return True
            if requested_by.startswith("l2-") and st in {
                "pending_lead_review",
                "pending_review",
                "submitted",
                "submitted_to_lead",
                "closure_requested",
                "false_positive_requested",
            }:
                return True
            return False

        if role == "soc_l1":
            # L2-owned rows must never appear in L1 operational views.
            if assigned.startswith("l2-") or queue == "soc_l2":
                return False

            # SOC Lead-owned rows belong to Lead unless they are L1-submitted review rows.
            if assigned == "soc-lead-01":
                return requested_by.startswith("l1-")

            if assigned.startswith("l1-"):
                return True

            if requested_by.startswith("l1-"):
                return True

            # New/unassigned intake defaults to L1 unless explicitly routed elsewhere.
            if assigned in ("", "unassigned", "none", "null"):
                return queue in ("", "soc_l1")

            return queue in ("", "soc_l1")

        return True

    data["pending_reviews"] = [
        r for r in reviews
        if _rxdr20a3_alert_id(r) in pending_ids
    ]

    canonical_queue = [
        _rxdr20a3_apply_workflow_to_row(row, workflows.get(_rxdr20a3_alert_id(row)), pending_ids)
        for row in queue
    ]

    data["queue"] = [
        row for row in canonical_queue
        if _rxdr20a3_row_visible_for_role(row)
    ]

    # RXDR GLOBAL QUEUE SORT START
    # Apply final timestamp ordering after archive merge, workflow enrichment,
    # and role visibility filtering. This prevents closed rows and active rows
    # from being interleaved out of chronological order.
    def _rxdr20a3_parse_sort_ts(v):
        if not v:
            return None

        try:
            from datetime import datetime, timezone

            text = str(v).strip()
            if not text:
                return None

            if text.endswith("Z"):
                text = text[:-1] + "+00:00"

            dt = datetime.fromisoformat(text)

            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)

            return dt.timestamp()
        except Exception:
            return None

    def _rxdr20a3_latest_row_ts(row):
        row = row or {}
        aw = row.get("authoritative_workflow") or {}
        wf = row.get("workflow") or {}

        candidates = [
            row.get("updated_at"),
            row.get("closed_at"),
            row.get("workflow_updated_at"),
            row.get("review_updated_at"),
            row.get("created_at"),
            row.get("timestamp"),
            row.get("@timestamp"),
            aw.get("updated_at"),
            aw.get("closed_at"),
            aw.get("created_at"),
            wf.get("updated_at"),
            wf.get("created_at"),
        ]

        parsed = [_rxdr20a3_parse_sort_ts(x) for x in candidates]
        parsed = [x for x in parsed if x is not None]

        return max(parsed) if parsed else 0.0

    data["queue"] = sorted(
        data.get("queue") or [],
        key=_rxdr20a3_latest_row_ts,
        reverse=True,
    )

    data["pending_reviews"] = sorted(
        data.get("pending_reviews") or [],
        key=_rxdr20a3_latest_row_ts,
        reverse=True,
    )

    data["rxdr_global_queue_sort"] = {
        "status": "applied",
        "rule": "latest_timestamp_desc"
    }
    # RXDR GLOBAL QUEUE SORT END

    if isinstance(data.get("counts"), dict):
        data["counts"]["pending_lead_reviews"] = len(data["pending_reviews"])
        data["counts"]["queue_total_after_archive_merge"] = len(data["queue"])
        if role == "soc_l2":
            data["counts"]["l2_visible"] = len(data["queue"])

    # RXDR SOC LEAD FINAL SORT START
    # Final deterministic timestamp ordering after all queue/archive merges.
    # This is especially important for SOC Lead because Lead sees both L1 and L2
    # terminal archives plus pending review rows.
    def _rxdr20a3_final_sort_ts_value(v):
        if not v:
            return None

        try:
            from datetime import datetime, timezone

            text = str(v).strip()
            if not text:
                return None

            if text.endswith("Z"):
                text = text[:-1] + "+00:00"

            dt = datetime.fromisoformat(text)

            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)

            return dt.timestamp(), dt.isoformat().replace("+00:00", "Z")
        except Exception:
            return None

    def _rxdr20a3_final_latest_ts(row):
        row = row or {}
        aw = row.get("authoritative_workflow") or {}
        wf = row.get("workflow") or {}

        candidates = [
            row.get("review_updated_at"),
            row.get("workflow_updated_at"),
            row.get("updated_at"),
            row.get("closed_at"),
            row.get("approved_at"),
            row.get("created_at"),
            row.get("timestamp"),
            row.get("@timestamp"),
            aw.get("updated_at"),
            aw.get("closed_at"),
            aw.get("approved_at"),
            aw.get("created_at"),
            wf.get("updated_at"),
            wf.get("created_at"),
        ]

        best = None

        for candidate in candidates:
            parsed = _rxdr20a3_final_sort_ts_value(candidate)
            if not parsed:
                continue

            if best is None or parsed[0] > best[0]:
                best = parsed

        if best:
            return best

        return (0.0, None)

    def _rxdr20a3_apply_latest_event_at(row):
        row = row or {}
        score, iso_ts = _rxdr20a3_final_latest_ts(row)

        if iso_ts:
            row["latest_event_at"] = iso_ts

            aw = row.get("authoritative_workflow")
            if isinstance(aw, dict):
                aw["latest_event_at"] = iso_ts
                if not aw.get("updated_at"):
                    aw["updated_at"] = iso_ts
                row["authoritative_workflow"] = aw

            if not row.get("updated_at"):
                row["updated_at"] = iso_ts

        row["_rxdr_sort_score"] = score
        return row

    for key in ("queue", "pending_reviews", "closed_archive"):
        if isinstance(data.get(key), list):
            rows = [_rxdr20a3_apply_latest_event_at(r) for r in data.get(key)]
            rows = sorted(rows, key=lambda r: r.get("_rxdr_sort_score") or 0.0, reverse=True)

            for r in rows:
                try:
                    r.pop("_rxdr_sort_score", None)
                except Exception:
                    pass

            data[key] = rows

    data["rxdr_soc_lead_final_sort"] = {
        "status": "applied",
        "rule": "latest_event_at_desc",
        "scope": ["queue", "pending_reviews", "closed_archive"]
    }
    # RXDR SOC LEAD FINAL SORT END

    data["rxdr_fix20a3_authoritative_status"] = True
    data["rxdr_fix20a3_role_visibility"] = {
        "status": "applied",
        "role": role,
        "rule": "soc_l2_excludes_l1_owned_rows_after_authoritative_workflow_applied"
    }

    return data

@app.middleware("http")
async def rxdr_fix20a3_authoritative_role_queue_status_middleware(request, call_next):
    path = request.url.path

    if request.method.upper() != "GET" or path != "/api/soc/role-workflow/queue":
        return await call_next(request)

    response = await call_next(request)

    body = b""
    async for chunk in response.body_iterator:
        body += chunk

    headers = {
        k: v for k, v in dict(response.headers).items()
        if k.lower() not in {"content-length", "transfer-encoding"}
    }

    content_type = str(response.headers.get("content-type") or "")

    if response.status_code != 200 or "application/json" not in content_type.lower():
        return _RXDR20A3Response(
            content=body,
            status_code=response.status_code,
            headers=headers,
            media_type=response.media_type,
        )

    try:
        data = _rxdr20a3_json.loads(body.decode("utf-8"))
        data = await _rxdr20a3_canonicalize_role_queue_payload(data)
        return _RXDR20A3JSONResponse(
            _rxdr20a3_safe(data),
            status_code=response.status_code,
            headers=headers,
        )
    except Exception as exc:
        return _RXDR20A3JSONResponse(
            {
                "schema_version": "raqeeb.soc.role_workflow.queue.fix20a3.v1",
                "status": "error",
                "error": "fix20a3_authoritative_queue_failed",
                "detail": str(exc),
            },
            status_code=500,
        )
# RXDR FIX 20A-3 AUTHORITATIVE ROLE QUEUE STATUS END

# RXDR FIX 20A-4 Clear Stale Lock

# RXDR FIX 20D-CORS SOC Action POST Headers


# RXDR TERMINAL OWNER GUARD START
# Purpose:
# SOC Lead terminal decisions must preserve the analyst/team that submitted
# the alert for approval. Without this, L2-submitted alerts can be closed under
# l1-analyst-01 and vanish from SOC L2 Closed Archive.
def _rxdr_terminal_owner_guard_normalize_owner(owner):
    owner = str(owner or "").strip().lower()

    if owner.startswith("l2-"):
        return "l2-analyst-01"

    if owner.startswith("l1-"):
        return "l1-analyst-01"

    return ""


def _rxdr_terminal_owner_guard_review_owner(alert_id):
    alert_id = str(alert_id or "").strip()
    if not alert_id:
        return ""

    try:
        with _pg_connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT requested_by
                    FROM soc_lead_reviews
                    WHERE alert_id = %s
                      AND COALESCE(requested_by, '') <> ''
                    ORDER BY
                      updated_at DESC NULLS LAST,
                      created_at DESC NULLS LAST,
                      review_id DESC
                    LIMIT 1;
                    """,
                    (alert_id,),
                )
                row = cur.fetchone()

                if not row:
                    return ""

                return _rxdr_terminal_owner_guard_normalize_owner(row[0])
    except Exception as e:
        print("RXDR TERMINAL OWNER GUARD owner lookup warning:", alert_id, e)
        return ""


def _rxdr_terminal_owner_guard_repair_alert(alert_id):
    alert_id = str(alert_id or "").strip()
    if not alert_id:
        return

    owner = _rxdr_terminal_owner_guard_review_owner(alert_id)
    if not owner:
        return

    try:
        with _pg_connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE case_workflow_state
                    SET assigned_to = %s
                    WHERE source_alert_id = %s
                      AND status IN (
                        'closed',
                        'closed_approved',
                        'closed_false_positive',
                        'false_positive',
                        'resolved',
                        'archived_duplicate'
                      )
                      AND assigned_to IS DISTINCT FROM %s;
                    """,
                    (owner, alert_id, owner),
                )
            conn.commit()
    except Exception as e:
        print("RXDR TERMINAL OWNER GUARD repair warning:", alert_id, owner, e)


@app.middleware("http")
async def _rxdr_terminal_owner_guard_middleware(request, call_next):
    response = await call_next(request)

    try:
        path = str(request.url.path or "")
        prefix = "/api/soc/role-workflow/alerts/"
        suffix = "/action"

        if request.method.upper() == "POST" and path.startswith(prefix) and path.endswith(suffix):
            from urllib.parse import unquote

            alert_id = unquote(path[len(prefix):-len(suffix)]).strip("/")
            if alert_id:
                _rxdr_terminal_owner_guard_repair_alert(alert_id)
    except Exception as e:
        print("RXDR TERMINAL OWNER GUARD middleware warning:", e)

    return response
# RXDR TERMINAL OWNER GUARD END

# RXDR CASE DETAIL V4C MIDDLEWARE START
@app.middleware("http")
async def rxdr_case_detail_v4c_middleware(request, call_next):
    """
    Safe override for GET /api/cases/CASE-*.

    Reason:
    - Existing route is still returning HTTP 500 in runtime.
    - This middleware returns minimal clean case detail before the brittle route executes.

    Scope:
    - GET /api/cases/CASE-* only.
    - Does not alter SOC alert workflow.
    - Does not alter queues.
    - Does not alter lead approval.
    """
    path = str(request.url.path or "").rstrip("/")
    method = str(request.method or "").upper()

    if method != "GET":
        return await call_next(request)

    if not path.startswith("/api/cases/"):
        return await call_next(request)

    if path.startswith("/api/cases/from-alert"):
        return await call_next(request)

    if path.endswith("/status") or path.endswith("/notes") or path.endswith("/evidence"):
        return await call_next(request)

    case_id = path.rsplit("/", 1)[-1].strip()

    if not case_id.startswith("CASE-"):
        return await call_next(request)

    from fastapi.responses import JSONResponse

    def iso(v):
        if not v:
            return None
        try:
            return v.isoformat().replace("+00:00", "Z")
        except Exception:
            return str(v)

    def row_to_dict(cols, row):
        if row is None:
            return {}
        if isinstance(row, dict):
            return dict(row)
        if hasattr(row, "keys"):
            try:
                return {k: row[k] for k in row.keys()}
            except Exception:
                pass
        try:
            return dict(zip(cols, row))
        except Exception:
            return {}

    try:
        with _pg_connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        case_id,
                        source_alert_id,
                        COALESCE(title, 'SOC Alert Case') AS title,
                        status AS alert_workflow_status,
                        COALESCE(case_status, 'open') AS case_status,
                        assigned_to,
                        COALESCE(requested_by, assigned_to) AS requested_by,
                        COALESCE(
                          owner_role,
                          CASE
                            WHEN COALESCE(assigned_to, '') LIKE 'l2-%%' THEN 'soc_l2'
                            ELSE 'soc_l1'
                          END
                        ) AS owner_role,
                        severity,
                        priority,
                        created_at,
                        updated_at,
                        version,
                        explicit_case
                    FROM case_workflow_state
                    WHERE case_id = %s
                      AND COALESCE(explicit_case, false) = true
                    LIMIT 1;
                    """,
                    (case_id,),
                )

                cols = [d[0] for d in cur.description]
                row = row_to_dict(cols, cur.fetchone())

        if not row:
            return JSONResponse(
                status_code=404,
                content={"detail": "case not found", "case_id": case_id},
            )

        case_status = str(row.get("case_status") or "open").lower()
        if case_status not in ("open", "closed"):
            case_status = "open"

        assigned_to = row.get("assigned_to") or "l1-analyst-01"
        requested_by = row.get("requested_by") or assigned_to
        owner_role = row.get("owner_role") or (
            "soc_l2" if str(assigned_to).startswith("l2-") else "soc_l1"
        )

        case_doc = {
            "case_id": row.get("case_id"),
            "id": row.get("case_id"),
            "source_alert_id": row.get("source_alert_id"),
            "title": "SOC Alert Case",
            "status": case_status,
            "case_status": case_status,
            "is_open": case_status != "closed",
            "alert_workflow_status": row.get("alert_workflow_status"),
            "assigned_to": assigned_to,
            "requested_by": requested_by,
            "owner_role": owner_role,
            "severity": row.get("severity"),
            "priority": row.get("priority"),
            "created_at": iso(row.get("created_at")),
            "updated_at": iso(row.get("updated_at")),
            "version": row.get("version"),
            "explicit_case": True,
            "alert_count": 1 if row.get("source_alert_id") else 0,
            "evidence_count": 0,
            "response_action_count": 0,
        }

        alerts = []
        if case_doc["source_alert_id"]:
            alerts.append({
                "case_id": case_doc["case_id"],
                "alert_id": case_doc["source_alert_id"],
                "linked_at": None,
            })

        return JSONResponse(
            status_code=200,
            content={
                "status": "ready",
                "schema_version": "raqeeb.case.detail.v4c.middleware",
                "case_status_separate": True,
                "case_id": case_doc["case_id"],
                "case": case_doc,
                "alerts": alerts,
                "evidence": [],
                "evidence_registry": [],
                "response_actions": [],
            },
        )

    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={
                "detail": f"case detail v4c middleware failed: {e}",
                "case_id": case_id,
            },
        )
# RXDR CASE DETAIL V4C MIDDLEWARE END

# RXDR CASE ACTIVITY API START
@app.get("/api/cases/{case_id}/activity")
def rxdr_case_activity(case_id: str) -> dict[str, Any]:
    """
    Safe case activity endpoint v2.

    Uses confirmed tables only:
    - case_evidence
    - case_evidence_registry
    - soc_lead_return_notes
    - workflow_notes via target_id

    Read-only. Does not change SOC alert workflow or case status.
    """
    from datetime import date, datetime
    from decimal import Decimal

    case_id = str(case_id or "").strip()

    if not case_id or case_id in ("case_id", "[object Object]", "undefined", "null"):
        raise HTTPException(status_code=404, detail="case not found")

    def clean(v):
        if isinstance(v, (datetime, date)):
            try:
                return v.isoformat().replace("+00:00", "Z")
            except Exception:
                return str(v)
        if isinstance(v, Decimal):
            return float(v)
        if isinstance(v, dict):
            return {str(k): clean(val) for k, val in v.items()}
        if isinstance(v, (list, tuple)):
            return [clean(x) for x in v]
        return v

    def row_to_dict(cols, row):
        if row is None:
            return {}
        if isinstance(row, dict):
            return {str(k): clean(v) for k, v in row.items()}
        if hasattr(row, "keys"):
            try:
                return {str(k): clean(row[k]) for k in row.keys()}
            except Exception:
                pass
        return {str(k): clean(v) for k, v in zip(cols, row)}

    def fetch_all_dicts(cur):
        cols = [d[0] for d in cur.description]
        return [row_to_dict(cols, r) for r in cur.fetchall()]

    def safe_query(cur, sql, params):
        try:
            cur.execute(sql, params)
            return fetch_all_dicts(cur)
        except Exception:
            return []

    def safe_scalar_count(cur, sql, params):
        try:
            cur.execute(sql, params)
            row = cur.fetchone()
            if row is None:
                return 0
            if isinstance(row, dict):
                return int(list(row.values())[0] or 0)
            if hasattr(row, "keys"):
                keys = list(row.keys())
                return int(row[keys[0]] or 0)
            return int(row[0] or 0)
        except Exception:
            return 0

    def short_text(*values):
        for v in values:
            if v is None:
                continue
            text = str(v).strip()
            if text:
                return text
        return ""

    try:
        with _pg_connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        case_id,
                        source_alert_id,
                        COALESCE(title, 'SOC Alert Case') AS title,
                        status AS alert_workflow_status,
                        COALESCE(case_status, 'open') AS case_status,
                        assigned_to,
                        COALESCE(requested_by, assigned_to) AS requested_by,
                        COALESCE(
                          owner_role,
                          CASE WHEN COALESCE(assigned_to, '') LIKE 'l2-%%' THEN 'soc_l2' ELSE 'soc_l1' END
                        ) AS owner_role,
                        severity,
                        priority,
                        created_at,
                        updated_at,
                        version,
                        explicit_case
                    FROM case_workflow_state
                    WHERE case_id = %s
                      AND COALESCE(explicit_case, false) = true
                    LIMIT 1;
                    """,
                    (case_id,),
                )

                case_cols = [d[0] for d in cur.description]
                case_row = row_to_dict(case_cols, cur.fetchone())

                if not case_row:
                    raise HTTPException(status_code=404, detail="case not found")

                evidence_a = safe_query(
                    cur,
                    """
                    SELECT
                        evidence_id,
                        case_id,
                        evidence_type,
                        title,
                        description,
                        source_uri,
                        sha256,
                        collected_by AS actor,
                        collected_at AS time
                    FROM case_evidence
                    WHERE case_id = %s
                    ORDER BY collected_at DESC NULLS LAST
                    LIMIT 100;
                    """,
                    (case_id,),
                )

                evidence_b = safe_query(
                    cur,
                    """
                    SELECT
                        evidence_id,
                        case_id,
                        alert_id,
                        evidence_type,
                        title,
                        description,
                        created_by AS actor,
                        created_at AS time
                    FROM case_evidence_registry
                    WHERE case_id = %s
                    ORDER BY created_at DESC NULLS LAST
                    LIMIT 100;
                    """,
                    (case_id,),
                )

                lead_notes = safe_query(
                    cur,
                    """
                    SELECT
                        note_id,
                        case_id,
                        alert_id,
                        returned_to,
                        returned_by AS actor,
                        reason,
                        comment,
                        created_at AS time
                    FROM soc_lead_return_notes
                    WHERE case_id = %s
                    ORDER BY created_at DESC NULLS LAST
                    LIMIT 100;
                    """,
                    (case_id,),
                )

                workflow_notes = safe_query(
                    cur,
                    """
                    SELECT
                        note_id,
                        target_id AS case_id,
                        author AS actor,
                        note,
                        created_at AS time
                    FROM workflow_notes
                    WHERE target_id = %s
                    ORDER BY created_at DESC NULLS LAST
                    LIMIT 100;
                    """,
                    (case_id,),
                )

                response_action_count = safe_scalar_count(
                    cur,
                    "SELECT COUNT(*) FROM response_actions WHERE case_id = %s;",
                    (case_id,),
                )

        notes = []

        for r in lead_notes:
            notes.append({
                "type": "note",
                "table": "soc_lead_return_notes",
                "text": short_text(r.get("comment"), r.get("reason")),
                "actor": short_text(r.get("actor"), r.get("returned_by")),
                "time": r.get("time"),
                "raw": clean(r),
            })

        for r in workflow_notes:
            notes.append({
                "type": "note",
                "table": "workflow_notes",
                "text": short_text(r.get("note")),
                "actor": short_text(r.get("actor")),
                "time": r.get("time"),
                "raw": clean(r),
            })

        evidence = []

        for r in evidence_a:
            evidence.append({
                "type": "evidence",
                "table": "case_evidence",
                "title": short_text(r.get("title"), r.get("evidence_type"), "Evidence metadata"),
                "description": short_text(r.get("description"), r.get("source_uri"), r.get("sha256")),
                "actor": short_text(r.get("actor")),
                "time": r.get("time"),
                "raw": clean(r),
            })

        for r in evidence_b:
            evidence.append({
                "type": "evidence",
                "table": "case_evidence_registry",
                "title": short_text(r.get("title"), r.get("evidence_type"), "Evidence metadata"),
                "description": short_text(r.get("description")),
                "actor": short_text(r.get("actor")),
                "time": r.get("time"),
                "raw": clean(r),
            })

        notes = sorted(notes, key=lambda x: str(x.get("time") or ""), reverse=True)
        evidence = sorted(evidence, key=lambda x: str(x.get("time") or ""), reverse=True)

        return {
            "status": "ready",
            "schema_version": "raqeeb.case.activity.v2",
            "case_status_separate": True,
            "case_id": case_id,
            "case": clean(case_row),
            "note_count": len(notes),
            "evidence_count": len(evidence),
            "response_action_count": response_action_count,
            "latest_note": notes[0] if notes else None,
            "latest_evidence": evidence[0] if evidence else None,
            "notes": notes,
            "evidence": evidence,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"case activity v2 failed: {e}")
# RXDR CASE ACTIVITY API END


# RXDR PASS1: compatibility alias for legacy SOC role queue route.
# The canonical route is /api/soc/role-workflow/queue.
# Some dashboard builds and older test scripts still call /api/soc/role-queue.
# This middleware rewrites the legacy path before FastAPI routing, preserving query params.
if "rxdr_role_queue_alias_middleware" not in globals():
    from starlette.requests import Request as _RxdrRoleQueueAliasRequest

    @app.middleware("http")
    async def rxdr_role_queue_alias_middleware(request: _RxdrRoleQueueAliasRequest, call_next):
        if request.url.path == "/api/soc/role-queue":
            scope = dict(request.scope)
            scope["path"] = "/api/soc/role-workflow/queue"
            request = _RxdrRoleQueueAliasRequest(scope, request.receive)
        return await call_next(request)

# RXDR PASS1B: explicit compatibility endpoint for legacy SOC role queue route.
# Canonical endpoint: /api/soc/role-workflow/queue
# Legacy endpoint:    /api/soc/role-queue
# This route dynamically invokes the existing canonical endpoint implementation,
# then normalizes the response contract so the legacy route exposes the same
# structural fields expected from the canonical queue response.
if "rxdr_pass1b_legacy_role_queue_alias_v2" not in globals():
    import inspect as _rxdr_pass1b_inspect
    from fastapi import HTTPException as _rxdr_pass1b_HTTPException

    def _rxdr_pass1b_normalize_role_queue_contract(payload, role: str):
        if not isinstance(payload, dict):
            return payload

        counts = payload.setdefault("counts", {})
        queue = payload.get("queue") or []
        closed_archive = payload.get("closed_archive") or []

        counts.setdefault("closed_archive", len(closed_archive))
        counts.setdefault(
            "queue_total_after_archive_merge",
            len(queue) + len(closed_archive)
        )

        payload.setdefault("closed_archive", closed_archive)
        payload.setdefault("archive_source", {
            "schema_version": "raqeeb.soc.role_workflow.archive.fix15",
            "role": role,
            "closed_archive_count": counts.get("closed_archive", len(closed_archive)),
            "queue_total_after_archive_merge": counts.get(
                "queue_total_after_archive_merge",
                len(queue) + len(closed_archive)
            )
        })

        payload.setdefault("pending_reviews", [])
        payload.setdefault("pending_response_actions", [])
        payload.setdefault("queue", [])
        payload.setdefault("actions", [])
        payload.setdefault("allowed_roles", ["soc_l1", "soc_l2", "soc_lead"])
        payload.setdefault("allowed_statuses", ["new", "investigating", "resolved"])

        return payload

    @app.get("/api/soc/role-queue")
    async def rxdr_pass1b_legacy_role_queue_alias_v2(role: str = "soc_l1"):
        for route in app.routes:
            if getattr(route, "path", None) == "/api/soc/role-workflow/queue":
                endpoint = getattr(route, "endpoint", None)
                if endpoint is None:
                    break

                result = endpoint(role=role)
                if _rxdr_pass1b_inspect.isawaitable(result):
                    result = await result

                return _rxdr_pass1b_normalize_role_queue_contract(result, role)

        raise _rxdr_pass1b_HTTPException(
            status_code=500,
            detail="Canonical SOC role workflow queue endpoint is not registered"
        )

# RXDR PASS2 PUBLIC ROLE QUEUE CONTRACT SANITIZER
# Purpose:
#   Keep /api/soc/role-workflow/queue and /api/soc/role-queue contracts identical.
#   Internal rxdr_fix* marker fields are implementation diagnostics, not public API fields.
import json as _rxdr_pass2_json
from starlette.responses import Response as _RxdrPass2Response
from fastapi.responses import JSONResponse as _RxdrPass2JSONResponse

_RXDR_PASS2_ROLE_QUEUE_PATHS = {
    "/api/soc/role-workflow/queue",
    "/api/soc/role-queue",
}

_RXDR_PASS2_INTERNAL_ROLE_QUEUE_KEYS = {
    "rxdr_fix20a3_authoritative_status",
    "rxdr_fix20a3_role_visibility",
    "rxdr_global_queue_sort",
    "rxdr_soc_lead_final_sort",
}

@app.middleware("http")
async def rxdr_pass2_public_role_queue_contract_sanitizer(request, call_next):
    response = await call_next(request)

    if request.url.path not in _RXDR_PASS2_ROLE_QUEUE_PATHS:
        return response

    if response.status_code >= 400:
        return response

    content_type = response.headers.get("content-type", "")
    if "application/json" not in content_type:
        return response

    body = b""
    async for chunk in response.body_iterator:
        body += chunk

    try:
        payload = _rxdr_pass2_json.loads(body.decode("utf-8"))
    except Exception:
        return _RxdrPass2Response(
            content=body,
            status_code=response.status_code,
            media_type=content_type or "application/json",
        )

    if isinstance(payload, dict):
        for key in _RXDR_PASS2_INTERNAL_ROLE_QUEUE_KEYS:
            payload.pop(key, None)

    new_response = _RxdrPass2JSONResponse(
        status_code=response.status_code,
        content=payload,
    )

    for header_name, header_value in response.headers.items():
        hn = header_name.lower()
        if hn not in {"content-length", "content-type"}:
            new_response.headers[header_name] = header_value

    origin = request.headers.get("origin")
    if origin:
        new_response.headers["Access-Control-Allow-Origin"] = origin
        new_response.headers["Vary"] = "Origin"
        new_response.headers["Access-Control-Allow-Methods"] = "GET,POST,PUT,PATCH,DELETE,OPTIONS"
        new_response.headers["Access-Control-Allow-Headers"] = "Authorization,Content-Type,Accept,Origin,User-Agent,Cache-Control,Pragma"
    elif "access-control-allow-origin" not in {k.lower() for k in new_response.headers.keys()}:
        new_response.headers["Access-Control-Allow-Origin"] = "*"

    return new_response

# RXDR PASS2C SOC QUEUE PROJECTION NORMALIZER
# Purpose:
#   Preserve correlated alert fields in SOC queue rows after Pass 2B.
#   This does not change workflow ownership, allowed actions, role behavior, or alert state.
import os as _rxdr_pass2c_os
import requests as _rxdr_pass2c_requests
import json as _rxdr_pass2c_json
from fastapi.responses import JSONResponse as _RxdrPass2CJSONResponse
from starlette.responses import Response as _RxdrPass2CResponse

_RXDR_PASS2C_QUEUE_PATHS = {
    "/api/soc/role-workflow/queue",
    "/api/soc/role-queue",
}

_RXDR_PASS2C_OS_URL = _rxdr_pass2c_os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
_RXDR_PASS2C_ALERT_INDEX = _rxdr_pass2c_os.getenv("ALERT_INDEX", "sec-alerts-000001")


def _rxdr_pass2c_find_alert_doc(alert_ref):
    alert_ref = str(alert_ref or "").strip()
    if not alert_ref:
        return {}

    body = {
        "size": 1,
        "query": {
            "bool": {
                "should": [
                    {"term": {"display_id.keyword": alert_ref}},
                    {"term": {"alert_id.keyword": alert_ref}},
                    {"term": {"_id": alert_ref}},
                ],
                "minimum_should_match": 1,
            }
        },
    }

    try:
        url = f"{_RXDR_PASS2C_OS_URL}/{_RXDR_PASS2C_ALERT_INDEX}/_search"
        r = _rxdr_pass2c_requests.post(url, json=body, timeout=3)
        if r.status_code >= 400:
            return {}
        hits = r.json().get("hits", {}).get("hits", [])
        if not hits:
            return {}
        src = hits[0].get("_source") or {}
        src["_id"] = hits[0].get("_id")
        return src
    except Exception:
        return {}


def _rxdr_pass2c_enrich_queue_row(row):
    if not isinstance(row, dict):
        return row

    alert_ref = (
        row.get("display_id")
        or row.get("alert_id")
        or row.get("raw_alert_id")
        or row.get("_id")
    )

    src = _rxdr_pass2c_find_alert_doc(alert_ref)

    # Preserve existing public alert_id behavior. In this codebase, queue alert_id
    # is often the display ID used by frontend/workflow routes.
    src_display_id = src.get("display_id")
    src_raw_alert_id = src.get("alert_id") or src.get("_id")

    if src_display_id:
        row.setdefault("display_id", src_display_id)
    elif str(row.get("alert_id") or "").startswith("RXDR-ALERT-"):
        row.setdefault("display_id", row.get("alert_id"))

    if src_raw_alert_id:
        row.setdefault("raw_alert_id", src_raw_alert_id)

    for key in [
        "event_count",
        "event_ids",
        "latest_event_id",
        "dedupe_key",
        "correlation_scope",
        "detection_id",
    ]:
        if row.get(key) in (None, "", []):
            value = src.get(key)
            if value not in (None, "", []):
                row[key] = value

    if row.get("owner_queue") in (None, ""):
        row["owner_queue"] = row.get("queue") or row.get("authoritative_workflow", {}).get("queue")

    return row


def _rxdr_pass2c_enrich_role_queue_payload(payload):
    if not isinstance(payload, dict):
        return payload

    for collection_key in ["queue", "rows", "pending_reviews", "closed_archive"]:
        rows = payload.get(collection_key)
        if isinstance(rows, list):
            payload[collection_key] = [_rxdr_pass2c_enrich_queue_row(r) for r in rows]

    # Keep rows and queue compatible if both are present.
    if "queue" in payload and "rows" in payload:
        if not payload.get("rows") and payload.get("queue"):
            payload["rows"] = payload["queue"]
        elif not payload.get("queue") and payload.get("rows"):
            payload["queue"] = payload["rows"]

    return payload


@app.middleware("http")
async def rxdr_pass2c_soc_queue_projection_normalizer(request, call_next):
    response = await call_next(request)

    if request.url.path not in _RXDR_PASS2C_QUEUE_PATHS:
        return response

    if response.status_code >= 400:
        return response

    content_type = response.headers.get("content-type", "")
    if "application/json" not in content_type:
        return response

    body = b""
    async for chunk in response.body_iterator:
        body += chunk

    try:
        payload = _rxdr_pass2c_json.loads(body.decode("utf-8"))
    except Exception:
        return _RxdrPass2CResponse(
            content=body,
            status_code=response.status_code,
            media_type=content_type or "application/json",
        )

    payload = _rxdr_pass2c_enrich_role_queue_payload(payload)

    new_response = _RxdrPass2CJSONResponse(
        status_code=response.status_code,
        content=payload,
    )

    for header_name, header_value in response.headers.items():
        hn = header_name.lower()
        if hn not in {"content-length", "content-type"}:
            new_response.headers[header_name] = header_value

    origin = request.headers.get("origin")
    if origin:
        new_response.headers["Access-Control-Allow-Origin"] = origin
        new_response.headers["Vary"] = "Origin"
        new_response.headers["Access-Control-Allow-Methods"] = "GET,POST,PUT,PATCH,DELETE,OPTIONS"
        new_response.headers["Access-Control-Allow-Headers"] = "Authorization,Content-Type,Accept,Origin,User-Agent,Cache-Control,Pragma"
    elif "access-control-allow-origin" not in {k.lower() for k in new_response.headers.keys()}:
        new_response.headers["Access-Control-Allow-Origin"] = "*"

    return new_response

# RXDR PASS4B: modular ingestion visibility router.
# Additive only. Does not modify SOC workflow, case workflow, evidence, or response governance.
try:
    from app.pass4b.routes import router as rxdr_pass4b_router
    app.include_router(rxdr_pass4b_router)
except Exception as exc:
    print("RXDR PASS4B router include warning:", exc)
