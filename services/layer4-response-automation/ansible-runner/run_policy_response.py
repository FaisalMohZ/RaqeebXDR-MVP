#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any

import requests


API_URL = os.getenv("API_URL", "http://dashboard-api:8080").rstrip("/")
OS_URL = os.getenv("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
MAX_ALERTS = int(os.getenv("MAX_ALERTS_PER_RUN", "2"))
MIN_RISK = int(os.getenv("MINIMUM_RISK_SCORE", "65"))
HIGH_RISK = int(os.getenv("IMMEDIATE_HIGH_RISK_SCORE", "75"))
TARGET_ALERT_ID = os.getenv("TARGET_ALERT_ID", "").strip()


def api(method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    response = requests.request(
        method,
        f"{API_URL}{path}",
        json=payload,
        timeout=30,
    )
    response.raise_for_status()
    return response.json() if response.content else {}


def os_search(index: str, size: int = 2000) -> list[dict[str, Any]]:
    response = requests.post(
        f"{OS_URL}/{index}/_search",
        json={
            "size": size,
            "query": {"match_all": {}},
        },
        timeout=30,
    )
    response.raise_for_status()
    return [
        hit.get("_source", {})
        for hit in response.json().get("hits", {}).get("hits", [])
    ]


def alerts() -> list[dict[str, Any]]:
    response = requests.post(
        f"{OS_URL}/sec-alerts-000001/_search",
        json={
            "size": 50,
            "sort": [
                {
                    "risk_score": {
                        "order": "desc",
                        "unmapped_type": "float",
                    }
                }
            ],
            "query": {"match_all": {}},
        },
        timeout=30,
    )
    response.raise_for_status()
    return [
        hit.get("_source", {})
        for hit in response.json().get("hits", {}).get("hits", [])
    ]


def alert_aliases(value: Any) -> set[str]:
    raw = str(value or "").strip().upper()

    if not raw:
        return set()

    result = {raw}
    compact = raw.replace(
        "RXDR-ALERT-",
        "",
    ).replace("-", "")

    if len(compact) >= 8:
        result.add(
            "RXDR-ALERT-" + compact[-8:]
        )

    return result



def strings(value: Any) -> list[str]:
    if isinstance(value, dict):
        result: list[str] = []
        for child in value.values():
            result.extend(strings(child))
        return result

    if isinstance(value, list):
        result: list[str] = []
        for child in value:
            result.extend(strings(child))
        return result

    if value is None:
        return []

    return [str(value)]


def related(document: dict[str, Any], identifiers: list[str]) -> bool:
    values = [value.lower() for value in strings(document)]
    targets = [value.lower() for value in identifiers if value]

    return any(
        target == value or target in value
        for target in targets
        for value in values
    )


def nested(document: dict[str, Any], *paths: str) -> Any:
    for path in paths:
        current: Any = document
        found = True

        for part in path.split("."):
            if not isinstance(current, dict) or part not in current:
                found = False
                break
            current = current[part]

        if found and current not in (None, ""):
            return current

    return None


def integer(value: Any) -> int:
    try:
        return int(float(value))
    except Exception:
        return 0


def floating(value: Any) -> float | None:
    try:
        return float(value)
    except Exception:
        return None


def ensure_case(alert_id: str, risk_score: int) -> str:
    encoded = urllib.parse.quote(alert_id, safe="")
    existing = api("GET", f"/api/cases/by-alert/{encoded}")
    case = existing.get("case") or {}

    case_id = case.get("case_id") or case.get("id")
    if case_id:
        return str(case_id)

    created = api(
        "POST",
        f"/api/cases/from-alert/{encoded}",
        {
            "actor": "ansible-policy-runner",
            "title": f"Automated response review for {alert_id}",
            "priority": "P1" if risk_score >= HIGH_RISK else "P2",
        },
    )
    case = created.get("case") or {}
    case_id = created.get("case_id") or case.get("case_id") or case.get("id")

    if not case_id:
        raise RuntimeError(f"Case creation failed for {alert_id}")

    return str(case_id)


def action_exists(
    existing_actions: list[dict[str, Any]],
    case_id: str,
    playbook_id: str,
) -> bool:
    return any(
        str(action.get("case_id")) == case_id
        and str(action.get("playbook_id")) == playbook_id
        and str(action.get("status", "")).lower()
        not in {"cancelled", "rejected"}
        for action in existing_actions
    )


def main() -> None:
    health = api("GET", "/health")
    if health.get("status") != "healthy":
        raise RuntimeError(f"Dashboard API unhealthy: {health}")

    xai_documents = os_search("sec-xai-000001")
    detection_documents = os_search("sec-detections-000001")
    ml_documents = os_search("sec-ml-000001")

    action_payload = api("GET", "/api/response/actions?limit=500")
    existing_actions = action_payload.get("actions", []) or []

    case_payload = api("GET", "/api/cases?limit=500")
    existing_cases = (
        case_payload.get("cases")
        or case_payload.get("items")
        or case_payload.get("results")
        or []
    )

    processed_alert_aliases: set[str] = set()

    for case in existing_cases:
        if (
            str(case.get("requested_by") or "").lower()
            != "ansible-policy-runner"
        ):
            continue

        case_id = str(
            case.get("case_id")
            or case.get("id")
            or ""
        )

        source_alert_id = str(
            case.get("source_alert_id")
            or case.get("alert_id")
            or case.get("linked_alert_id")
            or ""
        )

        case_actions = [
            action
            for action in existing_actions
            if str(action.get("case_id") or "")
            == case_id
        ]

        has_forensics = any(
            action.get("playbook_id")
            == "PBK-COLLECT-FORENSICS-SIM"
            and str(action.get("status") or "").lower()
            not in {"cancelled", "rejected"}
            for action in case_actions
        )

        has_active_containment = any(
            action.get("playbook_id")
            == "PBK-BLOCK-IP-SIM"
            and str(action.get("status") or "").lower()
            not in {"cancelled", "rejected"}
            and str(
                action.get("approval_status") or ""
            ).lower() != "rejected"
            for action in case_actions
        )

        if has_forensics and has_active_containment:
            processed_alert_aliases.update(
                alert_aliases(source_alert_id)
            )

    selected: list[dict[str, Any]] = []

    for alert in alerts():
        alert_id = str(
            alert.get("alert_id")
            or alert.get("display_id")
            or ""
        ).strip()
        correlation_id = str(alert.get("correlation_id") or "").strip()
        risk_score = integer(alert.get("risk_score"))
        severity = str(alert.get("severity") or "").lower()

        if not alert_id:
            continue

        if (
            TARGET_ALERT_ID
            and not (
                alert_aliases(alert_id)
                & alert_aliases(TARGET_ALERT_ID)
            )
        ):
            continue

        if (
            alert_aliases(alert_id)
            & processed_alert_aliases
        ):
            continue

        if severity not in {"high", "critical"}:
            continue
        if risk_score < MIN_RISK:
            continue

        identifiers = [alert_id, correlation_id]
        xai_matches = [
            document
            for document in xai_documents
            if related(document, identifiers)
        ]
        detection_matches = [
            document
            for document in detection_documents
            if related(document, identifiers)
        ]
        ml_matches = [
            document
            for document in ml_documents
            if related(document, identifiers)
        ]

        ml_scores = [
            score
            for score in (
                floating(
                    nested(
                        document,
                        "anomaly_score",
                        "ml.anomaly_score",
                        "score",
                    )
                )
                for document in ml_matches
            )
            if score is not None
        ]
        ml_is_anomaly = any(
            bool(
                nested(
                    document,
                    "is_anomaly",
                    "ml.is_anomaly",
                )
            )
            for document in ml_matches
        )

        immediate_high_risk = risk_score >= HIGH_RISK
        alert_event_count = integer(
            alert.get("event_count")
        )

        repeated_high_signal = (
            risk_score >= MIN_RISK
            and (
                len(detection_matches) >= 2
                or alert_event_count >= 3
            )
        )

        policy_passed = (
            len(xai_matches) >= 1
            and (immediate_high_risk or repeated_high_signal)
        )

        print(
            json.dumps(
                {
                    "alert_id": alert_id,
                    "risk_score": risk_score,
                    "severity": severity,
                    "xai_count": len(xai_matches),
                    "related_detection_count": len(detection_matches),
                    "alert_event_count": alert_event_count,
                    "ml_matches": len(ml_matches),
                    "ml_is_anomaly": ml_is_anomaly,
                    "ml_anomaly_score": max(ml_scores) if ml_scores else None,
                    "policy_passed": policy_passed,
                }
            )
        )

        if not policy_passed:
            continue

        selected.append(
            {
                "alert": alert,
                "alert_id": alert_id,
                "correlation_id": correlation_id,
                "risk_score": risk_score,
                "severity": severity,
                "xai_count": len(xai_matches),
                "related_detection_count": len(detection_matches),
                "ml_is_anomaly": ml_is_anomaly,
                "ml_anomaly_score": max(ml_scores) if ml_scores else None,
            }
        )

        if len(selected) >= MAX_ALERTS:
            break

    if not selected:
        print(
            json.dumps(
                {
                    "status": "no_eligible_alert",
                    "target_alert_id": TARGET_ALERT_ID or None,
                    "message": (
                        "No selected alert passed the current "
                        "risk, XAI and repetition policy."
                    ),
                    "destructive_execution": False,
                },
                indent=2,
            )
        )
        return

    for candidate in selected:
        alert = candidate["alert"]
        alert_id = candidate["alert_id"]
        case_id = ensure_case(alert_id, candidate["risk_score"])

        source_ip = str(
            nested(alert, "source.ip", "source_ip") or ""
        )
        host = str(nested(alert, "host.name", "host_name") or "")
        target = source_ip or host or alert_id

        create_forensics = not action_exists(
            existing_actions,
            case_id,
            "PBK-COLLECT-FORENSICS-SIM",
        )
        create_containment = not action_exists(
            existing_actions,
            case_id,
            "PBK-BLOCK-IP-SIM",
        )

        variables = {
            "api_url": API_URL,
            "alert_id": alert_id,
            "case_id": case_id,
            "risk_score": candidate["risk_score"],
            "severity": candidate["severity"],
            "xai_count": candidate["xai_count"],
            "related_detection_count": candidate["related_detection_count"],
            "ml_is_anomaly": candidate["ml_is_anomaly"],
            "ml_anomaly_score": candidate["ml_anomaly_score"],
            "source_ip": source_ip,
            "host": host,
            "target": target,
            "create_forensics": create_forensics,
            "create_containment": create_containment,
        }

        print(
            json.dumps(
                {
                    "selected_alert": alert_id,
                    "case_id": case_id,
                    "target": target,
                    "create_forensics": create_forensics,
                    "create_containment": create_containment,
                },
                indent=2,
            )
        )

        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".json",
            delete=False,
        ) as handle:
            json.dump(variables, handle)
            variables_path = handle.name

        try:
            subprocess.run(
                [
                    "ansible-playbook",
                    "-i",
                    "/app/automation/inventory/localhost.ini",
                    "/app/automation/playbooks/high_risk_response.yml",
                    "-e",
                    f"@{variables_path}",
                ],
                check=True,
            )
        finally:
            Path(variables_path).unlink(missing_ok=True)

    print(
        json.dumps(
            {
                "status": "completed",
                "selected_alerts": [
                    item["alert_id"] for item in selected
                ],
                "maximum_alerts_per_run": MAX_ALERTS,
                "destructive_execution": False,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
