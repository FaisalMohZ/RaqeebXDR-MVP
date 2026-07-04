#!/usr/bin/env bash
set -euo pipefail

OS_URL="${OS_URL:-http://localhost:9200}"

echo "============================================================"
echo "Raqeeb XDR Demo State Reset"
echo "============================================================"
echo "This clears demo telemetry, alerts, workflow, cases, reviews,"
echo "evidence metadata, governance records, and Pass 4B demo data."
echo
echo "It does NOT delete OpenSearch indices."
echo "It does NOT change source code."
echo "It does NOT change SOC workflow logic."
echo "============================================================"
echo

read -r -p "Type RESET to continue: " confirm
if [ "$confirm" != "RESET" ]; then
  echo "Aborted."
  exit 1
fi

echo
echo "[1/4] OpenSearch counts before reset"
curl -s "$OS_URL/_cat/indices/sec-*?v&s=index" || true
echo

INDICES=(
  "sec-actions-000001"
  "sec-alerts-000001"
  "sec-approvals-000001"
  "sec-audit-000001"
  "sec-cases-000001"
  "sec-compliance-000001"
  "sec-detections-000001"
  "sec-dlq-000001"
  "sec-events-000001"
  "sec-evidence-000001"
  "sec-governance-000001"
  "sec-lifecycle-000001"
  "sec-ml-000001"
  "sec-ml-feedback-000001"
  "sec-nlp-000001"
  "sec-raw-events-000001"
  "sec-reports-000001"
  "sec-risk-000001"
  "sec-source-health-000001"
  "sec-suppressed-000001"
  "sec-suppressions-000001"
  "sec-ti-matches-000001"
  "sec-workflow-000001"
  "sec-xai-000001"
)

echo
echo "[2/4] Clearing OpenSearch demo documents"
for idx in "${INDICES[@]}"; do
  status="$(curl -s -o /dev/null -w "%{http_code}" "$OS_URL/$idx")"
  if [ "$status" = "200" ]; then
    echo "Clearing $idx"
    curl -s -X POST "$OS_URL/$idx/_delete_by_query?conflicts=proceed&refresh=true" \
      -H 'Content-Type: application/json' \
      -d '{"query":{"match_all":{}}}' >/dev/null
  else
    echo "Skipping missing index $idx"
  fi
done

echo
echo "[3/4] Clearing PostgreSQL workflow/demo tables if present"
docker compose exec -T postgres sh -lc '
psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<SQL
DO \$\$
DECLARE
  tbl text;
BEGIN
  FOREACH tbl IN ARRAY ARRAY[
    '\''alert_workflow_state'\'',
    '\''alert_assignments'\'',
    '\''workflow_notes'\'',
    '\''case_workflow_state'\'',
    '\''case_evidence'\'',
    '\''response_actions'\'',
    '\''response_action_audit'\'',
    '\''soc_lead_reviews'\'',
    '\''ml_feedback_queue'\'',
    '\''suppression_candidates'\'',
    '\''model_training_runs'\''
  ]
  LOOP
    IF to_regclass('\''public.'\'' || tbl) IS NOT NULL THEN
      EXECUTE format('\''TRUNCATE TABLE public.%I RESTART IDENTITY CASCADE'\'', tbl);
      RAISE NOTICE '\''truncated %'\'', tbl;
    END IF;
  END LOOP;
END
\$\$;
SQL
'

echo
echo "[4/4] OpenSearch counts after reset"
curl -s "$OS_URL/_cat/indices/sec-*?v&s=index" || true
echo

echo
echo "Reset completed."
echo "Next: run a fresh gateway/demo ingestion and validate Pass 4B + SOC L1."
