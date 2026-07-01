# Real Frontend Renderers Cleaned

Timestamp: 20260630T113012Z

Scope:
- UI only.
- No API changes.
- No database changes.
- No SOC workflow backend changes.

Changes:
- Removed injected Case & Evidence overlay cleanup scripts.
- Replaced selected-alert diagnostic renderer with minimal Selected Alert display.
- Case & Evidence now shows only selected alert ID and create-case button before selection.
- Selected case controls are hidden until a real case is selected.
- selectCase renders clean case details, not raw JSON.
- Create Case from Selected Alert resolves L1/L2 owner from selected alert context.
- Investigation Workbench Rule no longer falls back to case title.

Validation:
- /api/cases still explicit_case filtered.
- SOC L1/L2 ownership separation still clean.
