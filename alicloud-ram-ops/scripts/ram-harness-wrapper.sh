#!/bin/bash
# SkillOpt Wrapper
set -uo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

SKILLOPT_LOADED=false
if [ -f "$SCRIPT_DIR/harness-lib.sh" ]; then
    # shellcheck source=harness-lib.sh
    source "$SCRIPT_DIR/harness-lib.sh"
    SKILLOPT_LOADED=true
elif [ -f "$SCRIPT_DIR/skillopt-lib.sh" ]; then
    # shellcheck source=skillopt-lib.sh
    source "$SCRIPT_DIR/skillopt-lib.sh"
    SKILLOPT_LOADED=true
else
    echo "[WARN] harness-lib.sh not found at $SCRIPT_DIR — falling back to direct aliyun CLI" >&2
fi
PRODUCT="ram"

# cloudssso 已并入本 skill（2026-12-14）：首位参数可覆盖 product，
# 合法值 = ram（默认）/ ram2（兼容）/ cloudsso（多账号身份）。
case "${1:-}" in
    ram|ram2|cloudsso)
        PRODUCT="$1"
        shift
        ;;
esac

# 实测（2026-12-14）：cloudsso 的 endpoint 不能按地域解析（SDK.CanNotResolveEndpoint），
# 且不存在全局端点 cloudsso.aliyuncs.com（DNS NXDOMAIN）；真实端点是地域级，
# 例如 cloudsso.cn-shanghai.aliyuncs.com。命令未给 --endpoint 时按地域补一个。
if [[ "$PRODUCT" == "cloudsso" ]]; then
    _has_endpoint=false
    for _a in "$@"; do [[ "$_a" == "--endpoint" || "$_a" == --endpoint=* ]] && _has_endpoint=true; done
    if ! $_has_endpoint; then
        _sso_region="${ALIBABA_CLOUD_REGION_ID:-${REGION_ID:-cn-shanghai}}"
        set -- "$@" --endpoint "cloudsso.${_sso_region}.aliyuncs.com"
    fi
fi

if [[ "${#}" -lt 1 ]]; then
    echo "Usage: $0 [product] <subcommand> [params]" >&2
    exit 1
fi

SUBCMD="$1"; shift

if [ "$SKILLOPT_LOADED" = true ]; then
    echo "[Wrapper] alicloud-ram-ops/scripts/ram-harness-wrapper.sh ${SUBCMD}" >&2
    skillopt_wrap "$PRODUCT" "$SUBCMD" "$@"
else
    FILTERED_ARGS=()
    for arg in "$@"; do
        case "$arg" in
            --skillopt-*|--harness-*) ;;
            *) FILTERED_ARGS+=("$arg") ;;
        esac
    done
    aliyun "$PRODUCT" "$SUBCMD" "${FILTERED_ARGS[@]}"
fi
