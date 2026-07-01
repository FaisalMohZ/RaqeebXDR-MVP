# Case & Evidence UI Clean Mode

Timestamp: 20260630T104656Z

Scope:
- UI-only repair.
- No backend API modifications.
- No database modifications.
- No SOC workflow logic changes.

Behavior:
- Case & Evidence no longer shows selected-alert workflow diagnostic table.
- Page shows clean "Create Case from Selected Alert" action.
- Case detail appears after explicit case creation/selection.
- Broken placeholder case_id localStorage selections are cleared.
