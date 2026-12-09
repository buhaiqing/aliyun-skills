#!/bin/bash
# alicloud-mlps-assessment-ops/tests/test_wrapper.sh
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/harness-lib.sh
[[ "$(mlps_resolve_product config)" == "config" ]]
[[ "$(mlps_resolve_product sts)" == "sts" ]]
if ( mlps_resolve_product ecs ) >/dev/null 2>&1; then
  echo "FAIL: ecs must be rejected (use alicloud-ecs-ops wrapper)"; exit 1
fi
bash -n scripts/mlps-harness-wrapper.sh
bash -n scripts/mlps-skillopt-wrapper.sh
grep -q "EXECUTION MANDATORY RULE" SKILL.md
grep -q "harness-wrapper" SKILL.md
grep -q "skillopt-wrapper" SKILL.md
python3 - <<'PY'
import json
p = json.load(open('assets/read-only-policy.json'))
assert p['default'] == 'deny'
assert 'GetCallerIdentity' in p['services']['sts']
assert 'StartConfigRuleEvaluation' in p['write_actions']
PY
echo PASS
