import os
import socket
from typing import Any

import psycopg
import requests
from fastapi import FastAPI, HTTPException

app = FastAPI(title="Raqeeb XDR Dashboard API", version="0.1.0")


def ok(name: str, detail: str = "ok") -> dict[str, Any]:
    return {"name": name, "status": "healthy", "detail": detail}


def fail(name: str, exc: Exception) -> dict[str, Any]:
    return {"name": name, "status": "unhealthy", "detail": str(exc)}


def http_check(name: str, url: str) -> dict[str, Any]:
    try:
        response = requests.get(url, timeout=3)
        status = "healthy" if response.ok else "degraded"
        return {"name": name, "status": status, "detail": str(response.status_code)}
    except Exception as exc:
        return fail(name, exc)


def postgres_check() -> dict[str, Any]:
    try:
        dsn = os.getenv(
            "POSTGRES_DSN",
            "postgresql://"
            + os.getenv("POSTGRES_USER", "raqeeb")
            + ":"
            + os.getenv("POSTGRES_PASSWORD", "raqeeb_demo_password")
            + "@"
            + os.getenv("POSTGRES_HOST", "postgres")
            + ":"
            + os.getenv("POSTGRES_PORT", "5432")
            + "/"
            + os.getenv("POSTGRES_DB", "raqeebxdr"),
        )
        with psycopg.connect(dsn, connect_timeout=3) as conn:
            with conn.cursor() as cur:
                cur.execute("select 1")
                cur.fetchone()
        return ok("postgres")
    except Exception as exc:
        return fail("postgres", exc)


def kafka_check() -> dict[str, Any]:
    try:
        host = os.getenv("KAFKA_HOST", "kafka")
        port = int(os.getenv("KAFKA_PORT", "9092"))
        with socket.create_connection((host, port), timeout=3):
            return ok("kafka")
    except Exception as exc:
        return fail("kafka", exc)


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "service": "dashboard-api",
        "status": "healthy",
        "phase": "phase01",
        "schema_version": "raqeeb.health.v1"
    }


@app.get("/api/health/services")
def service_health() -> dict[str, Any]:
    opensearch_url = os.getenv("OPENSEARCH_URL", "http://opensearch:9200")
    minio_health_url = os.getenv("MINIO_HEALTH_URL", "http://minio:9000/minio/health/live")
    dashboard_ui_url = os.getenv("DASHBOARD_UI_URL", "http://dashboard-ui")

    services = [
        ok("dashboard-api"),
        kafka_check(),
        http_check("opensearch", f"{opensearch_url}/_cluster/health"),
        postgres_check(),
        http_check("minio", minio_health_url),
        http_check("dashboard-ui", dashboard_ui_url),
    ]

    overall = "healthy" if all(item["status"] == "healthy" for item in services) else "degraded"

    return {
        "schema_version": "raqeeb.health.services.v1",
        "phase": "phase01",
        "status": overall,
        "services": services
    }


@app.get("/api/ml/model-card")
def ml_model_card_proxy() -> dict[str, Any]:
    url = os.getenv("ML_MODEL_CARD_URL", "http://layer3-ml:8087/model-card")

    try:
        response = requests.get(url, timeout=5)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "schema_version": "raqeeb.dashboard.ml_model_card_proxy.v1",
                "service": "dashboard-api",
                "phase": "phase05",
                "status": "unavailable",
                "upstream": url,
                "error": str(exc),
            },
        )

    if not response.ok:
        raise HTTPException(
            status_code=503,
            detail={
                "schema_version": "raqeeb.dashboard.ml_model_card_proxy.v1",
                "service": "dashboard-api",
                "phase": "phase05",
                "status": "upstream_error",
                "upstream": url,
                "upstream_status_code": response.status_code,
                "upstream_body": response.text[:1000],
            },
        )

    return response.json()

