# Selected Case Persistence Fixed

Timestamp: 20260701T033209Z

Fixed:
- Selected case persists across clicks outside the side panel.
- Selected case persists when using status dropdown.
- loadCases hydrates selected case from state/window/localStorage.
- loadCases does not clear panel when a selected case exists.
- Status update re-selects the same case after reload.
- No backend changes.
- No SOC workflow changes.
