#!/usr/bin/env bash
set -Eeuo pipefail

trap '
  rc=$?
  echo
  echo "Fleet stopped safely at line ${LINENO}, code ${rc}."
  echo "No platform reset or destructive action was performed."
  exit "${rc}"
' ERR

cd "$(dirname "$0")/.."

EVENT_COUNT="${EVENT_COUNT:-20}"
PROFILE="${PROFILE:-random}"
RUN_AUTOMATION="${RUN_AUTOMATION:-false}"
WAIT_SECONDS="${WAIT_SECONDS:-25}"
GATEWAY_BASE="${GATEWAY_BASE:-http://localhost:8098}"

if ! [[ "$EVENT_COUNT" =~ ^[0-9]+$ ]]; then
  echo "ERROR: EVENT_COUNT must be numeric."
  exit 1
fi

if [ "$EVENT_COUNT" -lt 10 ]; then
  echo "ERROR: EVENT_COUNT must be at least 10."
  exit 1
fi

RUN_ID="${RUN_ID:-gateway-behavior-$(date -u +%Y%m%dT%H%M%SZ)-$RANDOM}"

RUN_ID="${RUN_ID//[[:space:]]/}"

BEFORE_FILE="/tmp/${RUN_ID}-alerts-before.json"
AFTER_FILE="/tmp/${RUN_ID}-alerts-after.json"
TARGET_FILE="/tmp/${RUN_ID}-target-alert.txt"

required_urls=(
  "http://localhost:9200/_cluster/health"
  "${GATEWAY_BASE}/health"
)

echo "== Dependency validation =="

for url in "${required_urls[@]}"; do
  if curl -m 10 -fsS "$url" >/dev/null; then
    echo "OK: $url"
  else
    echo "ERROR: dependency unavailable: $url"
    exit 1
  fi
done

echo
echo "Raqeeb XDR Incremental Gateway Fleet"
echo "Run ID:       $RUN_ID"
echo "Requested:    $PROFILE"
echo "Events:       $EVENT_COUNT"
echo "Automation:   $RUN_AUTOMATION"
echo "Wait seconds: $WAIT_SECONDS"
echo

curl -m 15 -fsS -X POST \
  "http://localhost:9200/sec-alerts-000001/_search" \
  -H 'Content-Type: application/json' \
  -d '{
    "size": 2000,
    "_source": [
      "alert_id",
      "risk_score",
      "severity",
      "rule_id",
      "rule_name",
      "@timestamp"
    ],
    "query": {
      "match_all": {}
    }
  }' > "$BEFORE_FILE"

echo "== Evidence counts before =="

for index in \
  sec-raw-events-000001 \
  sec-events-000001 \
  sec-alerts-000001 \
  sec-detections-000001 \
  sec-risk-000001 \
  sec-ml-000001 \
  sec-xai-000001 \
  sec-ti-matches-000001 \
  sec-dlq-000001
do
  printf "%-31s " "$index"

  curl -m 10 -fsS \
    "http://localhost:9200/${index}/_count" \
    | python3 -c '
import json
import sys
print(json.load(sys.stdin).get("count", 0))
'
done

export EVENT_COUNT PROFILE RUN_ID GATEWAY_BASE

python3 - <<'PY'
from __future__ import annotations

import json
import os
import random
import secrets
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any


event_count = int(os.environ["EVENT_COUNT"])
requested_profile = os.environ["PROFILE"].strip().lower()
run_id = os.environ["RUN_ID"]
gateway_base = os.environ["GATEWAY_BASE"].rstrip("/")

valid_profiles = {
    "credential_activity",
    "powershell_activity",
    "dns_activity",
    "data_transfer_activity",
    "benign_only",
    "showcase_mixed",
}

if requested_profile == "random":
    profile = random.choice(
        sorted(valid_profiles - {"benign_only", "showcase_mixed"})
    )
elif requested_profile in valid_profiles:
    profile = requested_profile
else:
    raise SystemExit(
        "PROFILE must be random, credential_activity, "
        "powershell_activity, dns_activity, "
        "data_transfer_activity, benign_only or showcase_mixed."
    )


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def discover_ingestion_route() -> str:
    request = urllib.request.Request(
        gateway_base + "/openapi.json",
        headers={"Accept": "application/json"},
    )

    with urllib.request.urlopen(
        request,
        timeout=10,
    ) as response:
        document = json.load(response)

    candidates: list[tuple[int, str]] = []

    for path, methods in document.get("paths", {}).items():
        if "post" not in methods:
            continue

        lowered = path.lower()
        score = 0

        if "ingest" in lowered:
            score += 100
        if "event" in lowered:
            score += 50
        if "collect" in lowered:
            score += 30

        candidates.append((score, path))

    if not candidates:
        raise RuntimeError(
            "No Collector Gateway POST ingestion route found."
        )

    candidates.sort(reverse=True)
    return candidates[0][1]


gateway_path = discover_ingestion_route()
gateway_url = gateway_base + gateway_path
suffix = secrets.token_hex(3).upper()

hosts = [
    "FINANCE-WS",
    "HR-WS",
    "RECEPTION-WS",
    "FACULTY-WS",
    "IT-ADMIN-WS",
    "LIBRARY-WS",
    "DEV-WS",
]

users = [
    "finance.user",
    "hr.user",
    "reception.user",
    "faculty.user",
    "helpdesk.user",
    "library.user",
    "developer.user",
]

benign_templates = [
    {
        "dataset": "authentication",
        "category": ["authentication"],
        "type": ["start"],
        "action": "login",
        "outcome": "success",
        "message": "interactive login succeeded",
    },
    {
        "dataset": "process",
        "category": ["process"],
        "type": ["start"],
        "action": "process_start",
        "outcome": "success",
        "message": "business application process started",
    },
    {
        "dataset": "dns",
        "category": ["network"],
        "type": ["protocol"],
        "action": "dns_query",
        "outcome": "success",
        "message": "DNS query completed",
    },
    {
        "dataset": "network",
        "category": ["network"],
        "type": ["connection"],
        "action": "connection",
        "outcome": "success",
        "message": "internal application connection established",
    },
    {
        "dataset": "file",
        "category": ["file"],
        "type": ["access"],
        "action": "file_open",
        "outcome": "success",
        "message": "business document opened",
    },
]


def base_event(sequence: int) -> dict[str, Any]:
    host = (
        f"{random.choice(hosts)}-"
        f"{random.randint(1, 99):02d}-"
        f"{suffix}"
    )

    user = (
        f"{random.choice(users)}"
        f"{random.randint(1, 99):02d}"
    )

    return {
        "schema_version": "raqeeb.telemetry.endpoint.v1",
        "@timestamp": utc_now(),
        "event_id": (
            f"EVT-BEH-{suffix}-{sequence:03d}-"
            f"{secrets.token_hex(5).upper()}"
        ),
        "demo_run_id": run_id,
        "data_origin": "gateway-behavior-fleet",
        "simulation_profile": profile,
        "host": {"name": host},
        "user": {"name": user},
        "source": {
            "ip": (
                f"10.20.{random.randint(1, 80)}."
                f"{random.randint(10, 240)}"
            )
        },
        "event": {"sequence": sequence},
        "labels": {
            "simulation": "endpoint_behavior",
            "batch_suffix": suffix,
        },
    }


def benign_event(sequence: int) -> dict[str, Any]:
    document = base_event(sequence)
    template = random.choice(benign_templates)

    document["event"].update(
        {
            "dataset": template["dataset"],
            "category": template["category"],
            "type": template["type"],
            "action": template["action"],
            "outcome": template["outcome"],
        }
    )

    document["message"] = (
        f'{template["message"]} '
        f'[run={run_id} seq={sequence}]'
    )

    if template["dataset"] == "process":
        document["process"] = {
            "name": random.choice(
                [
                    "chrome.exe",
                    "outlook.exe",
                    "teams.exe",
                    "excel.exe",
                ]
            ),
            "pid": random.randint(1000, 30000),
        }

    elif template["dataset"] == "dns":
        document["dns"] = {
            "question": {
                "name": random.choice(
                    [
                        "intranet.local",
                        "updates.example.net",
                        "mail.example.net",
                    ]
                )
            }
        }

    elif template["dataset"] == "network":
        document["destination"] = {
            "ip": (
                f"10.30.{random.randint(1, 20)}."
                f"{random.randint(10, 240)}"
            ),
            "port": random.choice([443, 8443, 5432]),
        }

    return document


def credential_events(start: int) -> list[dict[str, Any]]:
    host = f"FINANCE-WS-{random.randint(10, 90):02d}-{suffix}"
    user = f"finance.user{random.randint(10, 99)}"

    source_ip = random.choice(
        [
            "10.10.10.5",
            "10.44.12.25",
            "10.44.12.31",
        ]
    )

    result = []

    for offset, outcome in enumerate(
        ["failure", "failure", "failure", "success"]
    ):
        sequence = start + offset
        document = base_event(sequence)

        document["host"] = {"name": host}
        document["user"] = {"name": user}
        document["source"] = {"ip": source_ip}

        document["event"].update(
            {
                "dataset": "authentication",
                "category": ["authentication"],
                "type": ["start"],
                "action": "login",
                "outcome": outcome,
            }
        )

        document["message"] = (
            f"login {outcome} "
            f"[run={run_id} seq={sequence}]"
        )

        result.append(document)

    return result


def powershell_events(start: int) -> list[dict[str, Any]]:
    commands = [
        "powershell.exe -NoProfile Get-Process",
        (
            "powershell.exe -NoProfile "
            "-EncodedCommand SQBFAFgA"
        ),
    ]

    result = []

    for offset, command in enumerate(commands):
        sequence = start + offset
        document = base_event(sequence)

        document["event"].update(
            {
                "dataset": "process",
                "category": ["process"],
                "type": ["start"],
                "action": "process_start",
                "outcome": "success",
            }
        )

        document["process"] = {
            "name": "powershell.exe",
            "pid": random.randint(1000, 30000),
            "command_line": command,
            "parent": {
                "name": random.choice(
                    [
                        "explorer.exe",
                        "cmd.exe",
                        "winword.exe",
                    ]
                )
            },
        }

        document["message"] = (
            f"powershell process started "
            f"[run={run_id} seq={sequence}]"
        )

        result.append(document)

    return result


def dns_events(start: int) -> list[dict[str, Any]]:
    domain = random.choice(
        [
            "evil-login.test",
            "c2-demo.test",
            "telemetry-update.test",
        ]
    )

    result = []

    for offset in range(4):
        sequence = start + offset
        document = base_event(sequence)

        document["event"].update(
            {
                "dataset": "dns",
                "category": ["network"],
                "type": ["protocol"],
                "action": "dns_query",
                "outcome": "success",
            }
        )

        document["dns"] = {
            "question": {
                "name": domain,
                "type": "A",
            }
        }

        document["message"] = (
            f"DNS query for {domain} "
            f"[run={run_id} seq={sequence}]"
        )

        result.append(document)

    return result


def transfer_events(start: int) -> list[dict[str, Any]]:
    host = f"HR-WS-{random.randint(10, 90):02d}-{suffix}"
    user = f"hr.user{random.randint(10, 99)}"

    activities = [
        {
            "dataset": "file",
            "action": "archive_create",
            "message": "archive file created",
            "file": {
                "name": f"records-{suffix}.zip",
                "path": (
                    f"C:\\Users\\{user}\\Documents\\"
                    f"records-{suffix}.zip"
                ),
                "size": random.randint(
                    20_000_000,
                    90_000_000,
                ),
            },
        },
        {
            "dataset": "network",
            "action": "connection",
            "message": "outbound network connection established",
            "network": {
                "bytes": random.randint(
                    25_000_000,
                    120_000_000,
                )
            },
            "destination": {
                "ip": "198.51.100.44",
                "port": 443,
            },
        },
        {
            "dataset": "file",
            "action": "file_delete",
            "message": "temporary archive file deleted",
            "file": {
                "name": f"records-{suffix}.zip",
            },
        },
    ]

    result = []

    for offset, activity in enumerate(activities):
        sequence = start + offset
        document = base_event(sequence)

        document["host"] = {"name": host}
        document["user"] = {"name": user}

        document["event"].update(
            {
                "dataset": activity["dataset"],
                "category": [
                    (
                        "network"
                        if activity["dataset"] == "network"
                        else "file"
                    )
                ],
                "type": ["info"],
                "action": activity["action"],
                "outcome": "success",
            }
        )

        document["message"] = (
            f'{activity["message"]} '
            f'[run={run_id} seq={sequence}]'
        )

        for key in (
            "file",
            "network",
            "destination",
        ):
            if key in activity:
                document[key] = activity[key]

        result.append(document)

    return result


def showcase_mixed_events(
    start: int,
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    cursor = start

    credential_batch = credential_events(cursor)

    for document in credential_batch:
        document["source"]["ip"] = "10.55.10.5"
        document["host"]["name"] = (
            f"FINANCE-WS-SHOWCASE-{suffix}"
        )
        document["user"]["name"] = (
            "finance.user.showcase"
        )
        document["labels"][
            "showcase_scenario"
        ] = "credential_sequence"

    result.extend(credential_batch)
    cursor += len(credential_batch)

    powershell_batch = powershell_events(cursor)

    for document in powershell_batch:
        document["source"]["ip"] = "10.55.20.15"
        document["host"]["name"] = (
            f"DEV-WS-SHOWCASE-{suffix}"
        )
        document["user"]["name"] = (
            "developer.user.showcase"
        )
        document["labels"][
            "showcase_scenario"
        ] = "encoded_powershell"

    result.extend(powershell_batch)
    cursor += len(powershell_batch)

    dns_batch = dns_events(cursor)

    for document in dns_batch:
        document["source"]["ip"] = "10.55.30.25"
        document["host"]["name"] = (
            f"FACULTY-WS-SHOWCASE-{suffix}"
        )
        document["user"]["name"] = (
            "faculty.user.showcase"
        )
        document.setdefault(
            "dns",
            {},
        ).setdefault(
            "question",
            {},
        )["name"] = "sync-node.raqeeb-demo.net"

        document["labels"][
            "showcase_scenario"
        ] = "dns_beacon_sequence"

    result.extend(dns_batch)
    cursor += len(dns_batch)

    transfer_batch = transfer_events(cursor)

    for document in transfer_batch:
        document["source"]["ip"] = "10.10.10.5"
        document["host"]["name"] = (
            f"FINANCE-FILE-SRV-{suffix}"
        )
        document["host"]["criticality"] = "critical"
        document["user"]["name"] = (
            "finance.admin.showcase"
        )
        document["user"]["privilege"] = "privileged"
        document["labels"][
            "showcase_scenario"
        ] = "large_external_transfer"

        event = document.setdefault("event", {})

        if event.get("dataset") == "network":
            event["action"] = "network_transfer"

            document.setdefault(
                "destination",
                {},
            )["ip"] = "45.67.89.10"

            document.setdefault(
                "destination",
                {},
            )["port"] = 443

            document.setdefault(
                "network",
                {},
            )["bytes"] = 80_000_000

        if event.get("dataset") == "file":
            document.setdefault(
                "file",
                {},
            )["size"] = 50_000_000

    result.extend(transfer_batch)

    return result


behavior_functions = {
    "credential_activity": credential_events,
    "powershell_activity": powershell_events,
    "dns_activity": dns_events,
    "data_transfer_activity": transfer_events,
    "benign_only": lambda start: [],
    "showcase_mixed": showcase_mixed_events,
}

behavior = behavior_functions[profile](1)

if event_count < len(behavior):
    raise SystemExit(
        f"EVENT_COUNT must be at least {len(behavior)} "
        f"for profile {profile}."
    )

routine_count = event_count - len(behavior)

events = list(behavior)

routine_events = []

for sequence in range(
    len(behavior) + 1,
    event_count + 1,
):
    routine_events.append(benign_event(sequence))

# Routine activity may be randomized, but events belonging to one
# correlated behavior scenario retain their original order.
random.shuffle(routine_events)

if behavior:
    insertion_point = random.randint(
        0,
        len(routine_events),
    )

    events = (
        routine_events[:insertion_point]
        + list(behavior)
        + routine_events[insertion_point:]
    )
else:
    events = routine_events

# Preserve event.sequence as the scenario sequence.
# Record delivery order separately as simulation metadata.
for delivery_order, document in enumerate(events, start=1):
    labels = document.setdefault("labels", {})
    labels["delivery_order"] = delivery_order

print(
    json.dumps(
        {
            "demo_run_id": run_id,
            "selected_profile": profile,
            "gateway_url": gateway_url,
            "event_count": len(events),
            "behavior_events": len(behavior),
            "routine_events": routine_count,
            "risk_fields_supplied": False,
            "anomaly_fields_supplied": False,
            "alert_severity_supplied": False,
            "playbook_fields_supplied": False,
        },
        indent=2,
    )
)

accepted = 0

for document in events:
    request = urllib.request.Request(
        gateway_url,
        data=json.dumps(document).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=20,
        ) as response:
            response.read()
            accepted += 1

    except urllib.error.HTTPError as exc:
        body = exc.read().decode(
            "utf-8",
            errors="replace",
        )

        raise RuntimeError(
            f"Gateway rejected event: HTTP "
            f"{exc.code}: {body}"
        ) from exc

    time.sleep(random.uniform(0.02, 0.12))

print(
    json.dumps(
        {
            "status": "submitted",
            "accepted": accepted,
            "demo_run_id": run_id,
            "selected_profile": profile,
        },
        indent=2,
    )
)
PY

echo
echo "Waiting ${WAIT_SECONDS}s for pipeline processing..."
sleep "$WAIT_SECONDS"

curl -m 15 -fsS -X POST \
  "http://localhost:9200/sec-alerts-000001/_search" \
  -H 'Content-Type: application/json' \
  -d '{
    "size": 2000,
    "_source": [
      "alert_id",
      "risk_score",
      "severity",
      "rule_id",
      "rule_name",
      "@timestamp"
    ],
    "query": {
      "match_all": {}
    }
  }' > "$AFTER_FILE"

export BEFORE_FILE AFTER_FILE TARGET_FILE RUN_ID

python3 - <<'PY'
import json
import os
from pathlib import Path


def sources(path: str) -> list[dict]:
    with open(path) as handle:
        payload = json.load(handle)

    return [
        hit.get("_source", {})
        for hit in payload.get(
            "hits",
            {},
        ).get(
            "hits",
            [],
        )
    ]


before = sources(os.environ["BEFORE_FILE"])
after = sources(os.environ["AFTER_FILE"])

before_ids = {
    str(item.get("alert_id") or "")
    for item in before
    if item.get("alert_id")
}

new_alerts = [
    item
    for item in after
    if item.get("alert_id")
    and str(item.get("alert_id")) not in before_ids
]


def risk(item: dict) -> float:
    try:
        return float(item.get("risk_score") or 0)
    except (TypeError, ValueError):
        return 0.0


new_alerts.sort(
    key=risk,
    reverse=True,
)

target = (
    str(new_alerts[0].get("alert_id") or "")
    if new_alerts
    else ""
)

Path(os.environ["TARGET_FILE"]).write_text(target)

print(
    json.dumps(
        {
            "demo_run_id": os.environ["RUN_ID"],
            "new_alert_count": len(new_alerts),
            "selected_new_alert": target or None,
            "new_alerts": [
                {
                    "alert_id": item.get("alert_id"),
                    "rule": (
                        item.get("rule_name")
                        or item.get("rule_id")
                    ),
                    "severity": item.get("severity"),
                    "risk_score": item.get("risk_score"),
                }
                for item in new_alerts
            ],
        },
        indent=2,
    )
)
PY

echo
echo "== Evidence counts after =="

for index in \
  sec-raw-events-000001 \
  sec-events-000001 \
  sec-alerts-000001 \
  sec-detections-000001 \
  sec-risk-000001 \
  sec-ml-000001 \
  sec-xai-000001 \
  sec-ti-matches-000001 \
  sec-dlq-000001
do
  printf "%-31s " "$index"

  curl -m 10 -fsS \
    "http://localhost:9200/${index}/_count" \
    | python3 -c '
import json
import sys
print(json.load(sys.stdin).get("count", 0))
'
done

TARGET_ALERT_ID="$(cat "$TARGET_FILE")"

if [ "$RUN_AUTOMATION" = "true" ]; then
  echo
  echo "== Governed Ansible policy evaluation =="

  if [ -n "$TARGET_ALERT_ID" ]; then
    TARGET_ALERT_ID="$TARGET_ALERT_ID" \
    MAX_ALERTS_PER_RUN=1 \
      bash scripts/run_ansible_policy_response.sh
  else
    echo "No new alert was produced."
    echo "No Ansible evaluation was required."
  fi
else
  echo
  echo "Automation evaluation disabled for this run."
fi

echo
echo "Incremental Gateway Fleet completed."
echo "demo_run_id=$RUN_ID"
echo "profile=$PROFILE"
