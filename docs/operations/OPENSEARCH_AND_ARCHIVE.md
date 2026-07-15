# OpenSearch Dashboards and Archive Operations

## OpenSearch Dashboards

Start the optional engineering interface:

    docker compose \
      -f docker-compose.yml \
      -f docker-compose.opensearch-dashboards.yml \
      up -d opensearch-dashboards

Open `http://localhost:5601`.

Create index patterns for:

- `sec-raw-events-*`
- `sec-events-*`
- `sec-alerts-*`

Select `@timestamp` as the time field.

The Discover time range controls visible results. A view showing fewer records
than `_count` normally means documents exist outside the selected time window.

## Kafka bootstrap

Create the required topics deterministically:

    bash scripts/create_kafka_topics.sh

The script is idempotent and may be run again safely.

## Archive operations

    bash scripts/run_storage_archive.sh
    bash scripts/run_closed_case_archive.sh
    bash scripts/run_ml_artifact_archive.sh
    bash scripts/run_governance_archive.sh
    bash scripts/show_all_archive_storage.sh

These jobs are currently operator-triggered. Log archival is a verified
snapshot capability, not yet a continuous incremental scheduler.
