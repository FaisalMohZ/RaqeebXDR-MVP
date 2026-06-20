from __future__ import annotations

import math
from typing import Any

import pandas as pd


FEATURE_LIST = [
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


def _get(doc: dict[str, Any], path: str, default: Any = None) -> Any:
    if not isinstance(doc, dict):
        return default

    if path in doc:
        return doc[path]

    cur: Any = doc
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return default
    return cur


def _get_any(doc: dict[str, Any], paths: list[str], default: Any = None) -> Any:
    for path in paths:
        value = _get(doc, path, None)
        if value is not None:
            return value
    return default


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        parsed = float(value)
        if not math.isfinite(parsed):
            return default
        return parsed
    except (TypeError, ValueError):
        return default


def _normalise_score(value: Any, default: float = 0.0) -> float:
    score = _to_float(value, default)
    return max(0.0, min(100.0, score))


def _timestamp(event: dict[str, Any]) -> pd.Timestamp:
    raw = _get_any(
        event,
        ["@timestamp", "timestamp", "event.created", "event.ingested", "processing_timestamp"],
    )
    ts = pd.to_datetime(raw, utc=True, errors="coerce")
    if pd.isna(ts):
        return pd.Timestamp("1970-01-01T00:00:00Z")
    return ts


def _asset_criticality(event: dict[str, Any]) -> float:
    value = _get_any(
        event,
        [
            "asset.criticality_score",
            "asset_criticality_score",
            "asset.criticality",
            "host.criticality_score",
            "host.asset_criticality",
            "host.criticality",
        ],
        0.0,
    )
    if isinstance(value, str):
        mapped = {
            "critical": 100.0,
            "high": 80.0,
            "medium": 50.0,
            "low": 20.0,
            "unknown": 0.0,
        }
        return mapped.get(value.strip().lower(), _normalise_score(value))
    return _normalise_score(value)


def _user_privilege(event: dict[str, Any]) -> float:
    value = _get_any(
        event,
        [
            "user.privilege_score",
            "user_privilege_score",
            "user.risk_score",
            "user.role",
            "user.privilege",
        ],
        0.0,
    )
    if isinstance(value, str):
        mapped = {
            "domain_admin": 100.0,
            "administrator": 90.0,
            "admin": 85.0,
            "root": 90.0,
            "privileged": 75.0,
            "service": 45.0,
            "standard": 20.0,
            "user": 20.0,
            "guest": 5.0,
        }
        return mapped.get(value.strip().lower(), _normalise_score(value))
    return _normalise_score(value)


def _listify(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _threat_intel_matches(event: dict[str, Any]) -> list[Any]:
    explicit_count = _get_any(
        event,
        ["threat_intel.match_count", "threat_intel_match_count", "ioc.match_count", "ioc_match_count"],
    )
    if explicit_count is not None:
        count = max(0, int(_to_float(explicit_count, 0.0)))
        return [None] * count

    return _listify(
        _get_any(
            event,
            [
                "threat_intel.matches",
                "threat_intel.ioc_matches",
                "ioc.matches",
                "ti.matches",
                "ioc_matches",
            ],
            [],
        )
    )


def _threat_intel_confidence(event: dict[str, Any], matches: list[Any]) -> float:
    direct = _get_any(
        event,
        [
            "threat_intel.max_confidence",
            "threat_intel.confidence",
            "threat_intel_max_confidence",
            "ioc.confidence",
            "ti.confidence",
        ],
    )
    if direct is not None:
        return _normalise_score(direct)

    scores: list[float] = []
    for item in matches:
        if isinstance(item, dict):
            scores.append(_normalise_score(_get_any(item, ["confidence", "score", "threat_score"], 0.0)))

    return max(scores) if scores else 0.0


def _text_signal(event: dict[str, Any]) -> str:
    fields = [
        _get_any(event, ["event.action", "action"], ""),
        _get_any(event, ["event.type", "type"], ""),
        _get_any(event, ["event.category", "category"], ""),
        _get_any(event, ["event.outcome", "outcome"], ""),
        _get_any(event, ["event.dataset", "dataset"], ""),
        _get_any(event, ["message", "log.message"], ""),
    ]
    return " ".join(str(x).lower() for x in fields if x is not None)


def _is_auth_event(text: str) -> bool:
    return any(token in text for token in ["login", "logon", "auth", "authentication", "signin", "sign-in"])


def _is_failed_login(event: dict[str, Any]) -> float:
    text = _text_signal(event)
    outcome = str(_get_any(event, ["event.outcome", "outcome"], "")).lower()
    has_failure = any(token in text for token in ["failed", "failure", "invalid", "denied"]) or outcome in {"failure", "failed"}
    return 1.0 if _is_auth_event(text) and has_failure else 0.0


def _is_login_success(event: dict[str, Any]) -> float:
    text = _text_signal(event)
    outcome = str(_get_any(event, ["event.outcome", "outcome"], "")).lower()
    has_success = any(token in text for token in ["success", "successful", "accepted"]) or outcome in {"success", "succeeded"}
    return 1.0 if _is_auth_event(text) and has_success else 0.0


def _data_transfer_volume(event: dict[str, Any]) -> float:
    return max(
        _to_float(_get_any(event, ["network.bytes", "event.bytes", "bytes"], 0.0)),
        _to_float(_get_any(event, ["source.bytes", "src.bytes", "bytes_out"], 0.0)),
        _to_float(_get_any(event, ["destination.bytes", "dst.bytes", "bytes_in"], 0.0)),
        _to_float(_get_any(event, ["network.transferred", "data_transfer_volume"], 0.0)),
    )


def _unique_destination_count(event: dict[str, Any]) -> float:
    explicit = _get_any(event, ["unique_destination_count", "network.unique_destination_count"])
    if explicit is not None:
        return _to_float(explicit, 0.0)

    destinations = _get_any(event, ["destination.ips", "network.destinations", "destinations"], None)
    if isinstance(destinations, list):
        return float(len(set(str(x) for x in destinations)))

    single = _get_any(event, ["destination.ip", "dst_ip", "destination_ip"], None)
    return 1.0 if single else 0.0


def _source_ip_reputation(event: dict[str, Any], ti_confidence: float) -> float:
    direct = _get_any(
        event,
        [
            "source.ip_reputation_score",
            "source.reputation_score",
            "source_ip_reputation_score",
            "src_ip_reputation_score",
        ],
    )
    if direct is not None:
        return _normalise_score(direct)
    return ti_confidence


def extract_base_features(event: dict[str, Any]) -> dict[str, float]:
    ts = _timestamp(event)
    matches = _threat_intel_matches(event)
    ti_confidence = _threat_intel_confidence(event, matches)

    return {
        "asset_criticality_score": _asset_criticality(event),
        "user_privilege_score": _user_privilege(event),
        "threat_intel_match_count": float(len(matches)),
        "threat_intel_max_confidence": ti_confidence,
        "is_failed_login": _is_failed_login(event),
        "is_login_success": _is_login_success(event),
        "hour_of_day": float(ts.hour),
        "is_off_hours": 1.0 if ts.hour < 7 or ts.hour >= 19 else 0.0,
        "failed_login_count_5m": 0.0,
        "success_after_failures_5m": 0.0,
        "distinct_hosts_for_user_10m": 0.0,
        "distinct_users_from_source_10m": 0.0,
        "data_transfer_volume": _data_transfer_volume(event),
        "unique_destination_count": _unique_destination_count(event),
        "source_ip_reputation_score": _source_ip_reputation(event, ti_confidence),
    }


def event_metadata(event: dict[str, Any]) -> dict[str, Any]:
    return {
        "timestamp": _timestamp(event),
        "event_id": _get_any(event, ["event_id", "id"], ""),
        "demo_run_id": _get_any(event, ["demo_run_id"], ""),
        "data_origin": _get_any(event, ["data_origin"], ""),
        "correlation_id": _get_any(event, ["correlation_id"], ""),
        "lineage_id": _get_any(event, ["lineage_id"], ""),
        "host_name": _get_any(event, ["host.name", "host_name"], ""),
        "user_name": _get_any(event, ["user.name", "user_name", "username"], ""),
        "source_ip": _get_any(event, ["source.ip", "source_ip", "src_ip"], ""),
    }


def build_feature_frame(events: list[dict[str, Any]]) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []

    for event in events:
        meta = event_metadata(event)
        records.append(
            {
                "event": event,
                "meta": meta,
                "timestamp": meta["timestamp"],
                "features": extract_base_features(event),
            }
        )

    records.sort(key=lambda item: item["timestamp"])

    for i, record in enumerate(records):
        current_ts = record["timestamp"]
        current_meta = record["meta"]
        current_features = record["features"]

        prior_5m = [
            r for r in records[:i]
            if pd.Timedelta(0) <= current_ts - r["timestamp"] <= pd.Timedelta(minutes=5)
        ]
        prior_10m = [
            r for r in records[:i]
            if pd.Timedelta(0) <= current_ts - r["timestamp"] <= pd.Timedelta(minutes=10)
        ]

        same_user_or_source_failed = [
            r for r in prior_5m
            if r["features"].get("is_failed_login", 0.0) == 1.0
            and (
                r["meta"].get("user_name") == current_meta.get("user_name")
                or r["meta"].get("source_ip") == current_meta.get("source_ip")
            )
        ]

        current_features["failed_login_count_5m"] = float(len(same_user_or_source_failed))
        current_features["success_after_failures_5m"] = (
            1.0
            if current_features.get("is_login_success", 0.0) == 1.0 and same_user_or_source_failed
            else 0.0
        )

        same_user_hosts = {
            str(r["meta"].get("host_name"))
            for r in prior_10m
            if r["meta"].get("user_name") == current_meta.get("user_name")
            and r["meta"].get("host_name")
        }
        if current_meta.get("host_name"):
            same_user_hosts.add(str(current_meta["host_name"]))

        same_source_users = {
            str(r["meta"].get("user_name"))
            for r in prior_10m
            if r["meta"].get("source_ip") == current_meta.get("source_ip")
            and r["meta"].get("user_name")
        }
        if current_meta.get("user_name"):
            same_source_users.add(str(current_meta["user_name"]))

        current_features["distinct_hosts_for_user_10m"] = float(len(same_user_hosts))
        current_features["distinct_users_from_source_10m"] = float(len(same_source_users))

    feature_rows = [{name: r["features"].get(name, 0.0) for name in FEATURE_LIST} for r in records]
    metadata_rows = [r["meta"] for r in records]

    df = pd.DataFrame(feature_rows, columns=FEATURE_LIST).fillna(0.0)
    return df, metadata_rows
