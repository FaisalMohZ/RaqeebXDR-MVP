#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

TOPICS=(
  raw.endpoint
  normalized.security
  enriched.security
  alerts.security
  dlq.invalid
  ml.findings
)

echo "Waiting for Kafka..."

READY=false

for ATTEMPT in $(seq 1 30); do
  if docker compose exec -T kafka \
    /opt/kafka/bin/kafka-topics.sh \
    --bootstrap-server kafka:9092 \
    --list \
    >/dev/null 2>&1
  then
    READY=true
    break
  fi

  echo "Kafka not ready: attempt ${ATTEMPT}/30"
  sleep 2
done

if [ "$READY" != "true" ]; then
  echo "ERROR: Kafka did not become ready."
  exit 1
fi

for TOPIC in "${TOPICS[@]}"; do
  echo "Ensuring topic: ${TOPIC}"

  docker compose exec -T kafka \
    /opt/kafka/bin/kafka-topics.sh \
    --bootstrap-server kafka:9092 \
    --create \
    --if-not-exists \
    --topic "$TOPIC" \
    --partitions 1 \
    --replication-factor 1
done

echo
echo "Configured Kafka topics:"

docker compose exec -T kafka \
  /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server kafka:9092 \
  --list \
  | sort
