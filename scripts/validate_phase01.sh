#!/usr/bin/env sh
set -eu

docker compose config >/dev/null
docker compose up -d

./scripts/create_indices.sh

docker compose ps

curl -fsS http://localhost:8080/health | python3 -m json.tool
curl -fsS http://localhost:8080/api/health/services | python3 -m json.tool
curl -fsS http://localhost:9200 >/dev/null
curl -fsS http://localhost:3000 | head -20

docker compose exec -T postgres psql -U raqeeb -d raqeebxdr -c "\\dt"
docker compose exec -T kafka kafka-topics.sh --bootstrap-server kafka:9092 --list

curl -fsS http://localhost:9200/_index_template/raqeeb-sec-template | python3 -m json.tool >/dev/null
curl -fsS "http://localhost:9200/_cat/indices/sec-*?v"
