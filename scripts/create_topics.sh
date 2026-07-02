#!/usr/bin/env sh
set -eu

BOOTSTRAP_SERVER="${KAFKA_BOOTSTRAP_SERVER:-kafka:9092}"

rxdr_compose() {
  if [ -n "${RXDR_PROJECT:-}" ]; then
    docker compose -p "$RXDR_PROJECT" "$@"
  else
    docker compose "$@"
  fi
}

TOPICS="
raw.endpoint
normalized.security
enriched.security
alerts.security
ml.findings
dlq.invalid
"

KAFKA_TOPICS_CMD="$(
  rxdr_compose exec -T kafka sh -lc '
    for cmd in \
      kafka-topics.sh \
      /opt/kafka/bin/kafka-topics.sh \
      /opt/bitnami/kafka/bin/kafka-topics.sh \
      /usr/bin/kafka-topics.sh \
      /usr/local/bin/kafka-topics.sh \
      /opt/kafka/bin/kafka-topics \
      /usr/bin/kafka-topics; do
        if command -v "$cmd" >/dev/null 2>&1; then
          command -v "$cmd"
          exit 0
        fi
        if [ -x "$cmd" ]; then
          echo "$cmd"
          exit 0
        fi
    done
    echo "kafka-topics command not found" >&2
    exit 1
  '
)"

echo "Creating Kafka topics on ${BOOTSTRAP_SERVER}"
echo "Kafka topics command: ${KAFKA_TOPICS_CMD}"

for topic in $TOPICS; do
  rxdr_compose exec -T kafka "$KAFKA_TOPICS_CMD" \
    --bootstrap-server "$BOOTSTRAP_SERVER" \
    --create \
    --if-not-exists \
    --topic "$topic" \
    --partitions 1 \
    --replication-factor 1
done

echo "Kafka topics:"
rxdr_compose exec -T kafka "$KAFKA_TOPICS_CMD" \
  --bootstrap-server "$BOOTSTRAP_SERVER" \
  --list | sort
