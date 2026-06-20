#!/usr/bin/env bash
set -euo pipefail

docker compose exec -T postgres psql -U "${POSTGRES_USER:-raqeeb}" -d "${POSTGRES_DB:-raqeebxdr}" <<'SQL'
create table if not exists analysts (
  analyst_id text primary key,
  name text not null,
  role text not null,
  active boolean not null default true,
  created_at timestamptz not null default now()
);

create table if not exists alert_workflow_state (
  alert_id text primary key,
  status text not null,
  assigned_to text,
  updated_at timestamptz not null default now(),
  version integer not null default 1
);

create table if not exists alert_assignments (
  assignment_id text primary key,
  alert_id text not null,
  assigned_to text not null,
  assigned_by text not null,
  assigned_at timestamptz not null default now()
);

create table if not exists workflow_notes (
  note_id text primary key,
  target_id text not null,
  author text not null,
  note text not null,
  created_at timestamptz not null default now()
);

insert into analysts (analyst_id, name, role, active)
values
  ('l1-analyst-01', 'L1 Analyst 01', 'L1', true),
  ('l2-analyst-01', 'L2 Analyst 01', 'L2', true),
  ('soc-lead-01', 'SOC Lead 01', 'SOC_LEAD', true)
on conflict (analyst_id) do update
set name = excluded.name,
    role = excluded.role,
    active = excluded.active;

select 'analysts' as table_name, count(*) from analysts
union all
select 'alert_workflow_state', count(*) from alert_workflow_state
union all
select 'alert_assignments', count(*) from alert_assignments
union all
select 'workflow_notes', count(*) from workflow_notes;
SQL
