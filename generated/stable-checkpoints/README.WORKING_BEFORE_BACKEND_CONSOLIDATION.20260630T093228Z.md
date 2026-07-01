# Raqeeb XDR Working Checkpoint Before Backend Consolidation

Timestamp: 20260630T093228Z

Confirmed working:
- SOC L1 no longer sees L2-owned rows.
- SOC L2 no longer sees L1-owned rows.
- SOC Lead retains supervisory visibility.
- L2-submitted approved alerts remain assigned to l2-analyst-01.
- bad_l2_terminal_owner_rows = 0.
- queue_route_count = 1.
- action_route_count = 1.

Known engineering debt:
- dashboard-api main.py is approximately 9502 lines.
- middleware_count = 7.
- Queue response is rewritten by multiple middleware layers.
- SOC action behavior is affected by multiple middleware layers.
- Next phase must consolidate queue/action logic into canonical route-level services.
