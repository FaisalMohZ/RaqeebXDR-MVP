# Raqeeb XDR Frontend Contract Validation

## Endpoint String Checks

| Status | Marker |
|---|---|
| PASS | `/api/demo/status` |
| PASS | `/api/demo/run-scenario` |
| PASS | `/api/demo/run-full` |
| PASS | `/api/demo/reset` |
| PASS | `/api/soc/workbench` |
| PASS | `/api/workflow/alerts/` |
| FAIL | `/assign` |
| PASS | `/status` |
| PASS | `/notes` |
| PASS | `/api/cases/from-alert/` |
| PASS | `/api/cases` |
| PASS | `/evidence` |
| PASS | `/api/response/playbooks` |
| PASS | `/api/response/actions` |
| FAIL | `/approve` |
| FAIL | `/reject` |
| FAIL | `/execute` |
| PASS | `/api/compliance/evaluate` |
| PASS | `/api/lifecycle/snapshot` |
| PASS | `/api/ml/model-card` |
| PASS | `/api/tuning/recommendations` |
| PASS | `/api/suppressions/rules` |
| PASS | `/api/gitops/status` |
| PASS | `/api/connectors/health` |
| PASS | `/api/source-health/summary` |

## Button Marker Checks

| Status | Marker |
|---|---|
| PASS | `Run Brute Force` |
| PASS | `Run Data Staging` |
| PASS | `Run Full Demo` |
| PASS | `Reset Demo Data` |
| PASS | `Assign to Current Analyst` |
| PASS | `Set Investigating` |
| PASS | `Add Note` |
| PASS | `Create Case` |
| PASS | `Add Evidence` |
| PASS | `Approve` |
| PASS | `Reject` |
| PASS | `Execute` |
| PASS | `Run Compliance Evaluation` |
| PASS | `Generate Lifecycle Snapshot` |

## Known Missing Blueprint Markers

| Status | Marker |
|---|---|
| MISSING | `Train ML` |
| MISSING | `HITL` |
| MISSING | `/api/ml/train` |
| MISSING | `/api/ml/feedback` |
| MISSING | `/api/ml/training-runs` |
| MISSING | `/api/detection/rules` |
| MISSING | `/api/tuning/exports` |
| PRESENT | `/api/lineage/alert` |
| MISSING | `/api/endpoints` |
| MISSING | `/api/telemetry/sources` |

## Final Status

FAIL: one or more frontend contract markers are missing from the live dashboard.

## Important Note

This confirms static frontend wiring presence. Browser click testing is still required to confirm runtime JavaScript behavior and refresh behavior.