#!/usr/bin/env bash
set -euo pipefail

DB="${DB:-raqeebxdr}"
OS_URL="${OS_URL:-http://localhost:9200}"
INDEX="${INDEX:-sec-ml-feedback-000001}"
TMP_DIR="${TMP_DIR:-/tmp/raqeebxdr-ml-feedback-sync}"

mkdir -p "$TMP_DIR"

echo "============================================================"
echo "Raqeeb XDR ML Feedback Evidence Sync"
echo "============================================================"
echo "DB=${DB}"
echo "OS_URL=${OS_URL}"
echo "INDEX=${INDEX}"
echo "============================================================"

echo
echo "== Export approved ML feedback queue =="
docker compose exec -T postgres psql -U raqeeb -d "$DB" -tA -c "
SELECT COALESCE(json_agg(row_to_json(t)), '[]'::json)
FROM (
  SELECT
    feedback_id,
    alert_id,
    case_id,
    rule_id,
    source_review_id,
    analyst_label,
    approved_by,
    reason,
    comment,
    status,
    created_at
  FROM ml_feedback_queue
  ORDER BY created_at DESC
) t;
" > "$TMP_DIR/ml_feedback_queue.json"

echo "== Export suppression candidates =="
docker compose exec -T postgres psql -U raqeeb -d "$DB" -tA -c "
SELECT COALESCE(json_agg(row_to_json(t)), '[]'::json)
FROM (
  SELECT
    candidate_id,
    alert_id,
    rule_id,
    reason,
    proposed_by,
    approved_by,
    status,
    created_at
  FROM suppression_candidates
  ORDER BY created_at DESC
) t;
" > "$TMP_DIR/suppression_candidates.json"

echo "== Export ML training runs =="
docker compose exec -T postgres psql -U raqeeb -d "$DB" -tA -c "
SELECT COALESCE(json_agg(row_to_json(t)), '[]'::json)
FROM (
  SELECT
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
  FROM ml_training_runs
  ORDER BY created_at DESC
) t;
" > "$TMP_DIR/ml_training_runs.json"

python3 - <<'PY'
import json
import urllib.request
from pathlib import Path
from datetime import datetime, timezone

OS_URL = "http://localhost:9200"
INDEX = "sec-ml-feedback-000001"
TMP = Path("/tmp/raqeebxdr-ml-feedback-sync")

def now():
    return datetime.now(timezone.utc).isoformat()

def load(name):
    p = TMP / name
    raw = p.read_text().strip()
    if not raw:
        return []
    return json.loads(raw)

def put_doc(doc_id, doc):
    url = f"{OS_URL}/{INDEX}/_doc/{doc_id}?refresh=true"
    req = urllib.request.Request(
        url,
        data=json.dumps(doc, default=str).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="PUT",
    )
    with urllib.request.urlopen(req, timeout=15) as res:
        return json.loads(res.read().decode("utf-8"))

docs = []

for row in load("ml_feedback_queue.json"):
    ts = row.get("created_at") or now()
    doc = {
        "schema_version": "raqeeb.ml.approved_feedback.v1",
        "@timestamp": ts,
        "evidence_type": "approved_soc_feedback",
        "source_table": "ml_feedback_queue",
        "feedback_id": row.get("feedback_id"),
        "alert_id": row.get("alert_id"),
        "case_id": row.get("case_id"),
        "rule_id": row.get("rule_id"),
        "source_review_id": row.get("source_review_id"),
        "analyst_label": row.get("analyst_label"),
        "approved_by": row.get("approved_by"),
        "reason": row.get("reason"),
        "comment": row.get("comment"),
        "status": row.get("status"),
        "created_at": ts,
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
    docs.append((row.get("feedback_id"), doc))

for row in load("suppression_candidates.json"):
    ts = row.get("created_at") or now()
    doc = {
        "schema_version": "raqeeb.ml.suppression_candidate.v1",
        "@timestamp": ts,
        "evidence_type": "suppression_candidate",
        "source_table": "suppression_candidates",
        "candidate_id": row.get("candidate_id"),
        "alert_id": row.get("alert_id"),
        "rule_id": row.get("rule_id"),
        "reason": row.get("reason"),
        "proposed_by": row.get("proposed_by"),
        "approved_by": row.get("approved_by"),
        "status": row.get("status"),
        "created_at": ts,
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
    docs.append((row.get("candidate_id"), doc))

for row in load("ml_training_runs.json"):
    ts = row.get("created_at") or now()
    doc = {
        "schema_version": "raqeeb.ml.training_run.v1",
        "@timestamp": ts,
        "evidence_type": "ml_training_governance_run",
        "source_table": "ml_training_runs",
        "run_id": row.get("run_id"),
        "trigger_type": row.get("trigger_type"),
        "triggered_by": row.get("triggered_by"),
        "status": row.get("status"),
        "model_name": row.get("model_name"),
        "model_version_before": row.get("model_version_before"),
        "model_version_after": row.get("model_version_after"),
        "feedback_count": row.get("feedback_count"),
        "true_positive_count": row.get("true_positive_count"),
        "false_positive_count": row.get("false_positive_count"),
        "validation_status": row.get("validation_status"),
        "promotion_status": row.get("promotion_status"),
        "created_at": ts,
        "ml_usage": {
            "training_mode": "governed_offline_evaluation_demo",
            "production_model_changed": False,
            "manual_promotion_required": True
        }
    }
    docs.append((row.get("run_id"), doc))

written = []
for doc_id, doc in docs:
    if not doc_id:
        continue
    result = put_doc(doc_id, doc)
    written.append({
        "id": doc_id,
        "result": result.get("result"),
        "evidence_type": doc.get("evidence_type")
    })

print(json.dumps({
    "status": "synced",
    "index": INDEX,
    "documents_written": len(written),
    "written": written
}, indent=2))
PY

echo
echo "== Verify OpenSearch feedback evidence =="
curl -fsS -X POST "${OS_URL}/${INDEX}/_search" \
  -H 'Content-Type: application/json' \
  -d '{
    "size": 10,
    "_source": [
      "@timestamp",
      "evidence_type",
      "feedback_id",
      "candidate_id",
      "run_id",
      "alert_id",
      "rule_id",
      "analyst_label",
      "status",
      "ml_usage",
      "true_positive_count",
      "false_positive_count",
      "promotion_status"
    ],
    "sort": [
      { "@timestamp": { "order": "desc", "unmapped_type": "date" }}
    ]
  }' | python3 -m json.tool
