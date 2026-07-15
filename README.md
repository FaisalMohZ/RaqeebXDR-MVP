# Raqeeb XDR

**Open-source intelligent log management, security analytics and governed XDR workflow.**

Raqeeb XDR demonstrates a complete security-event lifecycle: telemetry collection, raw preservation, normalization, enrichment, threat-intelligence correlation, detection, risk scoring, ML-assisted analysis, explainability, SOC investigation, case management, governed response and evidence archival.

The repository contains a working enterprise-style security engineering reference implementation designed for local deployment, technical evaluation and continued development.

## Platform flow

    Telemetry Sources
          |
          v
    Collector Gateway
          |
          +--> Raw preservation in OpenSearch
          |
          v
    Kafka streaming backbone
          |
          v
    Normalization
          |
          v
    Enrichment and Threat Intelligence
          |
          v
    Detection and Behavioral Correlation
          |
          +--> ML shadow scoring
          +--> Risk scoring
          +--> XAI
          |
          v
    Alert Materialization
          |
          v
    SOC Workflow and Investigation
          |
          v
    Case, Evidence and Governed Response
          |
          v
    Audit, Feedback and MinIO Archive

## What the platform demonstrates

- Optional Collector Gateway for API-first telemetry intake.
- Preservation of source telemetry before downstream processing.
- Kafka-backed event transport.
- Canonical normalization of endpoint security events.
- Asset and identity enrichment.
- Threat-intelligence matching.
- Detection-as-Code and multi-event behavioral correlation.
- Risk-based alert prioritization.
- IsolationForest shadow scoring with model governance.
- Explainable risk and ML context.
- Role-aware SOC L1, SOC L2 and SOC Lead workflows.
- Case creation, analyst notes and evidence registration.
- Approval-gated response automation.
- Simulated forensic collection and containment.
- OpenSearch hot searchable storage.
- MinIO archive, case-bundle and model-artifact storage.
- Analyst feedback without uncontrolled online retraining.
- Searchable raw and normalized telemetry correlated through event, correlation and run identifiers.

## Sources of truth

| Component | Authoritative responsibility |
|---|---|
| Kafka | Transient event transport between processing layers |
| OpenSearch | Raw telemetry, normalized events, detections, alerts, risk, ML, XAI and threat-intelligence evidence |
| PostgreSQL | SOC workflow, cases, notes, reviews, approvals and response governance |
| MinIO | Compressed archives, case bundles, governance exports and model artifacts |
| Dashboard API | Orchestration and joined operational context |
| Dashboard UI | Presentation and analyst interaction only |

The frontend does not independently invent workflow status, ownership, alert severity or response authorization.

## Quick start

Requirements:

- Docker Engine
- Docker Compose v2
- Git
- Linux or a compatible Docker environment
- 24 GB RAM recommended for the complete local stack
- 16 GB may work with reduced services or tighter resource limits
- At least 40 GB of available storage recommended for evaluation

Clone and prepare:

    git clone https://github.com/FaisalMohZ/RaqeebXDR-MVP.git
    cd RaqeebXDR-MVP
    cp .env.example .env

Start the core platform:

    docker compose up -d --build

    until curl -fsS http://localhost:9200/_cluster/health >/dev/null; do
      echo "Waiting for OpenSearch..."
      sleep 5
    done

    bash scripts/create_indices.sh
    bash scripts/create_kafka_topics.sh
    docker compose ps

Start the optional archive and response services:

    docker compose       -f docker-compose.yml       -f docker-compose.storage-response.yml       up -d --build

Validate the API:

    curl -fsS http://localhost:8080/health
    curl -fsS http://localhost:9200/_cluster/health
    curl -fsS http://localhost:8098/health

See the complete guide in
[Getting Started](docs/getting-started/QUICKSTART.md).

## Main interfaces

| Interface | Default address | Purpose |
|---|---|---|
| Raqeeb dashboard | `http://localhost:3000` | SOC operations and platform visibility |
| Dashboard API | `http://localhost:8080` | Workflow and platform APIs |
| Collector Gateway | `http://localhost:8098` | Telemetry intake |
| OpenSearch API | `http://localhost:9200` | Searchable security data |
| MinIO Console | `http://localhost:9001` | Archive and artifact visibility |

When hosted on another machine, replace `localhost` with the server IP or DNS name, such as `http://10.10.0.63:3000`.


## Optional OpenSearch Dashboards

OpenSearch Dashboards provides an engineering-level interface over the same
OpenSearch cluster used by Raqeeb. It does not copy or synchronize the data.

Start it with:

    docker compose \
      -f docker-compose.yml \
      -f docker-compose.opensearch-dashboards.yml \
      up -d opensearch-dashboards

Open:

    http://localhost:5601

Create these index patterns in Dashboards Management:

- `sec-raw-events-*`
- `sec-events-*`
- `sec-alerts-*`

Use `@timestamp` as the time field.

The index patterns are OpenSearch runtime saved objects and are not stored in
the Git repository.

## Run the validated security scenario

The current validation fleet sends routine and suspicious endpoint activity through the same ingestion and analytical pipeline:

    PROFILE=showcase_mixed     RUN_AUTOMATION=false     EVENT_COUNT=20     WAIT_SECONDS=45       bash scripts/run_incremental_gateway_fleet.sh

The source generator supplies telemetry only. It does not supply the final risk score, anomaly conclusion, alert severity or response eligibility.

The platform determines those outcomes.


## Evidence and artifact archival

Archive current raw and normalized OpenSearch data:

    bash scripts/run_storage_archive.sh

Archive closed investigation cases:

    bash scripts/run_closed_case_archive.sh

Archive the versioned ML model and model card:

    bash scripts/run_ml_artifact_archive.sh

Create a governance and lifecycle snapshot:

    bash scripts/run_governance_archive.sh

Inspect all configured archive buckets:

    bash scripts/show_all_archive_storage.sh

Archive operations are currently operator-triggered asynchronous lifecycle
jobs. Continuous incremental archival and durable watermark scheduling are not
claimed by this release.

## Repository map

| Path | Responsibility |
|---|---|
| `apps/dashboard-api` | SOC workflow and platform visibility API |
| `apps/dashboard-ui` | Browser-based SOC interface |
| `services/collector-gateway` | Optional telemetry intake and raw preservation |
| `services/layer1-*` | Intake validation and normalization |
| `services/layer2-*` | Enrichment and threat intelligence |
| `services/layer3-*` | Detection, risk, ML, XAI and archive processing |
| `services/layer4-*` | Governed response automation |
| `configs/detections` | Detection-as-Code rules |
| `configs/ml` | ML model cards and governance configuration |
| `configs/policies` | Asset, identity and response policies |
| `scripts` | Bootstrap, validation, scenario and operational tooling |
| `ansible` | Response playbooks |
| `tests` | Automated validation |
| `docs` | Architecture, operations and project documentation |
| `helm`, `k8s`, `gitops` | Cloud-native deployment foundations |

## Documentation

- [Documentation Index](docs/README.md)
- [Platform Architecture](docs/architecture/PLATFORM_ARCHITECTURE.md)
- [Repository Structure](docs/architecture/REPOSITORY_STRUCTURE.md)
- [Implementation Blueprint](docs/project/IMPLEMENTATION_BLUEPRINT.md)
- [Current Implementation Status](docs/project/CURRENT_IMPLEMENTATION_STATUS.md)
- [Known Limitations](docs/project/KNOWN_LIMITATIONS.md)
- [Getting Started](docs/getting-started/QUICKSTART.md)
- [Security Policy](SECURITY.md)
- [Contribution Guide](CONTRIBUTING.md)

## Architectural principles

1. Raw telemetry does not directly enter the SOC queue.
2. Only materialized, meaningful alerts create analyst work.
3. PostgreSQL owns workflow and governance state.
4. OpenSearch owns searchable telemetry and analytical evidence.
5. Response execution is policy-controlled and auditable.
6. Analyst feedback does not silently change the production model.
7. New platform capabilities remain modular and additive.
8. Evidence must be verifiable before hot-tier deletion.
9. Simulation and real telemetry must remain distinguishable.
10. Public source code does not include local runtime data.

## Runtime-data boundary

Git contains source code, configurations, scripts and documentation.

A repository clone does not contain:

- OpenSearch documents;
- PostgreSQL workflow records;
- Kafka messages;
- MinIO objects;
- Docker volumes;
- the current server's alerts, cases or archives.

A fresh deployment generates its own runtime state.

## Security notice

The default local configuration is intended for isolated development and evaluation.

Before shared or production deployment:

- replace all default credentials;
- enable authentication and authorization;
- configure TLS or mTLS;
- restrict service ports;
- use a secrets manager;
- configure backups and restore testing;
- deploy high-availability data services;
- implement retention and legal-hold policies.

See [SECURITY.md](SECURITY.md).

## Current maturity

Raqeeb XDR is a working security-engineering MVP. It demonstrates the complete control flow and governance model, but it is not presented as a production-certified, autonomous or multi-tenant commercial XDR platform.

Known gaps are documented openly in
[Known Limitations](docs/project/KNOWN_LIMITATIONS.md).
