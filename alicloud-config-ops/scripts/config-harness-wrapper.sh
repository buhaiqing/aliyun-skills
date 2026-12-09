#!/bin/bash
# Cloud Config Runtime Harness wrapper
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/harness-lib.sh"

PRODUCT="config"

if [[ "${#}" -lt 1 ]]; then
    echo "Usage: $0 <subcommand> [params]" >&2
    exit 1
fi

SUBCMD="$1"; shift
echo "[Wrapper] alicloud-config-ops/scripts/config-harness-wrapper.sh ${SUBCMD}" >&2
skillopt_wrap "$PRODUCT" "$SUBCMD" "$@"
