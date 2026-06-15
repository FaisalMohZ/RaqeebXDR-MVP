# Raqeeb XDR

Raqeeb XDR is an open-source-heavy Intelligent Log Management and SOC/XDR Control Plane.

## Current Status

- Blueprint: RAQEEB XDR MASTER BLUEPRINT v3.3
- Architecture status: locked
- Current phase: Phase 0
- Runtime state: no containers, no application code

## Product Intent

Raqeeb XDR demonstrates an evidence-backed SOC/XDR journey:

1. Endpoint or demo telemetry
2. Kafka ingestion
3. Layer 1 intake and normalization
4. Layer 2 enrichment and threat intelligence
5. Layer 3 detection, MITRE mapping, risk, ML, NLP, XAI, lifecycle
6. Layer 4 case, evidence, workflow, SOAR, governance, compliance
7. Dashboard API
8. SOC/XDR dashboard

## Phase 0 Scope

- approved folder structure
- .env.example
- .gitignore
- README
- QUICKSTART
- docs control files
- Makefile
- Git initialization

## Phase 0 Exclusions

- Docker runtime services
- Kafka containers
- OpenSearch containers
- PostgreSQL containers
- MinIO containers
- FastAPI service code
- dashboard implementation code
- pipeline logic
- demo data

## Governance

The blueprint is the single source of truth. Architecture changes require ADR review.
