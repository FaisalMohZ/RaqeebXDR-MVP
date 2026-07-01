# Raqeeb XDR Phase 12 Full Dashboard Roadmap Audit

## Purpose

This report checks the full dashboard roadmap at once, without mutating data. It tells us what exists, what is partial, and what must be implemented next.

## Capability Matrix

| Area | Blueprint/Dashboard Need | Frontend Present | Backend Present | Status | Next Action |
|---|---|---:|---:|---|---|
| Dashboard Shell | Static dashboard served correctly with all main sections | True | True | PASS | Proceed to action validation. |
| Executive Overview | Leadership KPIs from backend | True | True | PASS | Optional aggregator /api/executive/summary later. |
| SOC Workflow | Assign, status, notes, workflow detail | True | True | NEEDS-MUTATION-VALIDATION | Run controlled SOC workflow test. |
| Case and Evidence | Create case, case status, notes, evidence | True | True | NEEDS-MUTATION-VALIDATION | Run controlled case/evidence test. |
| Response Governance | Create, approve, reject, execute simulated response | True | True | NEEDS-MUTATION-VALIDATION | Run controlled response governance test. |
| Compliance and Lifecycle | Evaluate compliance and generate lifecycle snapshot | True | True | NEEDS-MUTATION-VALIDATION | Run controlled compliance/lifecycle test. |
| Threat Intel | Threat intel visibility and TI match evidence | True | True | PASS-PARTIAL | Improve TI evidence display after core mutation validation. |
| ML/XAI Model Visibility | Model card and XAI evidence counts | True | True | PASS-PARTIAL | Add ML findings, feedback, training runs. |
| ML Training and HITL | Submit analyst feedback and run retraining/training simulation | False | False | GAP | Implement /api/ml/summary, /api/ml/findings, /api/ml/feedback, /api/ml/train, /api/ml/training-runs. |
| Detection Tuning Lab | Tune rule locally, test impact, export tuning artifact | True | False | GAP-PARTIAL | Implement local tuning lab API and dashboard panel. |
| Demo Control Reset | Run scenario, store demo_run_id, reset selected demo run | True | True | NEEDS-PATCH | Patch UI to store and send last demo_run_id. |
| Event Lineage and Attack Story | Raw-to-alert-to-case-to-response traceability | True | False | GAP-HONEST-UNAVAILABLE | Implement minimum lineage endpoint. |
| Real Endpoint Onboarding | Linux/Windows collector config and endpoint source health | True | False | GAP | Implement after dashboard core functions, ML/HITL, tuning, and reset. |
| GitHub Clone Readiness | Docs, quickstart, validation, demo guide | True | True | PARTIAL | Complete docs after dashboard behavior is stable. |

## Recommended Fix Order

1. Validate and patch existing working flows: SOC workflow, case/evidence, response governance, compliance/lifecycle.
2. Add ML Training and HITL feedback.
3. Add Detection Tuning Lab with local export.
4. Patch Demo Control reset to use demo_run_id.
5. Add minimum Event Lineage and Attack Story.
6. Add Real Endpoint Onboarding.
7. Complete GitHub clone-and-run documentation.

## Data Quality Finding

OpenSearch still contains records missing data_origin and/or demo_run_id. This means demo/real reset scoping is incomplete for historical data.

## Generated Evidence Files

- dashboard-api-routes.txt
- live-dashboard.html
- frontend-markers.txt
- http-probes.tsv
- opensearch-data-origin-report.txt
- postgres-table-report.txt
- file-inventory.txt