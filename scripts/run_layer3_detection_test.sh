#!/usr/bin/env sh
set -eu

./scripts/create_topics.sh
./scripts/create_indices.sh

EVENT_ID="rxdr-l3-bruteforce-$(date +%s)"
EVENT="{\"event_id\":\"$EVENT_ID\",\"demo_run_id\":\"demo-phase04\",\"data_origin\":\"demo\",\"correlation_id\":\"corr-phase04-$EVENT_ID\",\"lineage_id\":\"lin-phase04-$EVENT_ID\",\"source_type\":\"endpoint\",\"host_name\":\"demo-host-01\",\"user_name\":\"alice\",\"source_ip\":\"10.10.10.5\",\"event_dataset\":\"auth\",\"message\":\"brute force success after failed login count 8\"}"

printf '%s\n' "$EVENT" | docker compose exec -T kafka /opt/kafka/bin/kafka-console-producer.sh --bootstrap-server kafka:9092 --topic raw.endpoint

sleep 18

curl -fsS http://localhost:8084/health | python3 -m json.tool
curl -fsS http://localhost:8084/coverage | python3 -m json.tool
curl -fsS http://localhost:8085/health | python3 -m json.tool
curl -fsS http://localhost:9200/sec-alerts-000001/_count?pretty
curl -fsS http://localhost:9200/sec-detections-000001/_count?pretty
curl -fsS http://localhost:9200/sec-risk-000001/_count?pretty
curl -fsS 'http://localhost:9200/sec-alerts-000001/_search?size=3&sort=@timestamp:desc' | grep -E 'T1110|RXDR-RULE-0001|RXDR-ALERT' || true
curl -fsS 'http://localhost:9200/sec-risk-000001/_search?size=3&sort=@timestamp:desc' | grep -E 'risk_score|components|threat_intel_confidence' || true
