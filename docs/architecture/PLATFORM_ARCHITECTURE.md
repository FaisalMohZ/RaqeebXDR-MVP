# Raqeeb XDR Platform Architecture

## 1. Architecture objective

Raqeeb XDR is designed as a modular, API-first security analytics and intelligent log-management platform.

The architecture separates:

- telemetry intake;
- event processing;
- analytical decisions;
- analyst workflow;
- response governance;
- evidence storage;
- model governance.

This separation prevents raw logs, analytical records and SOC workflow state from becoming one uncontrolled data model.

## 2. End-to-end data flow

    Endpoint, Network, Cloud, Application or Identity Source
                              |
                              v
                     Collector Gateway
                              |
                +-------------+-------------+
                |                           |
                v                           v
       Raw OpenSearch Record          Kafka raw.endpoint
                                            |
                                            v
                                  Layer 1 Normalization
                                            |
                                  normalized.security
                                            |
                                            v
                            Layer 2 Enrichment and TI
                                            |
                                   enriched.security
                                            |
                    +-----------------------+--------------------+
                    |                       |                    |
                    v                       v                    v
               Detection              ML Scoring          TI Evidence
                    |                       |
                    +-----------+-----------+
                                |
                                v
                          Risk Scoring
                                |
                                v
                               XAI
                                |
                                v
                      Alert Materialization
                                |
                  +-------------+-------------+
                  |                           |
                  v                           v
          OpenSearch Alert            PostgreSQL Workflow
                                              |
                                              v
                                   SOC Investigation
                                              |
                                              v
                                  Case and Evidence
                                              |
                                              v
                                Governed Response
                                              |
                                              v
                         Audit, Feedback and Archive

## 3. Functional zones

### Zone A: Telemetry sources

Supported source categories include:

- endpoint agents;
- local generators;
- scenario runners;
- network devices;
- cloud connectors;
- applications;
- identity systems.

Source metadata must distinguish real, lab, sample and test telemetry.

### Zone B: Ingestion and preservation

The Collector Gateway is a separate optional service.

Its responsibilities are:

- request validation;
- source and payload metadata;
- raw-event identity;
- raw OpenSearch preservation;
- Kafka publication;
- publish-failure recording;
- DLQ routing;
- health visibility.

The gateway does not create SOC workflow records.

### Zone C: Processing and analytics

Layer 1 normalizes telemetry into a canonical event schema.

Layer 2 adds:

- asset context;
- identity context;
- criticality;
- threat-intelligence matches;
- routing metadata.

Layer 3 performs:

- Detection-as-Code evaluation;
- multi-event correlation;
- ML shadow scoring;
- risk scoring;
- explainability;
- alert creation.

### Zone D: SOC workflow

Only materialized alerts enter the analyst workflow.

PostgreSQL stores:

- workflow status;
- queue ownership;
- analyst assignment;
- case linkage;
- lead reviews;
- approval state;
- response governance;
- audit history.

OpenSearch remains the source of analytical and telemetry evidence.

### Zone E: Case, evidence and response

Cases link alerts, notes, evidence and response actions.

Response actions follow policy:

- low-risk collection may execute in simulated mode;
- containment requires explicit approval;
- execution results remain auditable;
- no telemetry generator can declare itself response-eligible.

### Zone F: archive and model governance

MinIO stores:

- compressed log snapshots;
- case bundles;
- governance exports;
- model artifacts;
- model cards;
- manifests and checksums.

Analyst feedback supports controlled offline evaluation. It does not directly retrain or replace the production model.

## 4. Sources of truth

| Domain | Source of truth |
|---|---|
| Transport | Kafka |
| Telemetry and analytics | OpenSearch |
| Workflow and governance | PostgreSQL |
| Objects and archives | MinIO |
| Orchestration | Dashboard API |
| User presentation | Dashboard UI |

## 5. Raw, normalized and alert records

### Raw telemetry

Raw telemetry proves what the platform received.

It should preserve:

- original payload;
- event ID;
- source;
- receive timestamp;
- data origin;
- ingestion state.

### Normalized event

The normalized event provides the structured representation used by analytics.

Typical fields include:

- host;
- user;
- source and destination;
- event dataset;
- action;
- outcome;
- process;
- DNS;
- network;
- file context.

### Alert

An alert is an analytical decision, not a copy of a log.

It may represent:

- one decisive event;
- several correlated events;
- a threshold crossing;
- a detection and risk decision;
- threat-intelligence context;
- ML and XAI evidence.

## 6. Protected workflow boundary

The existing Dashboard API workflow is treated as a protected baseline.

New capabilities should remain additive through:

- separate service containers;
- separate application modules;
- separate route modules;
- minimal router registration;
- dedicated scripts;
- compatibility-preserving interfaces.

Large-scale rewrites of the SOC workflow are not part of routine feature development.

## 7. Deployment model

The current deployment uses Docker Compose for a complete local environment.

The repository also includes foundations for:

- Kubernetes;
- Helm;
- GitOps;
- infrastructure automation;
- Ansible-based response execution.

The local deployment is intentionally single-environment and is not presented as a high-availability production cluster.

## 8. Security model

The architecture follows these principles:

- least privilege;
- explicit trust boundaries;
- API-first integration;
- human approval for destructive response;
- auditable workflow changes;
- model-promotion governance;
- source and data-origin labeling;
- evidence verification before deletion;
- separation of operational and analytical state.

## 9. Scalability direction

Production scaling should independently scale:

- telemetry gateways;
- Kafka partitions;
- normalization consumers;
- enrichment consumers;
- detection workers;
- OpenSearch data tiers;
- PostgreSQL availability;
- MinIO capacity;
- API and frontend replicas.

Scaling should be driven by measured ingestion rate, processing latency, consumer lag and storage-retention requirements.
