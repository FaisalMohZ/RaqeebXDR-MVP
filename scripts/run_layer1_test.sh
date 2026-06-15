#!/usr/bin/env sh
set -eu

./scripts/create_topics.sh
./scripts/create_indices.sh

VALID='{"event_id":"rxdr-l1-valid-0001","demo_run_id":"demo-phase02","data_origin":"demo","correlation_id":"corr-phase02-0001","lineage_id":"lin-phase02-0001","source_type":"endpoint","host_name":"demo-host-01","user_name":"alice","source_ip":"10.10.10.5","event_dataset":"auth","message":"successful login"}'
INVALID='{"event_id":"rxdr-l1-invalid-0001","message":"missing required fields"}'

printf '%s\n%s\n' "$VALID" "$INVALID" | docker compose exec -T kafka /opt/kafka/bin/kafka-console-producer.sh --bootstrap-server kafka:9092 --topic raw.endpoint

sleep 8

curl -fsS http://localhost:8081/health | python3 -m json.tool
curl -fsS http://localhost:9200/sec-dlq-000001/_count?pretty
