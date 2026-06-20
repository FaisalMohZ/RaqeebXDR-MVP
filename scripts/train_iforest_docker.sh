#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

IMAGE_NAME="${IMAGE_NAME:-raqeebxdr-ml-tools:phase05}"
DOCKERFILE="services/layer3-storage-ml-analytics/ml/Dockerfile.tools"

echo "== Raqeeb XDR Phase 5: Docker-contained Isolation Forest training =="

if ! command -v docker >/dev/null 2>&1; then
  echo "FAIL: docker command not found"
  exit 1
fi

OPENSEARCH_CONTAINER="$(docker compose ps -q opensearch)"
if [ -z "$OPENSEARCH_CONTAINER" ]; then
  echo "FAIL: opensearch container is not running"
  exit 1
fi

NETWORK_NAME="$(docker inspect -f '{{range $name, $_ := .NetworkSettings.Networks}}{{println $name}}{{end}}' "$OPENSEARCH_CONTAINER" | head -1)"
if [ -z "$NETWORK_NAME" ]; then
  echo "FAIL: could not resolve Docker network for opensearch"
  exit 1
fi

echo "Docker network: ${NETWORK_NAME}"

echo "== Build ML tools image =="
docker build \
  -f "$DOCKERFILE" \
  -t "$IMAGE_NAME" \
  .

echo "== Validate contamination parser inside container =="
docker run -i --rm \
  --network "$NETWORK_NAME" \
  -e PYTHONPATH=/work/services/layer3-storage-ml-analytics/ml \
  -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$PWD":/work:ro \
  -w /work \
  "$IMAGE_NAME" \
  python - <<'PY'
from train_iforest import parse_contamination

assert parse_contamination("auto") == "auto"
assert parse_contamination("0.1") == 0.1
assert parse_contamination("0.5") == 0.5

for bad in ["0", "0.0", "0.6", "abc"]:
    try:
        parse_contamination(bad)
        raise SystemExit(f"Expected failure for {bad}")
    except ValueError:
        pass

print("PASS: contamination parser")
PY

echo "== Train Isolation Forest inside container =="
docker run --rm \
  --network "$NETWORK_NAME" \
  --user "$(id -u):$(id -g)" \
  -e PYTHONPATH=/work/services/layer3-storage-ml-analytics/ml \
  -e PYTHONDONTWRITEBYTECODE=1 \
  -e OPENSEARCH_URL="${OPENSEARCH_URL:-http://opensearch:9200}" \
  -e ML_TRAINING_INDEX="${ML_TRAINING_INDEX:-sec-events-000001}" \
  -e ML_TRAINING_SIZE="${ML_TRAINING_SIZE:-10000}" \
  -e IFOREST_N_ESTIMATORS="${IFOREST_N_ESTIMATORS:-100}" \
  -e IFOREST_RANDOM_STATE="${IFOREST_RANDOM_STATE:-42}" \
  -e IFOREST_CONTAMINATION="${IFOREST_CONTAMINATION:-auto}" \
  -v "$PWD":/work \
  -w /work \
  "$IMAGE_NAME" \
  python services/layer3-storage-ml-analytics/ml/train_iforest.py
