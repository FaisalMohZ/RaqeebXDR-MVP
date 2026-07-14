# Repository Structure

## Authoritative application areas

    apps/
      dashboard-api/       SOC workflow, orchestration and visibility APIs
      dashboard-ui/        Browser-based analyst and platform interface

    services/
      collector-gateway/   Telemetry intake and raw preservation
      layer1-*/            Intake validation and normalization
      layer2-*/            Enrichment and threat intelligence
      layer3-*/            Detection, risk, ML, XAI and archive processing
      layer4-*/            Response automation and governance

    configs/
      detections/          Detection-as-Code rules
      ml/                  Model cards and ML configuration
      policies/            Asset, identity and response policies
      threat-intel/        Threat-intelligence configuration

    scripts/
      Bootstrap, validation, telemetry generation, archive and operations

    ansible/
      Governed response playbooks

    tests/
      Automated validation

## Deployment foundations

    docker-compose.yml
    docker-compose.storage-response.yml
    helm/
    k8s/
    gitops/
    infra/

## Documentation

    docs/
      architecture/
      getting-started/
      project/
      operations/
      history/

## Repository rules

- Application code must not depend on local runtime data.
- `.env` must not be committed.
- Docker volumes must not be committed.
- OpenSearch, PostgreSQL, Kafka and MinIO data must remain outside Git.
- Experimental services must not silently enter the validated deployment.
- New functionality should be modular and testable.
- Historical documents must not override current architecture documents.
- Generated artifacts are not authoritative source code unless explicitly documented.
