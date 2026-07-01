# Raqeeb XDR Stable Checkpoint

Timestamp: 20260630T092152Z

Confirmed:
- L2-approved closed alerts remain assigned to l2-analyst-01.
- SOC L1 queue no longer returns L2-owned rows.
- SOC L2 queue no longer returns L1-owned rows.
- SOC Lead keeps supervisory visibility.
- bad_l2_terminal_owner_rows = 0.
- API route count:
  - /api/soc/role-workflow/queue = 1
  - /api/soc/role-workflow/alerts/{alert_id}/action = 1
- Remaining technical debt:
  - dashboard-api main.py is large.
  - middleware_count = 7.
  - queue response is still affected by multiple historical middleware layers.
