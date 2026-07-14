# Contributing to Raqeeb XDR

## Contribution principles

- Preserve existing SOC workflow behavior.
- Keep new functionality modular.
- Do not place unrelated logic in the large Dashboard API workflow file.
- Use dedicated services, modules, routes and scripts.
- Include validation evidence.
- Do not commit credentials or runtime data.
- Keep analytical decisions in backend services.
- Keep the frontend non-authoritative.
- Use simulated response during development.
- Document security and operational impact.

## Before submitting changes

Run the relevant checks:

    git diff --check
    docker compose config --quiet
    bash scripts/preflight.sh

Validate affected Python and shell files before committing.

## Pull request expectations

A pull request should explain:

- the problem being solved;
- affected services;
- API or schema changes;
- test evidence;
- backward-compatibility impact;
- security impact;
- rollback approach.
