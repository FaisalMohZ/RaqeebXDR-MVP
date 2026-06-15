#!/usr/bin/env sh
set -eu

./scripts/create_topics.sh
./scripts/create_indices.sh

EVENT='{"event_id":"rxdr-l2-valid-0001","demo_run_id":"demo-phase03","data_origin":"demo","correlation_id":"corr-phase03-0001","lineage_id":"lin-phase03-0001","source_type":"endpoint","host_name":"demo-host-01","user_name":"alice","source_ip":"10.10.10.5","event_dataset":"auth","message":"successful login from suspicious source"}'

printf '%s\n' "$EVENT" | docker compose exec -T kafka /opt/kafka/bin/kafka-console-producer.sh --bootstrap-server kafka:9092 --topic raw.endpoint

sleep 12

curl -fsS http://localhost:8082/health | python3 -m json.tool
curl -fsS http://localhost:8083/health | python3 -m json.tool
curl -fsS http://localhost:9200/sec-events-000001/_count?pretty
curl -fsS http://localhost:9200/sec-ti-matches-000001/_count?pretty
