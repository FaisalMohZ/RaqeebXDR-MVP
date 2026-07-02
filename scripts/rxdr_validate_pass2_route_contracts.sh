#!/usr/bin/env sh
set -eu

API="${RXDR_API_BASE:-http://localhost:8080}"
OUT="/tmp/raqeebxdr-validation"
mkdir -p "$OUT"

echo "== RXDR PASS2: SOC route contract validation =="

curl -fsS "$API/health" > "$OUT/health.json"

for role in soc_l1 soc_l2 soc_lead; do
  echo "== validating role: $role =="

  curl -fsS "$API/api/soc/role-workflow/queue?role=$role" > "$OUT/canonical-$role.json"
  curl -fsS "$API/api/soc/role-queue?role=$role" > "$OUT/legacy-$role.json"

  python3 - "$OUT" "$role" <<'PY'
import json, sys

out, role = sys.argv[1], sys.argv[2]
c = json.load(open(f"{out}/canonical-{role}.json"))
l = json.load(open(f"{out}/legacy-{role}.json"))

required = [
    "schema_version",
    "phase",
    "status",
    "generated_at",
    "role",
    "counts",
    "allowed_roles",
    "allowed_statuses",
    "queue",
    "pending_reviews",
    "pending_response_actions",
    "actions",
    "closed_archive",
    "archive_source",
]

missing = [k for k in required if k not in l]
if missing:
    raise SystemExit(f"FAIL {role}: legacy missing keys {missing}")

for k in ["closed_archive", "queue_total_after_archive_merge"]:
    if k not in l.get("counts", {}):
        raise SystemExit(f"FAIL {role}: legacy counts missing {k}")

if set(c.keys()) != set(l.keys()):
    raise SystemExit(
        f"FAIL {role}: keyset differs. "
        f"canonical_only={sorted(set(c)-set(l))} "
        f"legacy_only={sorted(set(l)-set(c))}"
    )

if c.get("role") != role or l.get("role") != role:
    raise SystemExit(f"FAIL {role}: role mismatch")

print(f"PASS {role}: canonical and legacy contracts aligned")
PY
done

echo "PASS rxdr_validate_pass2_route_contracts"
