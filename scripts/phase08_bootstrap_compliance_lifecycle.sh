#!/usr/bin/env bash
set -euo pipefail

docker compose exec -T postgres psql -U "${POSTGRES_USER:-raqeeb}" -d "${POSTGRES_DB:-raqeebxdr}" <<'SQL'
create table if not exists compliance_evaluations (
  evaluation_id text primary key,
  framework text not null,
  scope text not null,
  status text not null,
  score numeric not null,
  passed_controls integer not null,
  partial_controls integer not null,
  failed_controls integer not null,
  results text not null,
  created_by text not null,
  created_at timestamptz not null default now()
);

create table if not exists lifecycle_snapshots (
  snapshot_id text primary key,
  total_indices integer not null,
  total_docs bigint not null,
  total_store_bytes bigint not null,
  hot_days integer not null,
  warm_days integer not null,
  cold_days integer not null,
  estimated_monthly_growth_bytes bigint not null,
  recommendations text not null,
  created_by text not null,
  created_at timestamptz not null default now()
);

select 'compliance_evaluations' as table_name, count(*) from compliance_evaluations
union all
select 'lifecycle_snapshots', count(*) from lifecycle_snapshots;
SQL
