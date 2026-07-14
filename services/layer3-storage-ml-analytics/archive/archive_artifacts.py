#!/usr/bin/env python3

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from minio import Minio


MINIO_ENDPOINT = (
    os.getenv("MINIO_ENDPOINT", "minio:9000")
    .replace("http://", "")
    .replace("https://", "")
)

MINIO_ACCESS_KEY = os.getenv(
    "MINIO_ROOT_USER",
    "raqeebadmin",
)

MINIO_SECRET_KEY = os.getenv(
    "MINIO_ROOT_PASSWORD",
    "raqeebadmin123",
)

API_URL = os.getenv(
    "API_URL",
    "http://dashboard-api:8080",
).rstrip("/")

OPENSEARCH_URL = os.getenv(
    "OPENSEARCH_URL",
    "http://opensearch:9200",
).rstrip("/")

EVIDENCE_INDEX = os.getenv(
    "EVIDENCE_INDEX",
    "sec-evidence-000001",
)

ML_BUCKET = "raqeeb-ml-artifacts"
GOVERNANCE_BUCKET = "raqeeb-governance-archive"

MODEL_PATH = Path(
    "/workspace/models/raqeeb_iforest_v0_5.joblib"
)

MODEL_CARD_PATH = Path(
    "/workspace/configs/ml/model_card.json"
)


def now() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return now().isoformat()


def sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def client() -> Minio:
    return Minio(
        MINIO_ENDPOINT,
        access_key=MINIO_ACCESS_KEY,
        secret_key=MINIO_SECRET_KEY,
        secure=False,
    )


def ensure_bucket(storage: Minio, bucket: str) -> None:
    if not storage.bucket_exists(bucket):
        storage.make_bucket(bucket)


def put(
    storage: Minio,
    bucket: str,
    object_name: str,
    payload: bytes,
    content_type: str,
) -> dict[str, Any]:
    ensure_bucket(storage, bucket)

    storage.put_object(
        bucket,
        object_name,
        io.BytesIO(payload),
        len(payload),
        content_type=content_type,
    )

    stat = storage.stat_object(
        bucket,
        object_name,
    )

    return {
        "bucket": bucket,
        "object": object_name,
        "bytes": len(payload),
        "stored_bytes": stat.size,
        "sha256": sha256(payload),
        "verified": stat.size == len(payload),
    }


def index_evidence(
    document_id: str,
    document: dict[str, Any],
) -> None:
    response = requests.put(
        f"{OPENSEARCH_URL}/{EVIDENCE_INDEX}/_doc/{document_id}",
        json=document,
        timeout=20,
    )
    response.raise_for_status()


def api_get(path: str) -> dict[str, Any]:
    response = requests.get(
        f"{API_URL}{path}",
        timeout=20,
    )
    response.raise_for_status()
    return response.json()


def archive_ml() -> None:
    if not MODEL_PATH.exists():
        raise RuntimeError(
            f"Model artifact missing: {MODEL_PATH}"
        )

    if not MODEL_CARD_PATH.exists():
        raise RuntimeError(
            f"Model card missing: {MODEL_CARD_PATH}"
        )

    storage = client()
    model_payload = MODEL_PATH.read_bytes()
    card_payload = MODEL_CARD_PATH.read_bytes()
    card = json.loads(card_payload)

    model_name = (
        card.get("model_name")
        or card.get("name")
        or card.get("model", {}).get("name")
        or "raqeeb_isolation_forest"
    )

    model_version = (
        card.get("model_version")
        or card.get("version")
        or card.get("model", {}).get("version")
        or "0.5.0-iforest"
    )

    prefix = (
        f"models/{model_name}/{model_version}"
    )

    model_object = put(
        storage,
        ML_BUCKET,
        f"{prefix}/model.joblib",
        model_payload,
        "application/octet-stream",
    )

    card_object = put(
        storage,
        ML_BUCKET,
        f"{prefix}/model_card.json",
        card_payload,
        "application/json",
    )

    created_at = now_iso()

    manifest = {
        "schema_version": (
            "raqeeb.ml.artifact.manifest.v1"
        ),
        "created_at": created_at,
        "model_name": model_name,
        "model_version": model_version,
        "model_type": (
            card.get("model_type")
            or card.get("type")
            or "IsolationForest"
        ),
        "objects": [
            model_object,
            card_object,
        ],
        "checksum_algorithm": "sha256",
        "archive_verified": (
            model_object["verified"]
            and card_object["verified"]
        ),
    }

    manifest_payload = json.dumps(
        manifest,
        indent=2,
        sort_keys=True,
    ).encode()

    manifest_object = put(
        storage,
        ML_BUCKET,
        f"{prefix}/manifest.json",
        manifest_payload,
        "application/json",
    )

    evidence_id = (
        "MLART-"
        + sha256(manifest_payload)[:16]
    )

    evidence = {
        "@timestamp": created_at,
        "schema_version": (
            "raqeeb.ml.artifact.evidence.v1"
        ),
        "evidence_type": (
            "minio_ml_artifact_manifest"
        ),
        "evidence_id": evidence_id,
        "model_name": model_name,
        "model_version": model_version,
        "bucket": ML_BUCKET,
        "manifest_object": manifest_object["object"],
        "model_sha256": model_object["sha256"],
        "model_card_sha256": card_object["sha256"],
        "archive_verified": (
            manifest["archive_verified"]
            and manifest_object["verified"]
        ),
    }

    index_evidence(evidence_id, evidence)

    print(json.dumps(evidence, indent=2))


def archive_governance() -> None:
    storage = client()
    created = now()
    created_at = created.isoformat()

    report = {
        "schema_version": (
            "raqeeb.governance.archive.v1"
        ),
        "created_at": created_at,
        "compliance_summary": api_get(
            "/api/compliance/summary?limit=50"
        ),
        "compliance_controls": api_get(
            "/api/compliance/controls"
        ),
        "lifecycle_summary": api_get(
            "/api/lifecycle/summary?limit=50"
        ),
    }

    raw = json.dumps(
        report,
        indent=2,
        sort_keys=True,
        default=str,
    ).encode()

    compressed = gzip.compress(raw)

    archive_id = (
        "GOV-"
        + created.strftime("%Y%m%dT%H%M%SZ")
    )

    prefix = (
        f"compliance/{created:%Y/%m/%d}/"
        f"{archive_id}"
    )

    report_object = put(
        storage,
        GOVERNANCE_BUCKET,
        f"{prefix}/governance-report.json.gz",
        compressed,
        "application/gzip",
    )

    manifest = {
        "schema_version": (
            "raqeeb.governance.manifest.v1"
        ),
        "archive_id": archive_id,
        "created_at": created_at,
        "report_object": report_object,
        "checksum_algorithm": "sha256",
        "archive_verified": report_object["verified"],
    }

    manifest_payload = json.dumps(
        manifest,
        indent=2,
        sort_keys=True,
    ).encode()

    manifest_object = put(
        storage,
        GOVERNANCE_BUCKET,
        f"{prefix}/manifest.json",
        manifest_payload,
        "application/json",
    )

    evidence = {
        "@timestamp": created_at,
        "schema_version": (
            "raqeeb.governance.archive.evidence.v1"
        ),
        "evidence_type": (
            "minio_governance_archive_manifest"
        ),
        "archive_id": archive_id,
        "bucket": GOVERNANCE_BUCKET,
        "report_object": report_object["object"],
        "manifest_object": manifest_object["object"],
        "report_sha256": report_object["sha256"],
        "archive_verified": (
            report_object["verified"]
            and manifest_object["verified"]
        ),
    }

    index_evidence(archive_id, evidence)

    print(json.dumps(evidence, indent=2))


def list_buckets() -> None:
    storage = client()

    buckets = [
        "raqeeb-log-archive",
        "raqeeb-case-archive",
        ML_BUCKET,
        GOVERNANCE_BUCKET,
    ]

    result = {}

    for bucket in buckets:
        if not storage.bucket_exists(bucket):
            result[bucket] = {
                "exists": False,
                "objects": [],
            }
            continue

        result[bucket] = {
            "exists": True,
            "objects": [
                {
                    "name": item.object_name,
                    "bytes": item.size,
                }
                for item in storage.list_objects(
                    bucket,
                    recursive=True,
                )
            ],
        }

    print(json.dumps(result, indent=2))


def reset_demo_archives() -> None:
    storage = client()

    # Model artifacts are platform artifacts and are preserved.
    buckets = [
        "raqeeb-log-archive",
        "raqeeb-case-archive",
        GOVERNANCE_BUCKET,
    ]

    if (
        os.getenv(
            "RESET_MODEL_ARTIFACTS",
            "false",
        ).lower()
        == "true"
    ):
        buckets.append(ML_BUCKET)

    removed = {}

    for bucket in buckets:
        if not storage.bucket_exists(bucket):
            removed[bucket] = 0
            continue

        objects = list(
            storage.list_objects(
                bucket,
                recursive=True,
            )
        )

        for item in objects:
            storage.remove_object(
                bucket,
                item.object_name,
            )

        storage.remove_bucket(bucket)
        removed[bucket] = len(objects)

    print(
        json.dumps(
            {
                "status": "reset",
                "removed": removed,
                "model_artifacts_preserved": (
                    ML_BUCKET not in buckets
                ),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    command = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "list"
    )

    if command == "ml":
        archive_ml()
    elif command == "governance":
        archive_governance()
    elif command == "list":
        list_buckets()
    elif command == "reset":
        reset_demo_archives()
    else:
        raise SystemExit(
            f"Unknown command: {command}"
        )
