# Raqeeb XDR Locked Checkpoint With Case API Repaired

Timestamp: 20260630T104017Z

Status: PASS

Repaired:
- /api/cases no longer returns placeholder column-name values.
- /api/cases/{case_id} works with real case IDs.
- /api/cases/from-alert/{alert_id} creates explicit Case & Evidence cases.
- created_at/updated_at serialization handles datetime and string values safely.

Preserved:
- SOC L1/L2 ownership separation.
- SOC Lead supervisory visibility.
- Queue latest timestamp sorting.
- Explicit-case boundary.
- Workflow-only rows are not attached as Case & Evidence cases.
