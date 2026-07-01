# Raqeeb XDR Phase 12 Dashboard Functional Lock Matrix

## Backend values expected in dashboard

```json
{
  "api_status": "healthy",
  "alerts": 4,
  "cases": 3,
  "response_playbooks": 4,
  "response_actions": 1,
  "compliance_evaluations": 2,
  "compliance_score": "100",
  "lifecycle_indices": 25,
  "lifecycle_docs": 100,
  "lifecycle_store_bytes": 390775,
  "connector_checks": 5,
  "gitops_status": "ready",
  "tuning_recommendations": 1,
  "suppression_rules": 1,
  "model_card_status": "available",
  "model_name": "raqeeb_isolation_forest"
}
```

## Functional Matrix

| Section | Feature | Frontend Present | Backend Present | Datastore / Evidence | Status | Next Action |
|---|---|---:|---:|---|---|---|
| Demo Control | Show demo status | True | True | endpoint simulator / pipeline status | PASS | Validate browser refresh. |
| Demo Control | Run scenario | True | True | Kafka raw.endpoint through simulator | PASS-NEEDS-MUTATION-TEST | Controlled demo_run_id test later. |
| Demo Control | Reset demo run | True | True | OpenSearch delete_by_query scoped by demo_run_id | NEEDS-PATCH | Frontend must store/send demo_run_id. |
| Executive Overview | Leadership KPIs | True | True | OpenSearch + PostgreSQL via dashboard-api | PASS | Later add /api/executive/summary aggregator. |
| SOC Analyst Queue | Alert queue | True | True | OpenSearch sec-alerts + PostgreSQL workflow | PASS | Validate assign/status/note mutation. |
| SOC Analyst Queue | Assign/status/note | True | True | PostgreSQL workflow tables + audit | PASS-NEEDS-MUTATION-TEST | Run controlled workflow mutation. |
| Investigation Workbench | Lineage | True | False | OpenSearch lineage indices + PostgreSQL workflow | GAP-HONEST-UNAVAILABLE | Implement /api/lineage/alert/{alert_id} later. |
| Case & Evidence | Create/select/note/evidence | True | True | PostgreSQL case state + OpenSearch sec-cases/sec-evidence | PASS-NEEDS-MUTATION-TEST | Run controlled case/evidence mutation. |
| Response Governance | Create/approve/reject/execute | True | True | PostgreSQL response state + OpenSearch sec-actions/sec-approvals/audit | PASS-NEEDS-MUTATION-TEST | Run controlled response governance mutation. |
| Threat Intel & ML/XAI | Model card and counts | True | True | OpenSearch sec-ml/sec-xai + model card | PASS-PARTIAL | Add ML training/HITL endpoints. |
| Threat Intel & ML/XAI | ML Training/HITL | False | False | sec-ml-feedback + MinIO/model artifacts | GAP | Implement ML Training + HITL sprint. |
| Detection Ops | Rule tuning lab | True | False | PostgreSQL tuning_recommendations + generated/rule-tuning | GAP-PARTIAL | Implement local tuning lab. |
| Compliance & Lifecycle | Evaluate/snapshot | True | True | OpenSearch sec-compliance/sec-lifecycle | PASS-NEEDS-MUTATION-TEST | Run controlled compliance/lifecycle mutation. |
| Platform Admin & Detection Ops | GitOps/connectors/source health/tuning/suppression | True | True | configs + PostgreSQL + OpenSearch | PASS | Polish display and add tuning export action. |

## Interpretation

- PASS means visible and API-backed.
- PASS-NEEDS-MUTATION-TEST means route and UI exist but action must be executed safely.
- GAP means implementation is missing.
- GAP-HONEST-UNAVAILABLE means the UI correctly refuses to fake missing backend functionality.
- GAP-PARTIAL means some read-only evidence exists but the action workflow is incomplete.