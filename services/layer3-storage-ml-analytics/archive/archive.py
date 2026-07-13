#!/usr/bin/env python3

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import sys
from datetime import datetime, timezone
from typing import Any

import requests
from minio import Minio


OS_URL = os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "minio:9000").replace("http://", "").replace("https://", "")
MINIO_ACCESS_KEY = os.getenv("MINIO_ROOT_USER", "raqeebadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_ROOT_PASSWORD", "raqeebadmin123")
BUCKET = os.getenv("ARCHIVE_BUCKET", "raqeeb-log-archive")
EVIDENCE_INDEX = os.getenv("EVIDENCE_INDEX", "sec-evidence-000001")
INDICES = [
    item.strip()
    for item in os.getenv(
        "ARCHIVE_INDICES",
        "sec-raw-events-000001,sec-events-000001",
    ).split(",")
    if item.strip()
]


def now() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return now().isoformat()


def request(method: str, path: str, **kwargs: Any) -> requests.Response:
    response = requests.request(
        method,
        f"{OS_URL}/{path.lstrip('/')}",
        timeout=30,
        **kwargs,
    )
    response.raise_for_status()
    return response


def fetch_all(index: str) -> list[dict[str, Any]]:
    response = request(
        "POST",
        f"{index}/_search?scroll=1m",
        json={
            "size": 1000,
            "sort": ["_doc"],
            "query": {"match_all": {}},
        },
    )
    payload = response.json()
    scroll_id = payload.get("_scroll_id")
    documents: list[dict[str, Any]] = []

    try:
        while True:
            hits = payload.get("hits", {}).get("hits", [])
            if not hits:
                break

            for hit in hits:
                documents.append(
                    {
                        "_index": hit.get("_index", index),
                        "_id": hit.get("_id"),
                        "_source": hit.get("_source", {}),
                    }
                )

            if not scroll_id:
                break

            payload = request(
                "POST",
                "_search/scroll",
                json={"scroll": "1m", "scroll_id": scroll_id},
            ).json()
            scroll_id = payload.get("_scroll_id", scroll_id)
    finally:
        if scroll_id:
            try:
                request("DELETE", "_search/scroll", json={"scroll_id": [scroll_id]})
            except Exception:
                pass

    return documents


def gzip_ndjson(documents: list[dict[str, Any]]) -> bytes:
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0) as compressed:
        for document in documents:
            line = json.dumps(
                document,
                sort_keys=True,
                separators=(",", ":"),
                default=str,
            ).encode("utf-8")
            compressed.write(line + b"\n")
    return buffer.getvalue()


def sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def minio_client() -> Minio:
    return Minio(
        MINIO_ENDPOINT,
        access_key=MINIO_ACCESS_KEY,
        secret_key=MINIO_SECRET_KEY,
        secure=False,
    )


def ensure_bucket(client: Minio) -> None:
    if not client.bucket_exists(BUCKET):
        client.make_bucket(BUCKET)


def put_bytes(
    client: Minio,
    object_name: str,
    payload: bytes,
    content_type: str,
) -> dict[str, Any]:
    client.put_object(
        BUCKET,
        object_name,
        io.BytesIO(payload),
        length=len(payload),
        content_type=content_type,
    )
    stat = client.stat_object(BUCKET, object_name)

    return {
        "object": object_name,
        "bytes": len(payload),
        "stored_bytes": stat.size,
        "sha256": sha256(payload),
        "verified": stat.size == len(payload),
    }


def collect_demo_run_ids(documents: list[dict[str, Any]]) -> list[str]:
    values = {
        str(document.get("_source", {}).get("demo_run_id")).strip()
        for document in documents
        if document.get("_source", {}).get("demo_run_id")
    }
    return sorted(values)


def archive() -> None:
    timestamp = now()
    archive_id = f"ARCH-{timestamp.strftime('%Y%m%dT%H%M%SZ')}"
    date_prefix = timestamp.strftime("%Y/%m/%d")
    client = minio_client()
    ensure_bucket(client)

    manifest: dict[str, Any] = {
        "schema_version": "raqeeb.storage.archive.manifest.v1",
        "archive_id": archive_id,
        "created_at": now_iso(),
        "bucket": BUCKET,
        "archive_mode": "asynchronous_batch",
        "hot_store": "opensearch",
        "archive_store": "minio",
        "objects": [],
        "total_documents": 0,
        "demo_run_ids": [],
        "verified": False,
    }

    all_demo_runs: set[str] = set()

    for index in INDICES:
        documents = fetch_all(index)
        payload = gzip_ndjson(documents)

        tier = "raw" if "raw-events" in index else "normalized"
        object_name = (
            f"{tier}/{date_prefix}/{archive_id}/"
            f"{index}.ndjson.gz"
        )

        uploaded = put_bytes(
            client,
            object_name,
            payload,
            "application/gzip",
        )

        run_ids = collect_demo_run_ids(documents)
        all_demo_runs.update(run_ids)

        manifest["objects"].append(
            {
                "tier": tier,
                "source_index": index,
                "document_count": len(documents),
                "demo_run_ids": run_ids,
                **uploaded,
            }
        )
        manifest["total_documents"] += len(documents)

    manifest["demo_run_ids"] = sorted(all_demo_runs)
    manifest["verified"] = bool(manifest["objects"]) and all(
        item["verified"] for item in manifest["objects"]
    )

    manifest_payload = json.dumps(
        manifest,
        indent=2,
        sort_keys=True,
        default=str,
    ).encode("utf-8")

    manifest_object = (
        f"manifests/{date_prefix}/{archive_id}/manifest.json"
    )
    manifest["manifest_object"] = put_bytes(
        client,
        manifest_object,
        manifest_payload,
        "application/json",
    )

    evidence = {
        "@timestamp": now_iso(),
        "schema_version": "raqeeb.storage.archive.evidence.v1",
        "evidence_type": "minio_log_archive_manifest",
        "archive_id": archive_id,
        "bucket": BUCKET,
        "manifest_object": manifest_object,
        "archive_mode": "asynchronous_batch",
        "raw_document_count": sum(
            item["document_count"]
            for item in manifest["objects"]
            if item["tier"] == "raw"
        ),
        "normalized_document_count": sum(
            item["document_count"]
            for item in manifest["objects"]
            if item["tier"] == "normalized"
        ),
        "total_documents": manifest["total_documents"],
        "objects": manifest["objects"],
        "demo_run_ids": manifest["demo_run_ids"],
        "checksum_algorithm": "sha256",
        "archive_verified": manifest["verified"],
        "production_ingestion_blocked": False,
    }

    request(
        "PUT",
        f"{EVIDENCE_INDEX}/_doc/{archive_id}",
        json=evidence,
    )

    print(json.dumps({"status": "archived", **evidence}, indent=2))


def list_archive() -> None:
    client = minio_client()

    if not client.bucket_exists(BUCKET):
        print(json.dumps({"bucket": BUCKET, "exists": False, "objects": []}, indent=2))
        return

    objects = [
        {
            "object": item.object_name,
            "bytes": item.size,
            "last_modified": (
                item.last_modified.isoformat()
                if item.last_modified
                else None
            ),
        }
        for item in client.list_objects(BUCKET, recursive=True)
    ]

    print(
        json.dumps(
            {
                "bucket": BUCKET,
                "exists": True,
                "object_count": len(objects),
                "objects": objects,
            },
            indent=2,
        )
    )



API_URL = os.getenv("API_URL", "http://dashboard-api:8080").rstrip("/")
CASE_ARCHIVE_BUCKET = os.getenv(
    "CASE_ARCHIVE_BUCKET",
    "raqeeb-case-archive",
)

CLOSED_CASE_STATES = {
    "closed",
    "resolved",
    "false_positive",
    "true_positive",
    "closed_approved",
    "closed_false_positive",
    "suppressed",
}


def api_get(path: str) -> dict[str, Any]:
    response = requests.get(
        f"{API_URL}{path}",
        timeout=30,
    )
    response.raise_for_status()
    return response.json() if response.content else {}


def collect_strings(value: Any) -> list[str]:
    if isinstance(value, dict):
        result: list[str] = []
        for child in value.values():
            result.extend(collect_strings(child))
        return result

    if isinstance(value, list):
        result: list[str] = []
        for child in value:
            result.extend(collect_strings(child))
        return result

    if value is None:
        return []

    return [str(value)]


def fetch_index_sources(
    index: str,
    size: int = 1000,
) -> list[dict[str, Any]]:
    try:
        response = request(
            "POST",
            f"{index}/_search",
            json={
                "size": size,
                "query": {"match_all": {}},
            },
        )
    except Exception:
        return []

    return [
        {
            "_id": hit.get("_id"),
            "_index": hit.get("_index"),
            "_source": hit.get("_source", {}),
        }
        for hit in response.json().get("hits", {}).get("hits", [])
    ]


def related_documents(
    documents: list[dict[str, Any]],
    identifier: str,
) -> list[dict[str, Any]]:
    target = str(identifier or "").strip().lower()

    if not target:
        return []

    matched: list[dict[str, Any]] = []

    for document in documents:
        values = {
            value.strip().lower()
            for value in collect_strings(document)
            if str(value).strip()
        }

        if target in values:
            matched.append(document)

    return matched



def alert_aliases(value: Any) -> set[str]:
    raw = str(value or "").strip().upper()

    if not raw:
        return set()

    aliases = {raw.lower()}

    if raw.startswith("RXDR-ALERT-"):
        compact = raw[len("RXDR-ALERT-"):].replace("-", "")

        if len(compact) >= 8:
            aliases.add(
                f"RXDR-ALERT-{compact[-8:]}".lower()
            )

    return aliases


def related_alert_documents(
    documents: list[dict[str, Any]],
    alert_id: str,
) -> list[dict[str, Any]]:
    targets = alert_aliases(alert_id)

    if not targets:
        return []

    matched: list[dict[str, Any]] = []

    for document in documents:
        document_aliases: set[str] = set()

        for value in collect_strings(document):
            candidate = str(value or "").strip()

            if candidate.upper().startswith("RXDR-ALERT-"):
                document_aliases.update(
                    alert_aliases(candidate)
                )

        if targets.intersection(document_aliases):
            matched.append(document)

    return matched


def approved_soc_disposition(
    feedback_documents: list[dict[str, Any]],
) -> str | None:
    rows: list[tuple[str, str]] = []

    for document in feedback_documents:
        source = document.get("_source", {}) or {}

        if (
            str(source.get("status") or "").lower()
            != "approved"
        ):
            continue

        label = str(
            source.get("analyst_label") or ""
        ).lower()

        if label not in {
            "true_positive",
            "false_positive",
        }:
            continue

        timestamp = str(
            source.get("@timestamp") or ""
        )

        rows.append((timestamp, label))

    if not rows:
        return None

    rows.sort(reverse=True)
    latest_label = rows[0][1]

    return f"closed_{latest_label}"


def closed_case_eligible(case: dict[str, Any]) -> bool:
    case_status = str(
        case.get("case_status")
        or case.get("status")
        or ""
    ).strip().lower()

    alert_status = str(
        case.get("alert_workflow_status")
        or case.get("workflow_status")
        or ""
    ).strip().lower()

    return (
        case_status in CLOSED_CASE_STATES
        or alert_status in CLOSED_CASE_STATES
    )


def ensure_case_bucket(client: Minio) -> None:
    if not client.bucket_exists(CASE_ARCHIVE_BUCKET):
        client.make_bucket(CASE_ARCHIVE_BUCKET)


def put_case_object(
    client: Minio,
    object_name: str,
    payload: bytes,
    content_type: str,
) -> dict[str, Any]:
    client.put_object(
        CASE_ARCHIVE_BUCKET,
        object_name,
        io.BytesIO(payload),
        length=len(payload),
        content_type=content_type,
    )

    stat = client.stat_object(
        CASE_ARCHIVE_BUCKET,
        object_name,
    )

    return {
        "bucket": CASE_ARCHIVE_BUCKET,
        "object": object_name,
        "bytes": len(payload),
        "stored_bytes": stat.size,
        "sha256": sha256(payload),
        "verified": stat.size == len(payload),
    }


def gzip_json(value: dict[str, Any]) -> bytes:
    source = json.dumps(
        value,
        indent=2,
        sort_keys=True,
        default=str,
    ).encode("utf-8")

    buffer = io.BytesIO()

    with gzip.GzipFile(
        fileobj=buffer,
        mode="wb",
        mtime=0,
    ) as compressed:
        compressed.write(source)

    return buffer.getvalue()


def archive_closed_cases() -> None:
    cases_payload = api_get("/api/cases?limit=500")
    actions_payload = api_get(
        "/api/response/actions?limit=500"
    )

    cases = (
        cases_payload.get("cases")
        or cases_payload.get("items")
        or cases_payload.get("results")
        or []
    )
    actions = actions_payload.get("actions") or []

    eligible_cases = [
        case
        for case in cases
        if closed_case_eligible(case)
    ]

    if not eligible_cases:
        print(
            json.dumps(
                {
                    "status": "no_eligible_closed_cases",
                    "total_cases": len(cases),
                    "eligible_cases": 0,
                    "closed_states": sorted(CLOSED_CASE_STATES),
                    "message": (
                        "No case or linked alert currently has a closed, "
                        "resolved, true-positive, or false-positive state."
                    ),
                },
                indent=2,
            )
        )
        return

    evidence_documents = fetch_index_sources(
        "sec-evidence-000001"
    )
    audit_documents = fetch_index_sources(
        "sec-audit-000001"
    )
    feedback_documents = fetch_index_sources(
        "sec-ml-feedback-000001"
    )

    client = minio_client()
    ensure_case_bucket(client)

    archived: list[dict[str, Any]] = []

    for case in eligible_cases:
        case_id = str(
            case.get("case_id")
            or case.get("id")
            or ""
        ).strip()

        alert_id = str(
            case.get("source_alert_id")
            or case.get("alert_id")
            or case.get("linked_alert_id")
            or ""
        ).strip()

        if not case_id:
            continue

        case_actions = [
            action
            for action in actions
            if str(action.get("case_id") or "") == case_id
        ]

        case_evidence = related_documents(
            evidence_documents,
            case_id,
        )
        case_audit = related_documents(
            audit_documents,
            case_id,
        )
        alert_feedback = related_alert_documents(
            feedback_documents,
            alert_id,
        )

        soc_disposition = approved_soc_disposition(
            alert_feedback
        )

        alert_context: dict[str, Any] = {}

        if alert_id:
            try:
                encoded_alert_id = requests.utils.quote(
                    alert_id,
                    safe="",
                )
                alert_context = api_get(
                    "/api/selected-alert/context"
                    f"?alert_id={encoded_alert_id}"
                )
            except Exception as exc:
                alert_context = {
                    "status": "unavailable",
                    "error": str(exc),
                }

        archived_at = now_iso()

        bundle = {
            "schema_version": (
                "raqeeb.storage.closed_case_bundle.v1"
            ),
            "archived_at": archived_at,
            "case_id": case_id,
            "alert_id": alert_id,
            "final_case_status": (
                case.get("case_status")
                or case.get("status")
            ),
            "final_alert_status": (
                case.get("alert_workflow_status")
                or case.get("workflow_status")
            ),
            "case": case,
            "alert_context": alert_context,
            "response_actions": case_actions,
            "case_evidence": case_evidence,
            "audit_records": case_audit,
            "ml_feedback": alert_feedback,
            "soc_disposition": soc_disposition,
            "archive_reason": (
                "Case or linked alert reached a closed "
                "SOC workflow state."
            ),
        }

        compressed_bundle = gzip_json(bundle)

        bundle_object = (
            f"cases/{case_id}/case-bundle.json.gz"
        )

        bundle_result = put_case_object(
            client,
            bundle_object,
            compressed_bundle,
            "application/gzip",
        )

        manifest = {
            "schema_version": (
                "raqeeb.storage.closed_case_manifest.v1"
            ),
            "archived_at": archived_at,
            "case_id": case_id,
            "alert_id": alert_id,
            "case_status": (
                case.get("case_status")
                or case.get("status")
            ),
            "alert_workflow_status": (
                case.get("alert_workflow_status")
                or case.get("workflow_status")
            ),
            "response_action_count": len(case_actions),
            "evidence_count": len(case_evidence),
            "audit_record_count": len(case_audit),
            "ml_feedback_count": len(alert_feedback),
            "soc_disposition": soc_disposition,
            "bundle": bundle_result,
            "checksum_algorithm": "sha256",
            "archive_verified": bundle_result["verified"],
        }

        manifest_payload = json.dumps(
            manifest,
            indent=2,
            sort_keys=True,
            default=str,
        ).encode("utf-8")

        manifest_object = (
            f"cases/{case_id}/manifest.json"
        )

        manifest_result = put_case_object(
            client,
            manifest_object,
            manifest_payload,
            "application/json",
        )

        archive_evidence_id = (
            f"CASEARCH-{case_id.replace('CASE-', '')}"
        )

        archive_evidence = {
            "@timestamp": archived_at,
            "schema_version": (
                "raqeeb.storage.closed_case_evidence.v1"
            ),
            "evidence_type": (
                "minio_closed_case_archive_manifest"
            ),
            "archive_evidence_id": archive_evidence_id,
            "case_id": case_id,
            "alert_id": alert_id,
            "case_status": manifest["case_status"],
            "alert_workflow_status": (
                manifest["alert_workflow_status"]
            ),
            "bucket": CASE_ARCHIVE_BUCKET,
            "bundle_object": bundle_object,
            "manifest_object": manifest_object,
            "bundle_sha256": bundle_result["sha256"],
            "response_action_count": len(case_actions),
            "evidence_count": len(case_evidence),
            "audit_record_count": len(case_audit),
            "ml_feedback_count": len(alert_feedback),
            "soc_disposition": soc_disposition,
            "archive_verified": (
                bundle_result["verified"]
                and manifest_result["verified"]
            ),
            "production_workflow_blocked": False,
        }

        request(
            "PUT",
            f"{EVIDENCE_INDEX}/_doc/{archive_evidence_id}",
            json=archive_evidence,
        )

        archived.append(archive_evidence)

    print(
        json.dumps(
            {
                "status": "completed",
                "bucket": CASE_ARCHIVE_BUCKET,
                "eligible_cases": len(eligible_cases),
                "archived_cases": len(archived),
                "archives": archived,
            },
            indent=2,
        )
    )


def list_closed_case_archive() -> None:
    client = minio_client()

    if not client.bucket_exists(CASE_ARCHIVE_BUCKET):
        print(
            json.dumps(
                {
                    "bucket": CASE_ARCHIVE_BUCKET,
                    "exists": False,
                    "object_count": 0,
                    "objects": [],
                },
                indent=2,
            )
        )
        return

    objects = [
        {
            "object": item.object_name,
            "bytes": item.size,
            "last_modified": (
                item.last_modified.isoformat()
                if item.last_modified
                else None
            ),
        }
        for item in client.list_objects(
            CASE_ARCHIVE_BUCKET,
            recursive=True,
        )
    ]

    print(
        json.dumps(
            {
                "bucket": CASE_ARCHIVE_BUCKET,
                "exists": True,
                "object_count": len(objects),
                "objects": objects,
            },
            indent=2,
        )
    )

if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "archive"

    if command == "archive":
        archive()
    elif command == "list":
        list_archive()
    elif command == "archive-cases":
        archive_closed_cases()
    elif command == "list-cases":
        list_closed_case_archive()
    else:
        raise SystemExit(f"Unknown command: {command}")
