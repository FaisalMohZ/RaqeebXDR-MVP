from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


MODEL_NAME = "raqeeb_isolation_forest"
MODEL_VERSION = "0.5.0-iforest"
MODEL_TYPE = "IsolationForest"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_model_card(
    *,
    feature_list: list[str],
    training_event_count: int,
    artifact_path: str,
    hyperparameters: dict[str, Any],
    training_data_scope: str,
    evaluation_notes: str,
    score_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": "raqeeb.model_card.v1",
        "model_name": MODEL_NAME,
        "model_version": MODEL_VERSION,
        "model_type": MODEL_TYPE,
        "trained_at": utc_now(),
        "training_event_count": training_event_count,
        "feature_list": feature_list,
        "hyperparameters": hyperparameters,
        "training_data_scope": training_data_scope,
        "false_positive_feedback_count": 0,
        "known_limitations": [
            "Isolation Forest identifies anomalous feature patterns; it does not independently prove malicious intent.",
            "Small demo datasets may produce unstable thresholds until more representative telemetry is collected.",
            "Analyst feedback, suppression governance, and retraining queues are intentionally deferred to later phases.",
            "No SOAR, case workflow, approval workflow, NLP copilot, dashboard expansion, or feedback loop is implemented in Phase 5 Block 1.",
        ],
        "evaluation_notes": evaluation_notes,
        "score_summary": score_summary or {},
        "artifact_path": artifact_path,
    }
