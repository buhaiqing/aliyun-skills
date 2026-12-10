#!/bin/bash
# alicloud-mlps-assessment-ops/tests/test_wrapper.sh
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/harness-lib.sh

fail() { echo "FAIL: $*" >&2; exit 1; }

# Run a command in a subshell and capture combined output + exit code, so a
# deny/exit inside the command never trips errexit and never leaks state.
CAP_RC=0
CAP_OUT=""
capture() { CAP_RC=0; CAP_OUT="$( "$@" 2>&1 )" || CAP_RC=$?; }

assert_rc() { [[ "$CAP_RC" -eq "$1" ]] || fail "$2: expected exit $1, got $CAP_RC (output: $CAP_OUT)"; }
assert_out() { [[ "$CAP_OUT" == *"$1"* ]] || fail "$2: '$1' missing from output: $CAP_OUT"; }

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

# --- product resolver ---
[[ "$(mlps_resolve_product config)" == "config" ]]
[[ "$(mlps_resolve_product sts)" == "sts" ]]
if ( mlps_resolve_product ecs ) >/dev/null 2>&1; then
  echo "FAIL: ecs must be rejected (use alicloud-ecs-ops wrapper)"; exit 1
fi

# --- scripts parse ---
bash -n scripts/mlps-harness-wrapper.sh
bash -n scripts/mlps-skillopt-wrapper.sh

# --- SKILL.md wrapper-first literals ---
grep -q "EXECUTION MANDATORY RULE" SKILL.md
grep -q "harness-wrapper" SKILL.md
grep -q "skillopt-wrapper" SKILL.md

# --- policy facts ---
python3 - <<'PY'
import json
p = json.load(open('assets/read-only-policy.json'))
assert p['default'] == 'deny'
assert 'GetCallerIdentity' in p['services']['sts']
assert 'StartConfigRuleEvaluation' in p['write_actions']
PY

# --- CLI: an unsupported product is rejected, never misrouted as an action ---
capture bash scripts/mlps-harness-wrapper.sh ecs DescribeInstances
assert_rc 2 "ecs rejected at CLI"
assert_out "unsupported product 'ecs'" "ecs rejected at CLI"

capture bash scripts/mlps-harness-wrapper.sh sas DescribeCheckWarnings
assert_rc 2 "sas rejected at CLI"
assert_out "unsupported product 'sas'" "sas rejected at CLI"

# --- read-only policy gate ---
capture mlps_policy_check config DescribeComplianceSummary
assert_rc 0 "config read allowed"

capture mlps_policy_check sts GetCallerIdentity
assert_rc 0 "sts read allowed"

capture mlps_policy_check config DescribeNothing
assert_rc 2 "unknown action denied"
assert_out "action config DescribeNothing is not in the read-only allowlist" "unknown action denied"

capture mlps_policy_check config StartConfigRuleEvaluation
assert_rc 2 "write action denied without confirmation"
assert_out "requires explicit user confirmation" "write action denied without confirmation"

CAP_RC=0
CAP_OUT="$( MLPS_WRITE_CONFIRMATION="用户已同意执行 StartConfigRuleEvaluation（2026-12-10）" \
    mlps_policy_check config StartConfigRuleEvaluation 2>&1 )" || CAP_RC=$?
assert_rc 0 "write action allowed with confirmation"

CAP_RC=0
CAP_OUT="$( MLPS_READ_ONLY_POLICY="/nonexistent/read-only-policy.json" \
    mlps_policy_check config DescribeComplianceSummary 2>&1 )" || CAP_RC=$?
assert_rc 2 "missing policy fails closed"

# Shipped policy: allowlisted read allowed, unknown action denied.
capture mlps_policy_check config ListConfigRules
assert_rc 0 "shipped policy allows config ListConfigRules"

# Malformed schema fails closed. A string services entry must NOT degrade into
# substring matching ("Describe" would match "DescribeComplianceSummary").
cat > "$TMP_DIR/bad-services.json" <<'JSON'
{"version": 1, "default": "deny",
 "services": {"config": "DescribeComplianceSummary", "sts": ["GetCallerIdentity"]},
 "write_actions": ["StartConfigRuleEvaluation"],
 "write_action_policy": "explicit_confirmation"}
JSON
CAP_RC=0
CAP_OUT="$( MLPS_READ_ONLY_POLICY="$TMP_DIR/bad-services.json" \
    mlps_policy_check config Describe 2>&1 )" || CAP_RC=$?
assert_rc 2 "string services entry fails closed"
assert_out "not an array" "string services entry error message"

# Same discipline for write_actions: a string there must not substring-match.
cat > "$TMP_DIR/bad-write.json" <<'JSON'
{"version": 1, "default": "deny",
 "services": {"config": ["ListConfigRules"]},
 "write_actions": "StartConfigRuleEvaluation",
 "write_action_policy": "explicit_confirmation"}
JSON
CAP_RC=0
CAP_OUT="$( MLPS_READ_ONLY_POLICY="$TMP_DIR/bad-write.json" \
    mlps_policy_check config ListConfigRules 2>&1 )" || CAP_RC=$?
assert_rc 2 "string write_actions fails closed"
assert_out ".write_actions" "string write_actions error message"

# --- dispatch through the wrapper ---
capture bash scripts/mlps-harness-wrapper.sh
assert_rc 1 "no-arg usage"
assert_out "Usage:" "no-arg usage"

STUB_DIR="$TMP_DIR/bin"
mkdir -p "$STUB_DIR"
cat > "$STUB_DIR/aliyun" <<'STUB'
#!/bin/bash
printf 'stub-aliyun: %s\n' "$*"
STUB
chmod +x "$STUB_DIR/aliyun"
export PATH="$STUB_DIR:$PATH"
export _SKILLOPT_SKIP_WRAPPER_CHECK=1
export ALIYUN_SKILLS_RUNTIME_ROOT="$TMP_DIR/runtime"
export SKILLOPT_ENABLED=false

capture bash scripts/mlps-harness-wrapper.sh ListConfigRules
assert_rc 0 "default product dispatch"
assert_out "config ListConfigRules" "default product dispatch"
assert_out "stub-aliyun: config ListConfigRules" "default product executes through CLI"

capture bash scripts/mlps-harness-wrapper.sh sts GetCallerIdentity
assert_rc 0 "sts product dispatch"
assert_out "sts GetCallerIdentity" "sts product dispatch"
assert_out "stub-aliyun: sts GetCallerIdentity" "sts product executes through CLI"

capture bash scripts/mlps-harness-wrapper.sh config --endpoint=http://x ListConfigRules
assert_rc 0 "flag=value read dispatch"
assert_out "stub-aliyun: config --endpoint=http://x ListConfigRules" "flag=value executes through CLI"

capture bash scripts/mlps-harness-wrapper.sh config --endpoint=http://x DeleteConfigRules
assert_rc 2 "flag=value smuggled write denied"
assert_out "write action config DeleteConfigRules requires explicit user confirmation" "flag=value write denied"

echo PASS
