#!/bin/bash
# alicloud-landing-zone-ops — legacy skillopt wrapper shim
#
# 仅为向后兼容保留：所有调用转发到 canonical harness wrapper。
# 不要在此文件里新增逻辑（第二套实现会导致 trace 口径漂移）。
set -uo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
    echo "Usage: $0 [--dry-run] [product] <ApiName> [params]"
    echo "Forwards to landing-zone-harness-wrapper.sh (canonical)."
    exit 0
fi

exec "$SCRIPT_DIR/landing-zone-harness-wrapper.sh" "$@"
