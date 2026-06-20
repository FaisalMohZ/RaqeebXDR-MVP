from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import requests
from sklearn.ensemble import IsolationForest

from features import FEATURE_LIST, build_feature_frame
from model_card import MODEL_NAME, MODEL_VERSION, build_model_card
from model_store import artifact_path, artifact_path_for_card, config_model_card_path, generated_model_card_path


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def parse_contamination(value: str) -> str | float:
    raw = str(value).strip().lower()

    if raw == "auto":
        return "auto"

    try:
        parsed = float(raw)
    except ValueError as exc:
        raise ValueError("IFOREST_CONTAMINATION must be 'auto' or a float in the range (0.0, 0.5].") from exc

    if not 0.0 < parsed <= 0.5:
        raise ValueError("IFOREST_CONTAMINATION must be 'auto' or a float in the range (0.0, 0.5].")

    return parsed


def fetch_events(opensearch_url: str, index: str, size: int) -> list[dict[str, Any]]:
    url = opensearch_url.rstrip("/")
    health = requests.get(f"{url}/_cluster/health", timeout=15)
    health.raise_for_status()

    body = {
        "size": size,
        "query": {"match_all": {}},
        "_source": True,
        "sort": [{"@timestamp": {"order": "asc", "unmapped_type": "date"}}],
    }

    response = requests.post(f"{url}/{index}/_search", json=body, timeout=30)
    if response.status_code >= 400:
        fallback = {"size": size, "query": {"match_all": {}}, "_source": True}
        response = requests.post(f"{url}/{index}/_search", json=fallback, timeout=30)

    response.raise_for_status()
    payload = response.json()
    hits = payload.get("hits", {}).get("hits", [])
    return [hit.get("_source", {}) for hit in hits if isinstance(hit.get("_source", {}), dict)]


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Train Raqeeb XDR Phase 5 Isolation Forest model.")
    parser.add_argument("--opensearch-url", default=os.getenv("OPENSEARCH_URL", "http://opensearch:9200"))
    parser.add_argument("--index", default=os.getenv("ML_TRAINING_INDEX", "sec-events-000001"))
    parser.add_argument("--size", type=int, default=int(os.getenv("ML_TRAINING_SIZE", "10000")))
    parser.add_argument("--n-estimators", type=int, default=int(os.getenv("IFOREST_N_ESTIMATORS", "100")))
    parser.add_argument("--random-state", type=int, default=int(os.getenv("IFOREST_RANDOM_STATE", "42")))
    parser.add_argument("--contamination", default=os.getenv("IFOREST_CONTAMINATION", "auto"))
    args = parser.parse_args()

    contamination = parse_contamination(str(args.contamination))

    events = fetch_events(args.opensearch_url, args.index, args.size)
    if not events:
        raise SystemExit(
            f"No training events found in {args.index}. Run Phase 2/3/4 validation first, then retry Phase 5 training."
        )

    features_df, metadata = build_feature_frame(events)
    if features_df.empty:
        raise SystemExit("Feature extraction produced an empty training matrix.")

    model = IsolationForest(
        n_estimators=args.n_estimators,
        contamination=contamination,
        random_state=args.random_state,
    )
    model.fit(features_df[FEATURE_LIST])

    decision_scores = model.decision_function(features_df[FEATURE_LIST])
    score_samples = model.score_samples(features_df[FEATURE_LIST])
    predictions = model.predict(features_df[FEATURE_LIST])

    root = repo_root()
    artifact = artifact_path(root)
    artifact.parent.mkdir(parents=True, exist_ok=True)

    score_summary = {
        "decision_function_min": float(np.min(decision_scores)),
        "decision_function_median": float(np.median(decision_scores)),
        "decision_function_max": float(np.max(decision_scores)),
        "score_samples_min": float(np.min(score_samples)),
        "score_samples_median": float(np.median(score_samples)),
        "score_samples_max": float(np.max(score_samples)),
        "training_predicted_anomaly_count": int(np.sum(predictions == -1)),
        "training_predicted_normal_count": int(np.sum(predictions == 1)),
    }

    card = build_model_card(
        feature_list=FEATURE_LIST,
        training_event_count=len(events),
        artifact_path=artifact_path_for_card(),
        hyperparameters={
            "n_estimators": args.n_estimators,
            "contamination": contamination,
            "random_state": args.random_state,
        },
        training_data_scope=f"OpenSearch index {args.index}",
        evaluation_notes=(
            "Phase 5 Block 1 trains a real scikit-learn IsolationForest on existing enriched events "
            "stored in sec-events. This is an unsupervised anomaly model and requires later analyst "
            "feedback and retraining governance in future phases."
        ),
        score_summary=score_summary,
    )

    joblib.dump(
        {
            "schema_version": "raqeeb.ml.artifact.v1",
            "model_name": MODEL_NAME,
            "model_version": MODEL_VERSION,
            "model_type": "IsolationForest",
            "feature_list": FEATURE_LIST,
            "model": model,
            "model_card": card,
        },
        artifact,
    )

    generated_card = generated_model_card_path(root)
    config_card = config_model_card_path(root)

    write_json(generated_card, card)
    write_json(config_card, card)

    summary = {
        "status": "trained",
        "schema_version": "raqeeb.ml.training_result.v1",
        "model_name": MODEL_NAME,
        "model_version": MODEL_VERSION,
        "training_event_count": len(events),
        "feature_count": len(FEATURE_LIST),
        "artifact_path": artifact_path_for_card(),
        "generated_model_card": generated_card.relative_to(root).as_posix(),
        "config_model_card": config_card.relative_to(root).as_posix(),
        "score_summary": score_summary,
        "metadata_rows": len(metadata),
    }

    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
