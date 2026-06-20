from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from features import FEATURE_LIST, build_feature_frame
from model_store import artifact_path


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def stable_id(prefix: str, parts: list[Any]) -> str:
    material = "|".join(str(x) for x in parts if x is not None)
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}-{digest}"


def load_artifact(repo_root: Path) -> dict[str, Any]:
    path = artifact_path(repo_root)
    if not path.exists():
        raise FileNotFoundError(
            f"Model artifact not found at {path}. Run scripts/train_iforest_docker.sh first."
        )
    artifact = joblib.load(path)
    required = ["schema_version", "model_name", "model_version", "model_type", "feature_list", "model"]
    missing = [key for key in required if key not in artifact]
    if missing:
        raise ValueError(f"Model artifact missing keys: {missing}")

    artifact_features = list(artifact["feature_list"])
    if artifact_features != FEATURE_LIST:
        raise ValueError(
            f"Feature list mismatch. artifact={artifact_features} runtime={FEATURE_LIST}"
        )

    return artifact


def _top_feature_drivers(feature_vector: dict[str, float], limit: int = 5) -> list[dict[str, Any]]:
    numeric = []
    for name, value in feature_vector.items():
        try:
            numeric.append((name, float(value)))
        except (TypeError, ValueError):
            numeric.append((name, 0.0))

    numeric.sort(key=lambda item: abs(item[1]), reverse=True)
    return [
        {
            "feature": name,
            "value": value,
            "direction": "high" if value >= 0 else "low",
            "reason": "largest_absolute_runtime_feature_value"
        }
        for name, value in numeric[:limit]
    ]


def score_event(event: dict[str, Any], artifact: dict[str, Any]) -> dict[str, Any]:
    features_df, metadata_rows = build_feature_frame([event])
    if features_df.empty:
        raise ValueError("Feature extraction produced an empty feature frame")

    feature_vector = {
        name: float(features_df.iloc[0][name])
        for name in FEATURE_LIST
    }
    meta = metadata_rows[0]
    model = artifact["model"]

    decision_score = float(model.decision_function(features_df[FEATURE_LIST])[0])
    sample_score = float(model.score_samples(features_df[FEATURE_LIST])[0])
    prediction = int(model.predict(features_df[FEATURE_LIST])[0])

    anomaly_label = "anomaly" if prediction == -1 else "normal"

    event_id = meta.get("event_id") or stable_id(
        "event",
        [
            meta.get("timestamp"),
            meta.get("host_name"),
            meta.get("user_name"),
            meta.get("source_ip"),
            json.dumps(feature_vector, sort_keys=True),
        ],
    )

    finding_id = stable_id(
        "MLF",
        [
            artifact["model_name"],
            artifact["model_version"],
            event_id,
            meta.get("correlation_id"),
            meta.get("lineage_id"),
        ],
    )

    now = utc_now()

    return {
        "schema_version": "raqeeb.ml.finding.v1",
        "@timestamp": now,
        "processing_timestamp": now,
        "finding_id": finding_id,
        "event_id": event_id,
        "model_name": artifact["model_name"],
        "model_version": artifact["model_version"],
        "model_type": artifact["model_type"],
        "anomaly_score": decision_score,
        "raw_score": sample_score,
        "anomaly_label": anomaly_label,
        "is_anomaly": prediction == -1,
        "feature_vector": feature_vector,
        "top_feature_drivers": _top_feature_drivers(feature_vector),
        "demo_run_id": meta.get("demo_run_id", ""),
        "data_origin": meta.get("data_origin", ""),
        "correlation_id": meta.get("correlation_id", ""),
        "lineage_id": meta.get("lineage_id", ""),
        "pipeline_stage": "layer3_ml",
        "source_type": event.get("source_type", ""),
        "host": {"name": meta.get("host_name", "")},
        "user": {"name": meta.get("user_name", "")},
        "source": {"ip": meta.get("source_ip", "")},
        "event": {
            "dataset": event.get("event.dataset", event.get("event", {}).get("dataset", "")) if isinstance(event.get("event", {}), dict) else event.get("event.dataset", "")
        },
        "service": {"name": "layer3-ml"},
    }
