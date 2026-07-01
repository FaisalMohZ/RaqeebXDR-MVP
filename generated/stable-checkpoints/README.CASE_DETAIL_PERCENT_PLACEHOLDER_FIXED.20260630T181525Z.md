# Case Detail Percent Placeholder Fixed

Timestamp: 20260630T181525Z

Fixed:
- Replaced SQL LIKE 'l2-%' with LIKE 'l2-%%' to avoid psycopg placeholder parsing failure.
- /api/cases/{case_id} should now return case detail instead of HTTP 500.
- No SOC workflow queue/action/lead approval logic changed.
