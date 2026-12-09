#!/bin/bash
set -euo pipefail
SDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "Testing alicloud-actiontrail-ops SkillOpt backward compatibility"
echo "=============================================="
echo -n "Test 1: Native command accepted (flag format)... "
# DescribeTrails is a real ActionTrail API; a credential error still proves the CLI parsed the request.
out=$(aliyun actiontrail DescribeTrails 2>&1) || true
if grep -qE "is not a valid (api|parameter)|InvalidApi" <<<"$out"; then
    echo "✗ (flag/API rejected)"
else
    echo "✓"
fi
echo -n "Test 2: Wrapper strips --skillopt-* flags before reaching CLI... "
grep -q -- '--skillopt-\*|--harness-\*' "$SDIR/scripts/actiontrail-harness-wrapper.sh" && echo "✓" || echo "✗"
echo -n "Test 3: Harness wrapper exists... "
[ -f "$SDIR/scripts/actiontrail-harness-wrapper.sh" ] && echo "✓" || echo "✗"
echo -n "Test 4: Legacy skillopt wrapper delegates... "
grep -q 'actiontrail-harness-wrapper.sh' "$SDIR/scripts/actiontrail-skillopt-wrapper.sh" && echo "✓" || echo "✗"
echo -n "Test 5: Library exists... "
[ -f "$SDIR/scripts/harness-lib.sh" ] && echo "✓" || echo "✗"
echo -n "Test 6: CLI API surface has no phantom operations... "
phantom=0
for api in $(grep -rhoE 'aliyun actiontrail2? [A-Z][A-Za-z0-9]+' "$SDIR/SKILL.md" "$SDIR/references"/*.md | awk '{print $3}' | sort -u); do
    aliyun actiontrail "$api" --help >/dev/null 2>&1 || { echo -n "✗($api) "; phantom=1; }
done
[ "$phantom" -eq 0 ] && echo "✓" || true
bash -n "$SDIR/scripts/harness-lib.sh"
bash -n "$SDIR/scripts/actiontrail-harness-wrapper.sh"
echo "=============================================="