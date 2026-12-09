#!/bin/bash
# WAF Runtime Harness wrapper
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/harness-lib.sh"

PRODUCT="waf-openapi"
if [[ ${#} -gt 0 && ("$1" == "waf" || "$1" == "waf2") ]]; then
    PRODUCT="$1"
    shift
fi

if [[ "${#}" -lt 1 ]]; then
    echo "Usage: $0 [product] <subcommand> [params]" >&2
    exit 1
fi

SUBCMD="$1"; shift
    echo "[Wrapper] alicloud-waf-ops/scripts/waf-harness-wrapper.sh ${SUBCMD}" >&2
skillopt_wrap "$PRODUCT" "$SUBCMD" "$@"
