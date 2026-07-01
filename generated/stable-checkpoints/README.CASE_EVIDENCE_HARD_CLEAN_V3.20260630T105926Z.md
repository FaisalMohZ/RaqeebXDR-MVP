# Case & Evidence Hard Clean V3

Timestamp: 20260630T105926Z

Scope:
- UI-only.
- No API route changes.
- No DB changes.
- No SOC workflow backend changes.

Behavior:
- Hides old selected-alert diagnostic table.
- Hides old duplicate create-case button.
- Shows clean selected-alert create panel only.
- Hides selected-case controls when no case is selected.
- Creates explicit cases with owner resolved from selected alert context.
- Removes visible [object Object] text from Case/Evidence and workbench screens.
