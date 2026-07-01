# Case Activity V2 Repaired

Timestamp: 20260701T043012Z

Fixed:
- /api/cases/{case_id}/activity no longer fails with "case activity failed: 0".
- Uses confirmed tables only:
  - case_evidence
  - case_evidence_registry
  - soc_lead_return_notes
  - workflow_notes
- Returns note_count, evidence_count, latest_note, latest_evidence, notes, evidence.
- No SOC workflow changes.
