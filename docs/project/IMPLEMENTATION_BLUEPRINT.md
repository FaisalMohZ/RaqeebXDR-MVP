# Raqeeb XDR Implementation Blueprint

## Product contract

Raqeeb XDR must operate as a genuine telemetry-to-response platform:

    Source
      -> raw preservation
      -> normalization
      -> enrichment
      -> threat intelligence
      -> detection and correlation
      -> ML and risk
      -> XAI
      -> alert
      -> SOC workflow
      -> case and evidence
      -> governed response
      -> audit, feedback and archive

It must not behave as a static dashboard populated with manually invented alerts.

## Core platform rules

1. Raw telemetry does not directly enter the SOC queue.
2. All analytical decisions are created by platform services.
3. The telemetry generator does not provide risk or response conclusions.
4. OpenSearch stores searchable telemetry and analytical evidence.
5. PostgreSQL stores workflow and governance state.
6. MinIO stores archive objects and larger evidence artifacts.
7. The frontend renders backend-provided state.
8. Destructive response requires explicit approval.
9. False-positive feedback does not directly create permanent suppression.
10. Model promotion requires controlled evaluation.

## Functional domains

### Telemetry

- endpoint, application, identity, network and cloud sources;
- source registration;
- data-origin labeling;
- ingestion batches;
- raw preservation;
- DLQ and publish-failure handling.

### Processing

- schema validation;
- canonical normalization;
- enrichment;
- threat-intelligence correlation;
- lineage preservation.

### Analytics

- Detection-as-Code;
- threshold and sequence correlation;
- risk scoring;
- anomaly scoring;
- explainability;
- alert deduplication.

### SOC operations

- role-aware queues;
- selected-alert context;
- timeline and lineage;
- analyst assignments;
- lead review;
- case and evidence;
- closure dispositions.

### Response governance

- case-scoped actions;
- playbook policy;
- approval state;
- simulated execution;
- execution audit;
- human-in-the-loop containment.

### Data lifecycle

- OpenSearch hot searchable tier;
- MinIO archive tier;
- compressed objects;
- manifests;
- checksums;
- archive verification;
- controlled deletion and restore.

### ML governance

- model cards;
- versioned artifacts;
- feature snapshots;
- approved analyst feedback;
- offline evaluation;
- promotion gates;
- drift and quality monitoring.

## Engineering constraints

- Additive implementation is preferred over broad rewrites.
- Existing workflows remain compatible.
- New services should have clear ownership and health endpoints.
- API contracts must be testable.
- Frontend state must not become authoritative.
- Reset and validation scripts must be explicit and safe.
- Production claims must match implemented evidence.

## Release validation

A release is credible when it proves:

- raw telemetry received;
- normalized event created;
- meaningful detection produced;
- risk and XAI context available;
- alert visible in the correct SOC queue;
- case and evidence linkage working;
- response approval state working;
- audit records present;
- archive object verified;
- fresh clone can build and run.

## Public repository boundary

The public repository contains:

- source code;
- configuration;
- infrastructure definitions;
- scripts;
- tests;
- documentation;
- example environment configuration.

It does not contain:

- production credentials;
- Docker volumes;
- current OpenSearch indices;
- PostgreSQL runtime state;
- Kafka messages;
- MinIO archive contents;
- private evidence.

## Forward engineering priorities

- optional OpenSearch Dashboards engineering interface;
- archive watermark and incremental scheduling;
- archive restore and replay;
- approved feedback dataset export;
- stronger automated test coverage;
- TLS and secrets management;
- RBAC and multi-tenancy;
- high availability;
- controlled production model promotion;
- performance and capacity testing.
