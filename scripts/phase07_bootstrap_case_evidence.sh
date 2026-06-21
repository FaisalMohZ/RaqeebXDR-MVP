#!/usr/bin/env bash
set -euo pipefail

docker compose exec -T postgres psql -U "${POSTGRES_USER:-raqeeb}" -d "${POSTGRES_DB:-raqeebxdr}" <<'SQL'
create table if not exists case_workflow_state (
  case_id text primary key,
  status text not null,
  assigned_to text,
  severity text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

alter table case_workflow_state add column if not exists title text;
alter table case_workflow_state add column if not exists priority text;
alter table case_workflow_state add column if not exists source_alert_id text;
alter table case_workflow_state add column if not exists version integer not null default 1;

create table if not exists case_alerts (
  case_id text not null,
  alert_id text not null,
  linked_at timestamptz not null default now(),
  primary key (case_id, alert_id)
);

create table if not exists case_evidence (
  evidence_id text primary key,
  case_id text not null,
  evidence_type text not null,
  title text not null,
  description text,
  source_uri text,
  sha256 text,
  collected_by text not null,
  collected_at timestamptz not null default now()
);

select 'case_workflow_state' as table_name, count(*) from case_workflow_state
union all
select 'case_alerts', count(*) from case_alerts
union all
select 'case_evidence', count(*) from case_evidence
union all
select 'workflow_notes', count(*) from workflow_notes;
SQL
