from __future__ import annotations

from datetime import datetime
from typing import Any


RISK_FORMULA_VERSION = "rxdr-risk-v1"
MODEL_ID = "rxdr-anomaly-baseline-v1"
MODEL_VERSION = "0.1.0"
INFERENCE_MODE = "online_shadow_scoring"


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except Exception:
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(round(_safe_float(value, default)))
    except Exception:
        return default


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _nested(obj: dict, path: str, default: Any = None) -> Any:
    cur = obj
    for part in path.split("."):
        if not isinstance(cur, dict):
            return default
        cur = cur.get(part)
    return default if cur is None else cur


def _severity_score(severity: Any) -> int:
    value = str(severity or "").lower()
    return {
        "low": 5,
        "medium": 12,
        "high": 20,
        "critical": 20,
    }.get(value, 5)


def _asset_score(alert: dict) -> int:
    raw = alert.get("asset_criticality_score")
    if raw is None:
        raw = _nested(alert, "asset.criticality_score", 0)

    value = _safe_float(raw)

    # Current demo/enrichment values are commonly 0-5.
    # Normalize 0-5 into ADR-021 0-15 contribution range.
    if 0 <= value <= 5:
        value = value * 3

    return _safe_int(_clamp(value, 0, 15))


def _user_score(alert: dict) -> int:
    raw = alert.get("user_privilege_score")
    if raw is None:
        raw = _nested(alert, "user.privilege_score", 0)

    if raw in (True, "true", "True", "yes", "privileged"):
        return 10

    value = _safe_float(raw)

    # Current demo/enrichment values are commonly 0-5.
    # Normalize 0-5 into ADR-021 0-10 contribution range.
    if 0 <= value <= 5:
        value = value * 2

    return _safe_int(_clamp(value, 0, 10))


def _event_count(alert: dict) -> int:
    if alert.get("event_count") is not None:
        return max(1, _safe_int(alert.get("event_count"), 1))

    event_ids = alert.get("event_ids")
    if isinstance(event_ids, list) and event_ids:
        return len(event_ids)

    return 1


def _correlation_score(alert: dict) -> int:
    count = _event_count(alert)
    if count >= 3:
        return 15
    if count == 2:
        return 8
    return 0


def _mitre_text(alert: dict) -> str:
    mitre = alert.get("mitre") or {}
    values: list[str] = []

    if isinstance(mitre, dict):
        for key in ("technique", "technique_id", "id", "tactic", "name"):
            value = mitre.get(key)
            if value:
                values.append(str(value))
    elif isinstance(mitre, list):
        values.extend(str(v) for v in mitre if v)
    elif mitre:
        values.append(str(mitre))

    return " ".join(values).upper()


def _mitre_stage_score(alert: dict) -> int:
    text = _mitre_text(alert)

    if "T1078" in text:
        return 10
    if "T1110" in text:
        return 8
    if "CREDENTIAL" in text or "PRIVILEGE" in text or "LATERAL" in text:
        return 8
    if text:
        return 5
    return 0


def _off_hours_score(alert: dict) -> int:
    ts = alert.get("@timestamp") or alert.get("timestamp") or alert.get("processing_timestamp")
    if not ts:
        return 0

    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if dt.hour < 6 or dt.hour >= 20:
            return 5
    except Exception:
        return 0

    return 0


def _threat_intel_score(alert: dict) -> int:
    # Detection-time scoring does not perform IOC lookup.
    # Risk service will enrich this field using IOC files.
    confidence = _safe_float(
        alert.get("threat_intel_confidence")
        or alert.get("threat_intel_confidence_raw")
        or 0
    )
    return _safe_int(_clamp(confidence, 0, 100) * 0.15)


def _ml_profile(alert: dict) -> dict:
    signals: list[str] = []
    raw = 0.15

    if _event_count(alert) >= 3:
        raw += 0.28
        signals.append("correlated_event_burst")

    if _asset_score(alert) >= 12:
        raw += 0.10
        signals.append("critical_asset_context")

    if _user_score(alert) >= 8:
        raw += 0.12
        signals.append("privileged_identity_context")

    if _off_hours_score(alert) > 0:
        raw += 0.12
        signals.append("off_hours_activity")

    if str(alert.get("severity", "")).lower() in ("high", "critical"):
        raw += 0.10
        signals.append("high_severity_rule_context")

    anomaly_score = round(_clamp(raw, 0.0, 0.99), 2)
    confidence = round(_clamp(0.55 + len(signals) * 0.06, 0.55, 0.91), 2)

    return {
        "model_id": MODEL_ID,
        "model_version": MODEL_VERSION,
        "model_type": "deterministic_feature_baseline",
        "inference_mode": INFERENCE_MODE,
        "anomaly_score": anomaly_score,
        "confidence": confidence,
        "signals": signals,
        "feature_vector": {
            "event_count": _event_count(alert),
            "asset_criticality_score": _asset_score(alert),
            "user_privilege_score": _user_score(alert),
            "mitre_stage_score": _mitre_stage_score(alert),
            "off_hours_score": _off_hours_score(alert),
        },
    }


def _band_priority(score: int) -> dict:
    if score >= 80:
        return {"risk_band": "critical", "severity": "critical", "priority": "P1"}
    if score >= 60:
        return {"risk_band": "high", "severity": "high", "priority": "P2"}
    if score >= 30:
        return {"risk_band": "medium", "severity": "medium", "priority": "P3"}
    return {"risk_band": "low", "severity": "low", "priority": "P4"}


def _xai(alert: dict, components: dict, ml: dict, score: int, band: str) -> dict:
    labels = {
        "rule_severity_score": "rule severity",
        "asset_criticality_score": "asset criticality",
        "user_privilege_score": "user privilege",
        "threat_intel_score": "threat intelligence",
        "correlation_score": "correlation strength",
        "mitre_stage_score": "MITRE attacker-stage context",
        "ml_anomaly_score": "ML anomaly shadow score",
        "off_hours_score": "off-hours or unusual timing",
    }

    ranked = sorted(
        [(name, _safe_float(value)) for name, value in components.items()],
        key=lambda item: item[1],
        reverse=True,
    )

    top = [
        {
            "component": name,
            "label": labels.get(name, name),
            "contribution": value,
        }
        for name, value in ranked
        if value > 0
    ][:5]

    explanations = [
        {
            "component": item["component"],
            "contribution": item["contribution"],
            "reason": f"{item['label']} contributed {item['contribution']} points to the deterministic alert risk score.",
        }
        for item in top
    ]

    rule = alert.get("rule_name") or alert.get("rule_id") or "the detection rule"
    host = _nested(alert, "host.name", "the observed asset")
    user = _nested(alert, "user.name", "the observed identity")

    return {
        "xai_summary": (
            f"{band.title()} risk score {score} was assigned to {rule} "
            f"for {user} on {host}. Primary drivers: "
            f"{', '.join(item['label'] for item in top[:3]) if top else 'baseline rule context'}."
        ),
        "risk_explanation": explanations,
        "top_risk_drivers": top,
    }


def compute_alert_risk_profile(alert: dict) -> dict:
    ml = _ml_profile(alert)

    components = {
        "rule_severity_score": _severity_score(alert.get("severity")),
        "asset_criticality_score": _asset_score(alert),
        "user_privilege_score": _user_score(alert),
        "threat_intel_score": _threat_intel_score(alert),
        "correlation_score": _correlation_score(alert),
        "mitre_stage_score": _mitre_stage_score(alert),
        "ml_anomaly_score": _safe_int(ml["anomaly_score"] * 10),
        "off_hours_score": _off_hours_score(alert),
    }

    score = _safe_int(_clamp(sum(components.values()), 0, 100))
    mapped = _band_priority(score)
    xai = _xai(alert, components, ml, score, mapped["risk_band"])

    return {
        "risk_score": score,
        "risk_band": mapped["risk_band"],
        "risk_level": mapped["risk_band"],
        "severity": mapped["severity"],
        "priority": mapped["priority"],
        "risk_formula_version": RISK_FORMULA_VERSION,
        "risk_components": components,
        "ml": ml,
        "xai_summary": xai["xai_summary"],
        "risk_explanation": xai["risk_explanation"],
        "top_risk_drivers": xai["top_risk_drivers"],
    }
