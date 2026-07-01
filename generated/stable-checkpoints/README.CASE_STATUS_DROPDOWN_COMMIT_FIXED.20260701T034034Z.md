# Case Status Dropdown Commit Fixed

Timestamp: 20260701T034034Z

Fixed:
- Removed old global side-panel bridge that competed with status dropdown.
- Added authoritative dropdown commit bridge.
- Dropdown selected value persists.
- Set Case Status commits open/closed to /api/cases/{case_id}/status.
- Panel re-renders selected case after commit.
- Closed case moves to Closed Cases through loadCases refresh.
- No backend changes.
- No SOC workflow changes.
