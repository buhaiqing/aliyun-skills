#!/bin/bash
# MLPS assessment Runtime Harness wrapper (read-only products: config, sts)
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/harness-lib.sh"

PRODUCT="config"
if [[ ${#} -gt 0 && "$1" != -* ]]; then
    case "$1" in
        config|sts)
            PRODUCT="$(mlps_resolve_product "$1")"; shift ;;
        *[[:upper:]]*)
            # CamelCase API action → the default product (config) owns it.
            ;;
        *)
            # Lowercase non-owner product (ecs, sas, …) → route to its own skill.
            mlps_resolve_product "$1" || exit 2 ;;
    esac
fi

if [[ ${#} -lt 1 ]]; then
    echo "Usage: $0 [config|sts] <subcommand> [params]" >&2
    exit 1
fi

SUBCMD="$1"; shift

# Read-only gate (deny by default). Help flags carry no action to authorize.
if [[ "$SUBCMD" != -* ]]; then
    mlps_policy_check "$PRODUCT" "$SUBCMD"
fi

echo "[Wrapper] alicloud-mlps-assessment-ops/scripts/mlps-harness-wrapper.sh ${PRODUCT} ${SUBCMD}" >&2
skillopt_wrap "$PRODUCT" "$SUBCMD" "$@"
