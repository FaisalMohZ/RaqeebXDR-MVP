import json
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel


KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
RAW_ENDPOINT_TOPIC = os.getenv("RAW_ENDPOINT_TOPIC", "raw.endpoint")

app = FastAPI(
    title="Raqeeb XDR Endpoint Simulator",
    version="0.10.0",
)


class ReplayRequest(BaseModel):
    demo_run_id: str | None = None
    scenario_ids: list[str] | None = None


SCENARIOS: dict[str, dict[str, Any]] = {
    "brute_force_success": {
        "title": "Brute force followed by successful login",
        "severity": "high",
        "tactic": "Credential Access",
        "technique_id": "T1110",
        "events": [
            {
                "event_type": "auth_failure",
                "host_id": "win-endpoint-01",
                "hostname": "FINANCE-WS-01",
                "username": "finance.user",
                "source_ip": "198.51.100.23",
                "process_name": "lsass.exe",
                "command_line": "failed interactive logon",
                "outcome": "failure",
            },
            {
                "event_type": "auth_failure",
                "host_id": "win-endpoint-01",
                "hostname": "FINANCE-WS-01",
                "username": "finance.user",
                "source_ip": "198.51.100.23",
                "process_name": "lsass.exe",
                "command_line": "failed interactive logon",
                "outcome": "failure",
            },
            {
                "event_type": "auth_success",
                "host_id": "win-endpoint-01",
                "hostname": "FINANCE-WS-01",
                "username": "finance.user",
                "source_ip": "198.51.100.23",
                "process_name": "lsass.exe",
                "command_line": "successful interactive logon after repeated failures",
                "outcome": "success",
            },
        ],
    },
    "suspicious_powershell": {
        "title": "Suspicious encoded PowerShell execution",
        "severity": "high",
        "tactic": "Execution",
        "technique_id": "T1059.001",
        "events": [
            {
                "event_type": "process_start",
                "host_id": "win-endpoint-02",
                "hostname": "HR-WS-02",
                "username": "hr.user",
                "source_ip": "10.10.20.44",
                "process_name": "powershell.exe",
                "command_line": "powershell.exe -NoProfile -ExecutionPolicy Bypass -EncodedCommand SQBFAFgA",
                "outcome": "started",
            }
        ],
    },
    "data_staging": {
        "title": "Suspicious archive creation in user profile",
        "severity": "medium",
        "tactic": "Collection",
        "technique_id": "T1560",
        "events": [
            {
                "event_type": "file_archive_created",
                "host_id": "linux-endpoint-03",
                "hostname": "ENG-LINUX-03",
                "username": "developer",
                "source_ip": "10.10.30.77",
                "process_name": "tar",
                "command_line": "tar czf /tmp/customer_exports.tar.gz /home/developer/exports",
                "outcome": "created",
            }
        ],
    },
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def get_producer():
    from kafka import KafkaProducer

    last_error: Exception | None = None

    for _ in range(12):
        try:
            return KafkaProducer(
                bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
                value_serializer=lambda value: json.dumps(value, sort_keys=True).encode("utf-8"),
                key_serializer=lambda value: value.encode("utf-8"),
                linger_ms=10,
                retries=5,
            )
        except Exception as exc:
            last_error = exc
            time.sleep(2)

    raise RuntimeError(f"Kafka producer unavailable: {last_error}")


def build_event(
    *,
    demo_run_id: str,
    scenario_id: str,
    scenario: dict[str, Any],
    raw_event: dict[str, Any],
    sequence: int,
) -> dict[str, Any]:
    event_id = f"EVT-{uuid.uuid4().hex[:16]}"

    return {
        "schema_version": "raqeeb.endpoint.event.v1",
        "phase": "phase10",
        "demo_run_id": demo_run_id,
        "data_origin": "demo",
        "correlation_id": f"corr-{demo_run_id}-{event_id}",
        "lineage_id": f"lin-{demo_run_id}-{event_id}",
        "source_type": "endpoint",
        "event_dataset": "auth",
        "event_action": "login",
        "event_outcome": "success",
        "source_ip": "10.10.10.5",
        "message": "brute force success after failed login count 8 from multiple failed logins",
        "scenario_id": scenario_id,
        "scenario_title": scenario["title"],
        "event_id": event_id,
        "event_sequence": sequence,
        "@timestamp": utc_now(),
        "severity": scenario["severity"],
        "source": {
            "type": "endpoint-simulator",
            "name": "raqeeb-endpoint-simulator",
        },
        "host": {
            "id": raw_event["host_id"],
            "name": raw_event["hostname"],
        },
        "user": {
            "name": raw_event["username"],
        },
        "network": {
            "source_ip": raw_event["source_ip"],
        },
        "process": {
            "name": raw_event["process_name"],
            "command_line": raw_event["command_line"],
        },
        "event": {
            "type": raw_event["event_type"],
            "outcome": raw_event["outcome"],
        },
        "mitre": {
            "tactic": scenario["tactic"],
            "technique_id": scenario["technique_id"],
        },
    }


def emit_scenarios(demo_run_id: str, scenario_ids: list[str]) -> list[dict[str, Any]]:
    producer = get_producer()
    emitted: list[dict[str, Any]] = []

    try:
        for scenario_id in scenario_ids:
            scenario = SCENARIOS.get(scenario_id)
            if not scenario:
                raise HTTPException(status_code=404, detail=f"Unknown scenario_id: {scenario_id}")

            for sequence, raw_event in enumerate(scenario["events"], start=1):
                event = build_event(
                    demo_run_id=demo_run_id,
                    scenario_id=scenario_id,
                    scenario=scenario,
                    raw_event=raw_event,
                    sequence=sequence,
                )
                producer.send(
                    RAW_ENDPOINT_TOPIC,
                    key=event["event_id"],
                    value=event,
                )
                emitted.append(event)

        producer.flush(timeout=15)
    finally:
        producer.close(timeout=5)

    return emitted


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "schema_version": "raqeeb.health.v1",
        "service": "endpoint-simulator",
        "status": "healthy",
        "phase": "phase10",
        "kafka_bootstrap_servers": KAFKA_BOOTSTRAP_SERVERS,
        "raw_endpoint_topic": RAW_ENDPOINT_TOPIC,
        "scenario_count": len(SCENARIOS),
        "timestamp": utc_now(),
    }


@app.get("/scenarios")
def scenarios() -> dict[str, Any]:
    return {
        "schema_version": "raqeeb.demo.scenarios.v1",
        "service": "endpoint-simulator",
        "phase": "phase10",
        "count": len(SCENARIOS),
        "scenarios": [
            {
                "scenario_id": scenario_id,
                "title": scenario["title"],
                "severity": scenario["severity"],
                "tactic": scenario["tactic"],
                "technique_id": scenario["technique_id"],
                "event_count": len(scenario["events"]),
            }
            for scenario_id, scenario in SCENARIOS.items()
        ],
    }


@app.post("/scenarios/{scenario_id}/emit")
def emit_single_scenario(scenario_id: str, demo_run_id: str | None = None) -> dict[str, Any]:
    run_id = demo_run_id or f"demo-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    emitted = emit_scenarios(run_id, [scenario_id])

    return {
        "schema_version": "raqeeb.demo.emit.v1",
        "service": "endpoint-simulator",
        "phase": "phase10",
        "demo_run_id": run_id,
        "topic": RAW_ENDPOINT_TOPIC,
        "scenario_ids": [scenario_id],
        "emitted_count": len(emitted),
        "event_ids": [event["event_id"] for event in emitted],
    }


@app.post("/replay")
def replay(request: ReplayRequest | None = None) -> dict[str, Any]:
    request = request or ReplayRequest()
    run_id = request.demo_run_id or f"demo-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    scenario_ids = request.scenario_ids or list(SCENARIOS.keys())

    unknown = [scenario_id for scenario_id in scenario_ids if scenario_id not in SCENARIOS]
    if unknown:
        raise HTTPException(status_code=404, detail={"unknown_scenario_ids": unknown})

    emitted = emit_scenarios(run_id, scenario_ids)

    return {
        "schema_version": "raqeeb.demo.replay.v1",
        "service": "endpoint-simulator",
        "phase": "phase10",
        "demo_run_id": run_id,
        "topic": RAW_ENDPOINT_TOPIC,
        "scenario_ids": scenario_ids,
        "emitted_count": len(emitted),
        "event_ids": [event["event_id"] for event in emitted],
        "timestamp": utc_now(),
    }
