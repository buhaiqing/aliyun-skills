#!/bin/bash
# MLPS assessment Runtime Harness wrapper (read-only products: config, sts)
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/harness-lib.sh"

PRODUCT="config"
if [[ ${#} -gt 0 && ( "$1" == "config" || "$1" == "sts" ) ]]; then
    PRODUCT="$(mlps_resolve_product "$1")"; shift
fi

if [[ ${#} -lt 1 ]]; then
    echo "Usage: $0 [config|sts] <subcommand> [params]" >&2
    exit 1
fi

SUBCMD="$1"; shift
echo "[Wrapper] alicloud-mlps-assessment-ops/scripts/mlps-harness-wrapper.sh ${PRODUCT} ${SUBCMD}" >&2
skillopt_wrap "$PRODUCT" "$SUBCMD" "$@"
