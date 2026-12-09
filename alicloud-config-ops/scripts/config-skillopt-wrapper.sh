#!/bin/bash
# Legacy skillopt wrapper (Strategy B) — delegates to canonical harness wrapper.
# Prefer: config-harness-wrapper.sh
set -euo pipefail
_canonical="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/config-harness-wrapper.sh"
if [[ ! -f "$_canonical" ]]; then
    echo "[ERROR] Harness wrapper missing: $_canonical" >&2
    exit 2
fi
exec "$_canonical" "$@"
