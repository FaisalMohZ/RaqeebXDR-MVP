#!/usr/bin/env bash
set -euo pipefail

docker compose exec -T postgres psql -U "${POSTGRES_USER:-raqeeb}" -d "${POSTGRES_DB:-raqeebxdr}" <<'SQL'
create table if not exists response_actions (
  action_id text primary key,
  case_id text not null,
  playbook_id text not null,
  action_type text not null,
  title text not null,
  description text,
  status text not null,
  requested_by text not null,
  approved_by text,
  approval_status text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  executed_at timestamptz
);

create table if not exists response_approvals (
  approval_id text primary key,
  action_id text not null,
  case_id text not null,
  decision text not null,
  approver text not null,
  reason text,
  decided_at timestamptz not null default now()
);

create table if not exists response_governance (
  governance_id text primary key,
  action_id text not null,
  case_id text not null,
  control text not null,
  decision text not null,
  actor text not null,
  details text,
  created_at timestamptz not null default now()
);

select 'response_actions' as table_name, count(*) from response_actions
union all
select 'response_approvals', count(*) from response_approvals
union all
select 'response_governance', count(*) from response_governance;
SQL
