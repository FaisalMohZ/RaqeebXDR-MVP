# Current Implementation Status

## Operational capabilities

The current repository includes:

- Docker Compose deployment;
- Dashboard UI and Dashboard API;
- Collector Gateway;
- Kafka transport;
- raw OpenSearch preservation;
- event normalization;
- enrichment and threat intelligence;
- structured behavioral detection;
- risk scoring;
- ML shadow scoring;
- XAI evidence;
- SOC L1, L2 and Lead workflow;
- cases, notes and evidence metadata;
- approval-gated response governance;
- simulated Ansible response;
- MinIO archive services;
- telemetry and archive explorer;
- ML-feedback governance;
- detection and suppression review evidence.

## Validated event lifecycle

The validated workflow demonstrates:

    20 endpoint events
      -> raw preservation
      -> normalization
      -> routine and suspicious activity separation
      -> four behavior-driven alerts
      -> risk, ML and XAI context
      -> case creation
      -> simulated forensic collection
      -> containment pending approval
      -> archive evidence

## Safety state

- Containment is simulated.
- Production model promotion is not automatic.
- Analyst feedback is stored for offline evaluation.
- Suppression candidates require review.
- The optional experimental pre-alert service is not part of the validated deployment.
- Existing SOC workflow behavior remains the protected baseline.

## Repository state

The public repository preserves the complete development history while presenting current architecture and deployment documents through the `main` branch.
