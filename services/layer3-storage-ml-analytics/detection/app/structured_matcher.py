from __future__ import annotations

import ipaddress
import threading
import time
from collections import defaultdict, deque
from typing import Any


WINDOW_SECONDS = 600

_lock = threading.Lock()

_auth_failures: dict[
    tuple[str, ...],
    deque[tuple[float, str]],
] = defaultdict(deque)

_dns_activity: dict[
    tuple[str, ...],
    deque[tuple[float, str]],
] = defaultdict(deque)


def nested(
    document: dict[str, Any],
    *path: str,
    default: Any = "",
) -> Any:
    value: Any = document

    for component in path:
        if not isinstance(value, dict):
            return default

        value = value.get(component)

    return default if value is None else value


def prune(
    values: deque[tuple[float, str]],
    current: float,
) -> None:
    while values and current - values[0][0] > WINDOW_SECONDS:
        values.popleft()


def safe_int(value: Any) -> int:
    try:
        return int(float(value or 0))
    except (TypeError, ValueError):
        return 0


def external_ip(value: str) -> bool:
    try:
        return ipaddress.ip_address(value).is_global
    except ValueError:
        return False


def attach_correlated_ids(
    event: dict[str, Any],
    observations: deque[tuple[float, str]],
) -> None:
    event_ids = [
        event_id
        for _, event_id in observations
        if event_id
    ]

    current_event_id = str(
        event.get("event_id") or ""
    ).strip()

    if current_event_id and current_event_id not in event_ids:
        event_ids.append(current_event_id)

    event["_structured_event_ids"] = event_ids


def match_structured_rule(
    rule: dict[str, Any],
    event: dict[str, Any],
) -> tuple[bool, str]:
    scenario = str(
        rule.get("structured_scenario") or ""
    ).lower()

    dataset = str(
        nested(event, "event", "dataset")
    ).lower()

    action = str(
        nested(event, "event", "action")
    ).lower()

    outcome = str(
        nested(event, "event", "outcome")
    ).lower()

    demo_run_id = str(
        event.get("demo_run_id") or "no-run"
    )

    host = str(
        nested(
            event,
            "host",
            "name",
            default="unknown-host",
        )
    )

    user = str(
        nested(
            event,
            "user",
            "name",
            default="unknown-user",
        )
    )

    source_ip = str(
        nested(
            event,
            "source",
            "ip",
            default="unknown-source",
        )
    )

    event_id = str(
        event.get("event_id") or ""
    ).strip()

    current = time.time()

    if scenario == "credential_sequence":
        if (
            dataset not in {"auth", "authentication"}
            or action != "login"
        ):
            return False, "not an authentication login event"

        key = (
            demo_run_id,
            host,
            user,
            source_ip,
        )

        with _lock:
            failures = _auth_failures[key]
            prune(failures, current)

            if outcome == "failure":
                failures.append(
                    (current, event_id)
                )

                return (
                    False,
                    "authentication failure retained "
                    "for correlation",
                )

            if outcome == "success" and len(failures) >= 3:
                count = len(failures)

                attach_correlated_ids(
                    event,
                    failures,
                )

                failures.clear()

                return (
                    True,
                    "successful login followed "
                    f"{count} correlated failures",
                )

        return (
            False,
            "credential sequence threshold not reached",
        )

    if scenario == "encoded_powershell":
        if dataset != "process":
            return False, "not a process event"

        process_name = str(
            nested(
                event,
                "process",
                "name",
            )
        ).lower()

        command_line = str(
            nested(
                event,
                "process",
                "command_line",
            )
        ).lower()

        powershell = (
            "powershell" in process_name
            or "powershell" in command_line
        )

        encoded = any(
            marker in command_line
            for marker in (
                "-encodedcommand",
                "encodedcommand",
                " -enc ",
            )
        )

        if powershell and encoded:
            event["_structured_event_ids"] = [
                event_id
            ]

            return (
                True,
                "encoded PowerShell command line observed",
            )

        return (
            False,
            "PowerShell encoded-command condition not met",
        )

    if scenario == "dns_beacon_sequence":
        if dataset != "dns":
            return False, "not a DNS event"

        domain = str(
            nested(
                event,
                "dns",
                "question",
                "name",
            )
        ).lower()

        if not domain:
            return False, "DNS question name unavailable"

        key = (
            demo_run_id,
            host,
            source_ip,
            domain,
        )

        with _lock:
            observations = _dns_activity[key]
            observations.append(
                (current, event_id)
            )

            prune(observations, current)

            if len(observations) >= 3:
                count = len(observations)

                attach_correlated_ids(
                    event,
                    observations,
                )

                observations.clear()

                return (
                    True,
                    f"{count} repeated DNS queries correlated",
                )

        return (
            False,
            "DNS sequence threshold not reached",
        )

    if scenario == "large_external_transfer":
        if dataset != "network":
            return False, "not a network event"

        network_bytes = safe_int(
            nested(
                event,
                "network",
                "bytes",
                default=0,
            )
        )

        destination_ip = str(
            nested(
                event,
                "destination",
                "ip",
            )
        )

        if (
            network_bytes >= 25_000_000
            and external_ip(destination_ip)
        ):
            event["_structured_event_ids"] = [
                event_id
            ]

            return (
                True,
                "large outbound transfer to an "
                "external destination",
            )

        return (
            False,
            "large external-transfer condition not met",
        )

    return False, "unknown structured scenario"
