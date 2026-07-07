#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
from datetime import datetime, timezone
from typing import Any
from urllib import error, parse, request


PG_SERVICE = os.getenv("RXDR_PG_SERVICE", "postgres")
PG_USER = os.getenv("RXDR_PG_USER", "raqeeb")
PG_DB = os.getenv("RXDR_PG_DB", "raqeebxdr")
OS_URL = os.getenv("OPENSEARCH_URL", "http://localhost:9200").rstrip("/")

FEATURE_KEYS = [
    "asset_criticality_score",
    "user_privilege_score",
    "threat_intel_match_count",
    "threat_intel_max_confidence",
    "is_failed_login",
    "is_login_success",
    "hour_of_day",
    "is_off_hours",
    "failed_login_count_5m",
    "success_after_failures_5m",
    "distinct_hosts_for_user_10m",
    "distinct_users_from_source_10m",
    "data_transfer_volume",
    "unique_destination_count",
    "source_ip_reputation_score",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def snapshot_id_for(feedback_id: str) -> str:
    return "MLFS-" + hashlib.sha256(feedback_id.encode("utf-8")).hexdigest()[:16]


def die(msg: str) -> None:
    print(f"[ERROR] {msg}", file=sys.stderr)
    sys.exit(1)


def psql(sql: str, json_mode: bool = False) -> str:
    cmd = [
        "docker", "compose", "exec", "-T", PG_SERVICE,
        "psql", "-U", PG_USER, "-d", PG_DB,
        "-v", "ON_ERROR_STOP=1",
    ]
    if json_mode:
        cmd.append("-qAt")

    proc = subprocess.run(cmd, input=sql, text=True, capture_output=True)
    if proc.returncode != 0:
        die(proc.stderr.strip() or proc.stdout.strip() or "psql failed")
    return proc.stdout.strip()


def psql_json(sql: str) -> Any:
    out = psql(sql, json_mode=True).strip()
    if not out:
        return []
    try:
        return json.loads(out)
    except Exception as exc:
        die(f"could not parse PostgreSQL JSON: {exc}\n{out}")


def sql_lit(v: Any) -> str:
    if v is None:
        return "NULL"
    return "'" + str(v).replace("'", "''") + "'"


def sql_num(v: Any) -> str:
    if v is None:
        return "NULL"
    try:
        n = float(v)
        if not math.isfinite(n):
            return "NULL"
        return str(n)
    except Exception:
        return "NULL"


def sql_bool(v: Any) -> str:
    if v is None:
        return "NULL"
    return "TRUE" if bool(v) else "FALSE"


def sql_jsonb(v: Any) -> str:
    return sql_lit(json.dumps(v if v is not None else {}, separators=(",", ":"), sort_keys=True)) + "::jsonb"


def ensure_table() -> None:
    base_columns = """
ALTER TABLE ml_feedback_feature_snapshots ADD COLUMN IF NOT EXISTS case_id text;
ALTER TABLE ml_feedback_feature_snapshots ADD COLUMN IF NOT EXISTS rule_id text;
ALTER TABLE ml_feedback_feature_snapshots ADD COLUMN IF NOT EXISTS source_review_id text;
ALTER TABLE ml_feedback_feature_snapshots ADD COLUMN IF NOT EXISTS approved_by text;
ALTER TABLE ml_feedback_feature_snapshots ADD COLUMN IF NOT EXISTS source_event_id text;
ALTER TABLE ml_feedback_feature_snapshots ADD COLUMN IF NOT EXISTS risk_components jsonb NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE ml_feedback_feature_snapshots ADD COLUMN IF NOT EXISTS alert_context jsonb NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE ml_feedback_feature_snapshots ADD COLUMN IF NOT EXISTS ml_usage jsonb NOT NULL DEFAULT '{}'::jsonb;
"""

    feature_columns = "\n".join(
        f"ALTER TABLE ml_feedback_feature_snapshots ADD COLUMN IF NOT EXISTS feature_{k} double precision;"
        for k in FEATURE_KEYS
    )

    psql(f"""
CREATE TABLE IF NOT EXISTS ml_feedback_feature_snapshots (
    snapshot_id text PRIMARY KEY,
    feedback_id text NOT NULL UNIQUE,
    alert_id text NOT NULL,
    case_id text,
    rule_id text,
    source_review_id text,
    analyst_label text NOT NULL,
    approved_by text,
    model_name text,
    model_version text,
    model_type text,
    source_event_id text,
    anomaly_score double precision,
    is_anomaly boolean,
    feature_vector jsonb NOT NULL DEFAULT '{{}}'::jsonb,
    risk_components jsonb NOT NULL DEFAULT '{{}}'::jsonb,
    top_feature_drivers jsonb NOT NULL DEFAULT '[]'::jsonb,
    alert_context jsonb NOT NULL DEFAULT '{{}}'::jsonb,
    ml_usage jsonb NOT NULL DEFAULT '{{}}'::jsonb,
    created_at timestamp with time zone NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_ml_feedback_feature_snapshots_feedback
    ON ml_feedback_feature_snapshots(feedback_id);

CREATE INDEX IF NOT EXISTS idx_ml_feedback_feature_snapshots_alert
    ON ml_feedback_feature_snapshots(alert_id);

CREATE INDEX IF NOT EXISTS idx_ml_feedback_feature_snapshots_label
    ON ml_feedback_feature_snapshots(analyst_label);

{base_columns}

{feature_columns}
""")


def pending_feedback(limit: int) -> list[dict[str, Any]]:
    return psql_json(f"""
SELECT COALESCE(json_agg(row_to_json(t)), '[]'::json)::text
FROM (
    SELECT
        f.feedback_id,
        f.alert_id,
        f.case_id,
        f.rule_id,
        f.source_review_id,
        f.analyst_label,
        f.approved_by,
        f.reason,
        f.comment,
        f.status,
        f.created_at
    FROM ml_feedback_queue f
    WHERE f.status = 'approved'
      AND NOT EXISTS (
        SELECT 1
        FROM ml_feedback_feature_snapshots s
        WHERE s.feedback_id = f.feedback_id
      )
    ORDER BY f.created_at DESC
    LIMIT {int(limit)}
) t;
""")


def os_req(method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    url = f"{OS_URL}/{path.lstrip('/')}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})

    try:
        with request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except error.HTTPError as exc:
        if exc.code == 404:
            return {}
        detail = exc.read().decode("utf-8", errors="replace")
        die(f"OpenSearch HTTP {exc.code}: {method} {path}: {detail}")
    except Exception as exc:
        die(f"OpenSearch failed: {method} {path}: {exc}")


def os_search(index: str, body: dict[str, Any]) -> list[dict[str, Any]]:
    resp = os_req("POST", f"{index}/_search", body)
    return resp.get("hits", {}).get("hits", []) if resp else []


def os_index(index: str, doc_id: str, doc: dict[str, Any]) -> None:
    safe_id = parse.quote(doc_id, safe="")
    os_req("PUT", f"{index}/_doc/{safe_id}", doc)


def get_path(obj: dict[str, Any], path: str) -> Any:
    cur: Any = obj
    for part in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def first_value(obj: dict[str, Any], paths: list[str]) -> Any:
    for path in paths:
        val = get_path(obj, path)
        if val not in (None, "", [], {}):
            return val
    return None


def collect_event_ids(value: Any) -> list[str]:
    found: list[str] = []

    def walk(x: Any, key: str = "") -> None:
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, k)
        elif isinstance(x, list):
            for item in x:
                walk(item, key)
        elif isinstance(x, str):
            lk = key.lower()
            if x.startswith("EVT-") or lk in {"event_id", "latest_event_id", "source_event_id"} or lk.endswith("_event_id"):
                found.append(x)

    walk(value)

    out: list[str] = []
    for item in found:
        if item not in out:
            out.append(item)
    return out


def compact_alert(alert: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "alert_id", "display_id", "case_id", "rule_id", "rule_name", "severity",
        "status", "queue", "assigned_to", "latest_event_id", "event_id", "event_ids",
        "source_event_id", "source", "host", "user", "event", "risk_score",
        "risk_components", "mitre_tactic", "mitre_technique", "@timestamp",
        "created_at", "updated_at",
    ]
    return {k: alert.get(k) for k in keys if k in alert}


def find_alert(alert_id: str) -> tuple[dict[str, Any], str | None]:
    hits = os_search("sec-alerts-000001", {
        "size": 10,
        "query": {
            "bool": {
                "should": [
                    {"term": {"alert_id.keyword": alert_id}},
                    {"term": {"display_id.keyword": alert_id}},
                    {"term": {"id.keyword": alert_id}},
                    {"ids": {"values": [alert_id]}},
                    {"match_phrase": {"alert_id": alert_id}},
                    {"match_phrase": {"display_id": alert_id}},
                ],
                "minimum_should_match": 1,
            }
        },
    })

    if hits:
        hit = hits[0]
        return hit.get("_source", {}) or {}, hit.get("_id")

    hits = os_search("sec-alerts-000001", {
        "size": 2000,
        "query": {"match_all": {}},
        "sort": [{"@timestamp": {"order": "desc", "unmapped_type": "date"}}],
    })

    for hit in hits:
        src = hit.get("_source", {}) or {}
        candidates = {
            str(src.get("alert_id", "")),
            str(src.get("display_id", "")),
            str(src.get("id", "")),
            str(hit.get("_id", "")),
        }
        if alert_id in candidates:
            return src, hit.get("_id")

    return {}, None


def find_related(index: str, alert_id: str) -> dict[str, Any]:
    hits = os_search(index, {
        "size": 500,
        "query": {
            "bool": {
                "should": [
                    {"term": {"alert_id.keyword": alert_id}},
                    {"term": {"display_id.keyword": alert_id}},
                    {"ids": {"values": [alert_id]}},
                    {"match_phrase": {"alert_id": alert_id}},
                    {"match_phrase": {"display_id": alert_id}},
                ],
                "minimum_should_match": 1,
            }
        },
        "sort": [{"@timestamp": {"order": "desc", "unmapped_type": "date"}}],
    })
    return (hits[0].get("_source", {}) or {}) if hits else {}


def find_ml(alert: dict[str, Any]) -> tuple[dict[str, Any], str]:
    event_ids = collect_event_ids(alert)

    hits = os_search("sec-ml-000001", {
        "size": 3000,
        "query": {"match_all": {}},
        "_source": [
            "@timestamp", "finding_id", "event_id", "model_name", "model_version",
            "model_type", "anomaly_score", "anomaly_label", "is_anomaly",
            "feature_vector", "top_feature_drivers", "host", "user", "source", "event",
        ],
        "sort": [{"@timestamp": {"order": "desc", "unmapped_type": "date"}}],
    })

    if event_ids:
        event_set = set(event_ids)
        for hit in hits:
            src = hit.get("_source", {}) or {}
            if src.get("event_id") in event_set:
                return src, "event_id"

    alert_ip = first_value(alert, ["source.ip", "source_ip", "src_ip"])
    alert_host = first_value(alert, ["host.name", "host", "asset.name"])
    alert_user = first_value(alert, ["user.name", "user", "username"])
    alert_dataset = first_value(alert, ["event.dataset", "event_dataset", "dataset"])

    scored: list[tuple[int, dict[str, Any]]] = []

    for hit in hits:
        src = hit.get("_source", {}) or {}
        score = 0
        if alert_ip and alert_ip == first_value(src, ["source.ip", "source_ip"]):
            score += 3
        if alert_host and alert_host == first_value(src, ["host.name", "host"]):
            score += 2
        if alert_user and alert_user == first_value(src, ["user.name", "user"]):
            score += 2
        if alert_dataset and alert_dataset == first_value(src, ["event.dataset", "event_dataset"]):
            score += 1
        if score:
            scored.append((score, src))

    if scored:
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[0][1], "context_fallback"

    return {}, "missing_ml_finding"


def build_snapshot(feedback: dict[str, Any]) -> dict[str, Any]:
    alert, alert_doc_id = find_alert(feedback["alert_id"])
    risk = find_related("sec-risk-000001", feedback["alert_id"])
    ml, ml_match = find_ml(alert)

    feature_vector = ml.get("feature_vector") or {}
    risk_components = (
        alert.get("risk_components")
        or get_path(alert, "risk.components")
        or risk.get("risk_components")
        or risk.get("components")
        or {}
    )

    context_status = "matched" if ml else "missing_ml_finding"
    created_at = now_iso()
    sid = snapshot_id_for(feedback["feedback_id"])

    return {
        "snapshot_id": sid,
        "feedback_id": feedback["feedback_id"],
        "alert_id": feedback["alert_id"],
        "case_id": feedback.get("case_id"),
        "rule_id": feedback.get("rule_id") or alert.get("rule_id") or risk.get("rule_id"),
        "source_review_id": feedback.get("source_review_id"),
        "analyst_label": feedback.get("analyst_label"),
        "approved_by": feedback.get("approved_by"),
        "model_name": ml.get("model_name"),
        "model_version": ml.get("model_version"),
        "model_type": ml.get("model_type"),
        "source_event_id": ml.get("event_id") or (collect_event_ids(alert)[0] if collect_event_ids(alert) else None),
        "anomaly_score": ml.get("anomaly_score"),
        "is_anomaly": ml.get("is_anomaly"),
        "feature_vector": feature_vector,
        "risk_components": risk_components,
        "top_feature_drivers": ml.get("top_feature_drivers") or [],
        "alert_context": {
            "alert_doc_id": alert_doc_id,
            "alert": compact_alert(alert),
            "risk": risk,
            "ml_finding_id": ml.get("finding_id"),
            "ml_match_method": ml_match,
            "ml_context_status": context_status,
        },
        "ml_usage": {
            "snapshot_source": "offline_backfill",
            "live_soc_path_used": False,
            "dashboard_api_blocking": False,
            "production_model_changed": False,
            "promotion_required": True,
            "context_status": context_status,
            "used_for": [
                "model_evaluation",
                "future_retraining_candidate",
                "threshold_tuning",
                "feedback_governance",
            ],
        },
        "created_at": created_at,
    }


def insert_snapshot(s: dict[str, Any]) -> None:
    fv = s.get("feature_vector") or {}

    base_cols = [
        "snapshot_id", "feedback_id", "alert_id", "case_id", "rule_id",
        "source_review_id", "analyst_label", "approved_by", "model_name",
        "model_version", "model_type", "source_event_id", "anomaly_score",
        "is_anomaly", "feature_vector", "risk_components", "top_feature_drivers",
        "alert_context", "ml_usage", "created_at",
    ]
    feature_cols = [f"feature_{k}" for k in FEATURE_KEYS]
    cols = base_cols + feature_cols

    vals = [
        sql_lit(s.get("snapshot_id")),
        sql_lit(s.get("feedback_id")),
        sql_lit(s.get("alert_id")),
        sql_lit(s.get("case_id")),
        sql_lit(s.get("rule_id")),
        sql_lit(s.get("source_review_id")),
        sql_lit(s.get("analyst_label")),
        sql_lit(s.get("approved_by")),
        sql_lit(s.get("model_name")),
        sql_lit(s.get("model_version")),
        sql_lit(s.get("model_type")),
        sql_lit(s.get("source_event_id")),
        sql_num(s.get("anomaly_score")),
        sql_bool(s.get("is_anomaly")),
        sql_jsonb(s.get("feature_vector")),
        sql_jsonb(s.get("risk_components")),
        sql_jsonb(s.get("top_feature_drivers")),
        sql_jsonb(s.get("alert_context")),
        sql_jsonb(s.get("ml_usage")),
        sql_lit(s.get("created_at")),
    ] + [sql_num(fv.get(k)) for k in FEATURE_KEYS]

    psql(f"""
INSERT INTO ml_feedback_feature_snapshots ({", ".join(cols)})
VALUES ({", ".join(vals)})
ON CONFLICT (feedback_id) DO NOTHING;
""")


def index_snapshot(s: dict[str, Any]) -> None:
    doc = {
        "@timestamp": s["created_at"],
        "schema_version": "raqeeb.ml.feedback_feature_snapshot.v1",
        "evidence_type": "ml_feedback_feature_snapshot",
        "source_table": "ml_feedback_feature_snapshots",
        **s,
    }
    os_index("sec-ml-feedback-000001", s["snapshot_id"], doc)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=1)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.limit < 1:
        die("--limit must be >= 1")

    if not args.dry_run:
        ensure_table()

    rows = pending_feedback(args.limit)
    print(f"[INFO] pending rows selected: {len(rows)}")

    for row in rows:
        snap = build_snapshot(row)
        print(
            "[SNAPSHOT]",
            snap["feedback_id"],
            snap["alert_id"],
            snap["analyst_label"],
            "ml_context=" + snap["ml_usage"]["context_status"],
            "model=" + str(snap["model_name"]),
            "score=" + str(snap["anomaly_score"]),
        )

        if args.dry_run:
            continue

        # Index first using deterministic snapshot_id, then insert DB row.
        # If DB insert fails, rerun will overwrite same OpenSearch doc_id.
        index_snapshot(snap)
        insert_snapshot(snap)

    if args.dry_run:
        print("[DRY-RUN] no writes performed")
    else:
        print("[DONE] offline snapshot backfill completed")


if __name__ == "__main__":
    main()
