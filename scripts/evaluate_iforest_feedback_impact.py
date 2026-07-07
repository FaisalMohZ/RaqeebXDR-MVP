#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from typing import Any
from urllib import error, parse, request


PG_SERVICE = os.getenv("RXDR_PG_SERVICE", "postgres")
PG_USER = os.getenv("RXDR_PG_USER", "raqeeb")
PG_DB = os.getenv("RXDR_PG_DB", "raqeebxdr")
OS_URL = os.getenv("OPENSEARCH_URL", "http://localhost:9200").rstrip("/")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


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


def os_index(index: str, doc_id: str, doc: dict[str, Any]) -> None:
    safe_id = parse.quote(doc_id, safe="")
    os_req("PUT", f"{index}/_doc/{safe_id}", doc)


def ensure_training_runs() -> None:
    psql("""
CREATE TABLE IF NOT EXISTS ml_training_runs (
    run_id text PRIMARY KEY,
    trigger_type text NOT NULL,
    triggered_by text NOT NULL,
    status text NOT NULL,
    model_name text,
    model_version_before text,
    model_version_after text,
    feedback_count integer NOT NULL DEFAULT 0,
    true_positive_count integer NOT NULL DEFAULT 0,
    false_positive_count integer NOT NULL DEFAULT 0,
    validation_status text NOT NULL,
    promotion_status text NOT NULL,
    created_at timestamp with time zone NOT NULL DEFAULT now()
);
""")


def load_snapshots() -> list[dict[str, Any]]:
    return psql_json("""
SELECT COALESCE(json_agg(row_to_json(t)), '[]'::json)::text
FROM (
    SELECT
        snapshot_id,
        feedback_id,
        alert_id,
        analyst_label,
        model_name,
        model_version,
        model_type,
        source_event_id,
        anomaly_score,
        is_anomaly,
        feature_vector,
        risk_components,
        top_feature_drivers,
        alert_context,
        ml_usage,
        created_at
    FROM ml_feedback_feature_snapshots
    ORDER BY created_at ASC
) t;
""")


def feature_hash(feature_vector: Any) -> str:
    payload = json.dumps(feature_vector or {}, sort_keys=True, separators=(",", ":"))
    return hashlib.md5(payload.encode("utf-8")).hexdigest()


def build_evaluation(snapshots: list[dict[str, Any]]) -> dict[str, Any]:
    labels = Counter(str(s.get("analyst_label") or "unknown") for s in snapshots)
    models = Counter(str(s.get("model_name") or "unknown") for s in snapshots)
    versions = Counter(str(s.get("model_version") or "unknown") for s in snapshots)

    hashes = [feature_hash(s.get("feature_vector")) for s in snapshots]
    distinct_hashes = sorted(set(hashes))

    exact_matches = sum(1 for s in snapshots if ((s.get("alert_context") or {}).get("ml_match_method") == "event_id"))
    matched = sum(1 for s in snapshots if ((s.get("ml_usage") or {}).get("context_status") == "matched"))

    feedback_count = len(snapshots)
    tp = labels.get("true_positive", 0)
    fp = labels.get("false_positive", 0)

    model_name = models.most_common(1)[0][0] if models else "raqeeb_isolation_forest"
    model_version = versions.most_common(1)[0][0] if versions else "unknown"

    false_positive_ratio = round((fp / feedback_count) * 100, 2) if feedback_count else 0.0
    true_positive_ratio = round((tp / feedback_count) * 100, 2) if feedback_count else 0.0

    blockers: list[str] = []
    recommendations: list[str] = []

    if feedback_count < 10:
        blockers.append("insufficient_feedback_volume")
        recommendations.append("Collect at least 10-30 approved feedback examples before promotion.")

    if len(distinct_hashes) < 3:
        blockers.append("low_feature_diversity")
        recommendations.append("Improve feature extraction or collect more diverse event patterns before retraining.")

    if tp == 0 or fp == 0:
        blockers.append("missing_label_balance")
        recommendations.append("Collect both true-positive and false-positive labels for supervised calibration.")

    if matched < feedback_count:
        blockers.append("incomplete_ml_context")
        recommendations.append("Fix snapshot records missing ML context before using them for training.")

    if blockers:
        validation_status = "blocked_" + "_".join(blockers[:2])
        promotion_status = "manual_promotion_blocked"
        candidate_training_performed = False
        candidate_summary = (
            "Evaluation completed, but candidate model training/promotion is blocked "
            "because feedback quality is not sufficient for defensible ML change."
        )
    else:
        validation_status = "passed_feedback_quality_gate"
        promotion_status = "manual_promotion_required"
        candidate_training_performed = False
        candidate_summary = (
            "Feedback quality gate passed. Candidate retraining may be executed in a later controlled step, "
            "but production model remains unchanged."
        )

    run_basis = {
        "feedback_count": feedback_count,
        "tp": tp,
        "fp": fp,
        "distinct_feature_vectors": len(distinct_hashes),
        "model_name": model_name,
        "model_version": model_version,
        "validation_status": validation_status,
    }
    run_id = "MLTR-" + hashlib.sha256(json.dumps(run_basis, sort_keys=True).encode("utf-8")).hexdigest()[:16]

    return {
        "run_id": run_id,
        "trigger_type": "offline_feedback_evaluation",
        "triggered_by": "evaluate_iforest_feedback_impact.py",
        "status": "completed",
        "model_name": model_name,
        "model_version_before": model_version,
        "model_version_after": model_version,
        "feedback_count": feedback_count,
        "true_positive_count": tp,
        "false_positive_count": fp,
        "validation_status": validation_status,
        "promotion_status": promotion_status,
        "created_at": now_iso(),
        "evidence_type": "iforest_feedback_impact_evaluation",
        "schema_version": "raqeeb.ml.feedback_impact_evaluation.v1",
        "production_model_changed": False,
        "candidate_training_performed": candidate_training_performed,
        "candidate_summary": candidate_summary,
        "quality_metrics": {
            "feedback_count": feedback_count,
            "true_positive_count": tp,
            "false_positive_count": fp,
            "true_positive_ratio_percent": true_positive_ratio,
            "false_positive_ratio_percent": false_positive_ratio,
            "distinct_feature_vectors": len(distinct_hashes),
            "exact_event_matches": exact_matches,
            "matched_snapshots": matched,
            "label_distribution": dict(labels),
            "feature_hashes": distinct_hashes,
        },
        "blockers": blockers,
        "recommendations": recommendations,
        "ml_governance": {
            "production_model_changed": False,
            "automatic_promotion_allowed": False,
            "manual_promotion_required": True,
            "reason": "SOC feedback is used for evaluation and governance first; production IsolationForest is not mutated automatically.",
        },
    }


def insert_training_run(e: dict[str, Any]) -> None:
    psql(f"""
INSERT INTO ml_training_runs (
    run_id,
    trigger_type,
    triggered_by,
    status,
    model_name,
    model_version_before,
    model_version_after,
    feedback_count,
    true_positive_count,
    false_positive_count,
    validation_status,
    promotion_status,
    created_at
)
VALUES (
    {sql_lit(e["run_id"])},
    {sql_lit(e["trigger_type"])},
    {sql_lit(e["triggered_by"])},
    {sql_lit(e["status"])},
    {sql_lit(e["model_name"])},
    {sql_lit(e["model_version_before"])},
    {sql_lit(e["model_version_after"])},
    {int(e["feedback_count"])},
    {int(e["true_positive_count"])},
    {int(e["false_positive_count"])},
    {sql_lit(e["validation_status"])},
    {sql_lit(e["promotion_status"])},
    {sql_lit(e["created_at"])}
)
ON CONFLICT (run_id) DO UPDATE SET
    status = EXCLUDED.status,
    feedback_count = EXCLUDED.feedback_count,
    true_positive_count = EXCLUDED.true_positive_count,
    false_positive_count = EXCLUDED.false_positive_count,
    validation_status = EXCLUDED.validation_status,
    promotion_status = EXCLUDED.promotion_status;
""")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    snapshots = load_snapshots()
    evaluation = build_evaluation(snapshots)

    print("[EVALUATION]", evaluation["run_id"])
    print(" model:", evaluation["model_name"], evaluation["model_version_before"])
    print(" feedback_count:", evaluation["feedback_count"])
    print(" labels:", evaluation["quality_metrics"]["label_distribution"])
    print(" distinct_feature_vectors:", evaluation["quality_metrics"]["distinct_feature_vectors"])
    print(" exact_event_matches:", evaluation["quality_metrics"]["exact_event_matches"])
    print(" validation_status:", evaluation["validation_status"])
    print(" promotion_status:", evaluation["promotion_status"])
    print(" production_model_changed:", evaluation["production_model_changed"])

    if evaluation["blockers"]:
        print(" blockers:", ", ".join(evaluation["blockers"]))

    if args.dry_run:
        print("[DRY-RUN] no writes performed")
        return

    ensure_training_runs()
    insert_training_run(evaluation)
    os_index("sec-ml-feedback-000001", evaluation["run_id"], {
        "@timestamp": evaluation["created_at"],
        **evaluation,
    })
    print("[DONE] feedback impact evaluation stored")


if __name__ == "__main__":
    main()
