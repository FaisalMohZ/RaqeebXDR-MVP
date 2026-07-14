# Getting Started

## Requirements

- Docker Engine
- Docker Compose v2
- Git
- Linux or a compatible Docker host
- 16 GB RAM recommended
- Sufficient free disk space for OpenSearch and MinIO

## Clone

    git clone https://github.com/FaisalMohZ/RaqeebXDR-MVP.git
    cd RaqeebXDR-MVP

## Configure

    cp .env.example .env

Review and replace local credentials before shared deployment.

## Preflight

    bash scripts/preflight.sh

## Start the core platform

    docker compose up -d --build

## Create OpenSearch indices

    bash scripts/create_indices.sh

## Start optional archive and governed-response services

    docker compose       -f docker-compose.yml       -f docker-compose.storage-response.yml       up -d --build

## Verify services

    docker compose ps

    curl -fsS http://localhost:8080/health
    curl -fsS http://localhost:9200/_cluster/health
    curl -fsS http://localhost:8098/health

## Open the interfaces

- Dashboard: `http://localhost:3000`
- Dashboard API: `http://localhost:8080`
- OpenSearch API: `http://localhost:9200`
- MinIO Console: `http://localhost:9001`

## Generate validation telemetry

    PROFILE=showcase_mixed     RUN_AUTOMATION=false     EVENT_COUNT=20     WAIT_SECONDS=45       bash scripts/run_incremental_gateway_fleet.sh

## Validate searchable telemetry

Raw records:

    curl -fsS       http://localhost:9200/sec-raw-events-000001/_count

Normalized records:

    curl -fsS       http://localhost:9200/sec-events-000001/_count

Alerts:

    curl -fsS       http://localhost:9200/sec-alerts-000001/_count

## Runtime-state notice

A fresh clone starts with fresh Docker volumes.

Repository history does not include the runtime data from another Raqeeb installation.

## Stop services without deleting data

    docker compose stop

Do not use volume-removal commands unless a full local reset is intentionally required.
