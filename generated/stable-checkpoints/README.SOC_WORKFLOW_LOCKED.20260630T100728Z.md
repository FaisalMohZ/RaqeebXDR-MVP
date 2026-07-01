# Raqeeb XDR SOC Workflow Locked Checkpoint

Timestamp: 20260630T100728Z

Regression status: PASS

Locked behavior:
- SOC L1 does not see L2-owned rows.
- SOC L2 does not see L1-owned rows.
- SOC Lead retains supervisory visibility.
- L2-approved terminal alerts remain assigned to L2.
- Case & Evidence shows only explicit cases.
- Workflow-only submitted alerts are not attached as cases.
- /api/cases returns explicit_case=true only.
- SOC queues are sorted by latest_event_at / latest timestamp descending.
- SOC Lead closed/archive refresh fix is present.

Static state:
api_lines=9853
ui_lines=4742
middleware_count=7
queue_route_count=1
action_route_count=1
case_list_route_count=1
case_create_route_count=1
