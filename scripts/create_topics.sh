#!/usr/bin/env sh
set -eu

KAFKA_BIN="/opt/kafka/bin/kafka-topics.sh"
BOOTSTRAP="kafka:9092"

for topic in raw.endpoint normalized.security enriched.security alerts.security dlq.invalid
do
  docker compose exec -T kafka "$KAFKA_BIN" --bootstrap-server "$BOOTSTRAP" --create --if-not-exists --topic "$topic" --partitions 1 --replication-factor 1
done

docker compose exec -T kafka "$KAFKA_BIN" --bootstrap-server "$BOOTSTRAP" --list
