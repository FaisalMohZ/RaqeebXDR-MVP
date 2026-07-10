#!/usr/bin/env python3
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "http://localhost:8080"
ACTOR = "soc_lead"


def request(method, path, payload=None, timeout=30):
    data = None
    headers = {"Content-Type": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode()

    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise RuntimeError(f"{method} {path} failed HTTP {e.code}: {body[:600]}")
    except Exception as e:
        raise RuntimeError(f"{method} {path} failed: {e}")


def get(path):
    return request("GET", path)


def post(path, payload):
    return request("POST", path, payload)


def pick_alert():
    # Prefer threat-intel linked alert because it tells the strongest story.
    ti = get("/api/pass4b/threat-intel/impact")
    for row in ti.get("recent_matches", []):
        alert_id = row.get("alert_id")
        if alert_id and alert_id != "not_linked":
            return {
                "alert_id": alert_id,
                "reason": "threat_intel_linked",
                "ioc": row.get("indicator") or "not_reported",
                "rule": row.get("rule_name") or row.get("rule_id") or "not_reported",
                "host": row.get("host"),
                "user": row.get("user"),
            }

    # Fallback: use highest visible SOC workbench alert.
    wb = get("/api/soc/workbench?limit=50")
    alerts = wb.get("alerts", []) or []
    if not alerts:
        raise RuntimeError("No alerts available. Generate demo fleet telemetry first.")

    def risk(a):
        try:
            return int(a.get("risk_score") or 0)
        except Exception:
            return 0

    chosen = sorted(alerts, key=risk, reverse=True)[0]
    return {
        "alert_id": chosen.get("display_id") or chosen.get("alert_id"),
        "reason": "highest_risk_available",
        "ioc": "not_reported",
        "rule": chosen.get("rule_name") or chosen.get("rule") or "not_reported",
        "host": None,
        "user": None,
    }


def create_or_reuse_case(alert_id):
    alert_enc = urllib.parse.quote(alert_id, safe="")
    existing = get(f"/api/cases/by-alert/{alert_enc}")
    case = existing.get("case") or {}
    if case.get("case_id") or case.get("id"):
        return case.get("case_id") or case.get("id"), "existing"

    created = post(f"/api/cases/from-alert/{alert_enc}", {
        "actor": ACTOR,
        "title": "Governed investigation for current alert",
        "priority": "P2",
    })
    case = created.get("case") or {}
    return created.get("case_id") or case.get("case_id") or case.get("id"), "created"


def add_case_context(case_id, alert):
    case_enc = urllib.parse.quote(case_id, safe="")
    ioc = alert.get("ioc") or "not_reported"
    rule = alert.get("rule") or "not_reported"

    post(f"/api/cases/{case_enc}/notes", {
        "actor": ACTOR,
        "note": f"Demo investigation note: selected {alert['alert_id']} using {alert['reason']}; rule={rule}; IOC={ioc}.",
    })

    post(f"/api/cases/{case_enc}/evidence", {
        "actor": ACTOR,
        "title": "Current alert investigation evidence",
        "evidence_type": "investigation",
        "description": f"Alert {alert['alert_id']} selected for governed response cycle. Rule={rule}. IOC={ioc}.",
        "source": "Raqeeb XDR demo cycle",
    })


def create_approve_execute_response(case_id, alert):
    case_enc = urllib.parse.quote(case_id, safe="")
    ioc = alert.get("ioc")
    target = ioc if ioc and ioc != "not_reported" else alert["alert_id"]

    playbook_id = "PBK-BLOCK-IP-SIM" if ioc and ioc != "not_reported" else "PBK-COLLECT-FORENSICS-SIM"

    created = post(f"/api/cases/{case_enc}/response-actions", {
        "actor": ACTOR,
        "playbook_id": playbook_id,
        "reason": "Demo governed response cycle using current platform evidence.",
        "target": target,
    })

    action = created.get("action") or {}
    action_id = action.get("action_id")
    if not action_id:
        raise RuntimeError("Response action did not return action_id")

    action_enc = urllib.parse.quote(action_id, safe="")

    # Only approval-required playbooks need approval, but approving is safe for the demo flow.
    if action.get("approval_status") != "approved":
        try:
            post(f"/api/response/actions/{action_enc}/approve", {
                "actor": ACTOR,
                "decision": "approved",
                "reason": "Approved for simulated response only. No production control is modified.",
            })
        except RuntimeError as e:
            # Some low-risk playbooks may not require explicit approval.
            if "already" not in str(e).lower() and "not required" not in str(e).lower():
                raise

    executed = post(f"/api/response/actions/{action_enc}/execute", {
        "actor": ACTOR,
        "execution_note": "Executed simulated response for demo validation. No production control was modified.",
    })

    return action_id, playbook_id, executed.get("action", {}).get("status")


def refresh_compliance():
    post("/api/lifecycle/snapshot", {"actor": ACTOR})
    return post("/api/compliance/evaluate", {"actor": ACTOR})


def main():
    print("[Raqeeb XDR] Running dynamic governed response cycle")

    health = get("/health")
    print(f"API health: {health.get('status')}")

    alert = pick_alert()
    print(f"Selected alert: {alert['alert_id']} ({alert['reason']})")
    print(f"Rule: {alert.get('rule')}")
    print(f"IOC: {alert.get('ioc')}")

    case_id, case_state = create_or_reuse_case(alert["alert_id"])
    if not case_id:
        raise RuntimeError("Case ID not returned")

    print(f"Case: {case_id} ({case_state})")

    add_case_context(case_id, alert)
    print("Case note/evidence: added")

    action_id, playbook_id, status = create_approve_execute_response(case_id, alert)
    print(f"Response action: {action_id}")
    print(f"Playbook: {playbook_id}")
    print(f"Execution status: {status}")

    compliance = refresh_compliance()
    print(f"Compliance: {compliance.get('status')} score={compliance.get('score')} passed={compliance.get('passed_controls')}/{compliance.get('control_count')}")

    executive = get("/api/pass4b/product/executive-summary")
    kpis = {k.get("id"): k for k in executive.get("kpis", [])}
    print("Executive:")
    for key in ["response", "compliance", "storage", "threat_intel", "ml_governance", "suppressions"]:
        k = kpis.get(key, {})
        print(f"- {k.get('label')}: {k.get('value')} ({k.get('subtext')})")

    print("Done. Refresh the dashboard UI.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)
