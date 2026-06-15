CREATE TABLE IF NOT EXISTS analysts (
  analyst_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  role TEXT NOT NULL,
  active BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS alert_workflow_state (
  alert_id TEXT PRIMARY KEY,
  status TEXT NOT NULL,
  assigned_to TEXT,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  version INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS alert_assignments (
  assignment_id TEXT PRIMARY KEY,
  alert_id TEXT NOT NULL,
  assigned_to TEXT NOT NULL,
  assigned_by TEXT NOT NULL,
  assigned_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS case_workflow_state (
  case_id TEXT PRIMARY KEY,
  status TEXT NOT NULL,
  assigned_to TEXT,
  severity TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS workflow_notes (
  note_id TEXT PRIMARY KEY,
  target_id TEXT NOT NULL,
  author TEXT NOT NULL,
  note TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ml_feedback (
  feedback_id TEXT PRIMARY KEY,
  finding_id TEXT,
  alert_id TEXT,
  label TEXT NOT NULL,
  reason TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS suppression_rules (
  suppression_id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  criteria JSONB NOT NULL,
  active BOOLEAN NOT NULL DEFAULT true,
  hit_count INTEGER NOT NULL DEFAULT 0,
  last_hit_at TIMESTAMPTZ,
  expires_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tuning_recommendations (
  recommendation_id TEXT PRIMARY KEY,
  rule_id TEXT NOT NULL,
  reason TEXT NOT NULL,
  patch_path TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
