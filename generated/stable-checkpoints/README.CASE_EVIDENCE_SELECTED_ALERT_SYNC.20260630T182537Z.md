# Case & Evidence Selected Alert Sync

Timestamp: 20260630T182537Z

Fixed:
- Case & Evidence now reads selected alert from the same sources used by Investigation Workbench.
- Synced selected alert keys:
  - rxdr.main.selectedAlert
  - rxdr.final.selectedAlert
  - rxdr.case.selectedAlert
  - rxdr.soc.selectedAlert
  - rxdr.buyer.alert
- Case & Evidence refreshes selected-alert panel when opened.
- No backend changes.
- SOC ownership smoke passed.
