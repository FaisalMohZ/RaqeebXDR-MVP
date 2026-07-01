# Raqeeb XDR Core Dashboard Mutation Validation Report

Run ID: `RXDR-ALERT-3D59C194`

## HTTP Mutation Results

| Test | HTTP Code | Status | Evidence File |
|---|---:|---|---|
| SOC workflow detail before | 200 | PASS | `soc-workflow-before.json` |
| SOC assign alert | 200 | PASS | `soc-assign.json` |
| SOC set investigating | 200 | PASS | `soc-status.json` |
| SOC add note | 200 | PASS | `soc-note.json` |
| SOC workflow detail after | 200 | PASS | `soc-workflow-after.json` |
| Create case from alert | 200 | PASS | `case-create.json` |
| Case detail before/fallback | 200 | PASS | `case-detail-before.json` |
| Case status update | 200 | PASS | `case-status.json` |
| Case note | 200 | PASS | `case-note.json` |
| Case evidence | 200 | PASS | `case-evidence.json` |
| Case detail after | 200 | PASS | `case-detail-after.json` |
| Response action create | 200 | PASS | `response-action-create.json` |
| Response action approve | 200 | PASS | `response-action-approve.json` |
| Response action execute | 200 | PASS | `response-action-execute.json` |
| Response action after | 200 | PASS | `response-action-after.json` |
| Compliance evaluate | 200 | PASS | `compliance-evaluate.json` |
| Lifecycle snapshot | 200 | PASS | `lifecycle-snapshot.json` |

## Count Movement

| Metric | Before | After |
|---|---:|---:|
| Cases | 3 | 3 |
| Response Actions | 1 | 2 |
| Compliance Evaluations | 2 | 3 |

## Selected IDs

- Alert: `RXDR-ALERT-3D59C194`
- Case: `CASE-67f09f7b25d13efc`
- Response Action: `ACT-20683e7152b28c37`

## Final Status

PASS: core visible dashboard mutation APIs responded successfully.