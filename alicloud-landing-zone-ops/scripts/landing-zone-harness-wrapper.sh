#!/bin/bash
# alicloud-landing-zone-ops — Runtime Harness wrapper（wrapper-first 单点收口）
#
# 用法：
#   ./landing-zone-harness-wrapper.sh <ApiName> [params]                  # 默认 product=governance
#   ./landing-zone-harness-wrapper.sh resourcemanager ListAccounts [...]   # 委托其他产品
#   ./landing-zone-harness-wrapper.sh cloudsso ListDirectories
#   ./landing-zone-harness-wrapper.sh --dry-run governance EnrollAccount --AccountNamePrefix x --FolderId fd-1
#
# 支持的产品域（与 SKILL.md Pre-flight 的五个插件一致）：
#   governance resourcemanager config actiontrail cloudsso
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=harness-lib.sh
source "$SCRIPT_DIR/harness-lib.sh"

ALLOWED_PRODUCTS="governance resourcemanager config actiontrail cloudsso"
PRODUCT="governance"
DRY_RUN=false

if [[ "${1:-}" == "--dry-run" ]]; then
    DRY_RUN=true
    shift
fi

product_allowed() {
    local p="$1" x
    for x in $ALLOWED_PRODUCTS; do [ "$x" = "$p" ] && return 0; done
    return 1
}

# 首位参数若是产品名则覆盖默认 product（与 resourcemanager-harness-wrapper 同构）
if [[ $# -gt 0 ]] && product_allowed "$1"; then
    PRODUCT="$1"; shift
fi

if [[ $# -lt 1 ]]; then
    cat >&2 <<EOF
Usage: $0 [--dry-run] [product] <ApiName> [params]

  product   : $ALLOWED_PRODUCTS (default: governance)
  examples  :
    $0 GetGovernanceServiceStatus
    $0 ListEnrolledAccounts --MaxResults 50
    $0 resourcemanager ListAccounts --PageSize 50
    $0 cloudsso ListDirectories
    $0 --dry-run governance EnrollAccount --AccountNamePrefix biz-01 --FolderId fd-1
EOF
    exit 1
fi

ACTION="$1"; shift

# 实测（2026-12-14）：插件化的产品域用 **kebab-case 命令**（`enroll-account`），
# OpenAPI 的 PascalCase 名（`EnrollAccount`）不是合法 CLI 命令。
# 为了同时支持两种写法，这里把 PascalCase 自动翻译成 kebab-case；kebab 原样透传。
if printf '%s' "$ACTION" | grep -Eq '^[A-Z][A-Za-z0-9]*$'; then
    ACTION="$(printf '%s' "$ACTION" | sed -E 's/([a-z0-9])([A-Z])/\1-\2/g' | tr 'A-Z' 'a-z')"
elif ! printf '%s' "$ACTION" | grep -Eq '^[a-z][a-z0-9-]*$'; then
    echo "[ERROR] ApiName must be kebab-case (enroll-account) or PascalCase (EnrollAccount), got: $ACTION" >&2
    exit 2
fi

if $DRY_RUN; then
    echo "[DRY-RUN] would run: aliyun $PRODUCT $ACTION $*"
    echo "[DRY-RUN] no network call performed"
    exit 0
fi

echo "[Wrapper] alicloud-landing-zone-ops/scripts/landing-zone-harness-wrapper.sh $PRODUCT $ACTION" >&2

# 捕获输出以便识别「插件缺失」与透传真实退出码（否则 CLI 失败会被 wrapper 吐成 exit 0）
_TMP_OUT="$(mktemp -t lz-wrapper.XXXXXX)"
trap 'rm -f "$_TMP_OUT"' EXIT
skillopt_wrap "$PRODUCT" "$ACTION" "$@" 2>&1 | tee "$_TMP_OUT"
rc=${PIPESTATUS[0]}

if grep -q "is not a valid api" "$_TMP_OUT" 2>/dev/null; then
    echo "[ERROR] 插件缺失：\`aliyun ${PRODUCT} ${ACTION}\` 在该产品域不可用" >&2
    echo "[NEXT]  aliyun plugin install --names aliyun-cli-${PRODUCT}（或 ./scripts/ensure-aliyun-cli.sh --fix）" >&2
    exit 13
fi

exit "$rc"
