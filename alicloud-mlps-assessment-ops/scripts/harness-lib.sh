#!/bin/bash
# SkillOpt Core Library for alicloud-mlps-assessment-ops
# Self-repair and dynamic optimization for Cloud Config CLI commands.
# Compatible with macOS (BSD grep/sed) and Linux.

_SKILLOPT_LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_SKILLOPT_SKILL_ROOT="$(dirname "$_SKILLOPT_LIB_DIR")"

# SKILLOPT_ENABLED resolved in skillopt_init (env / .env / flags)
SKILLOPT_REPORT=false
SKILLOPT_RETRIES=3
SKILLOPT_BACKOFF=(1 2 4)
SKILLOPT_LAST_OUTPUT=""
SKILLOPT_PARAMS=()

# 熔断器配置
SKILLOPT_CB_ENABLED=false
SKILLOPT_CB_THRESHOLD=5
SKILLOPT_CB_COOLDOWN=60

# Observability configuration
SKILLOPT_LOG_FORMAT="${SKILLOPT_LOG_FORMAT:-text}"  # text | json
SKILLOPT_METRICS_DIR="${SKILLOPT_METRICS_DIR:-}"    # empty = no export
SKILLOPT_LOG_LABEL="MLPS-SkillOpt"
SKILLOPT_SKILL_TAG="alicloud-mlps-assessment-ops"

# Langfuse tracing configuration
SKILLOPT_LANGFUSE_ENABLED="${SKILLOPT_LANGFUSE_ENABLED:-false}"
LANGFUSE_HOST="${LANGFUSE_HOST:-}"
LANGFUSE_PUBLIC_KEY="${LANGFUSE_PUBLIC_KEY:-}"
LANGFUSE_SECRET_KEY="${LANGFUSE_SECRET_KEY:-}"

# Session & Trace state
SKILLOPT_SESSION_ID="${SKILLOPT_SESSION_ID:-}"


# --- Shared SkillOpt core (alicloud-skillopt-ops) ---
if [[ -z "${_SKILLOPT_SKILLS_ROOT:-}" ]]; then
    _SKILLOPT_SKILLS_ROOT="${ALIYUN_SKILLS_ROOT:-$(git -C "$_SKILLOPT_SKILL_ROOT" rev-parse --show-toplevel 2>/dev/null || dirname "$_SKILLOPT_SKILL_ROOT")}"
fi
_SKILLOPT_SHARED_ROOT="${SKILLOPT_SHARED_ROOT:-${_SKILLOPT_SKILLS_ROOT}/alicloud-skillopt-ops}"
# shellcheck source=/dev/null
source "${_SKILLOPT_SHARED_ROOT}/scripts/skillopt-paths.sh"
# shellcheck source=/dev/null
source "${_SKILLOPT_SHARED_ROOT}/scripts/skillopt-core-lib.sh"
SKILLOPT_LOG_FILE="${ALIBABA_CLOUD_LOG_DIR:-${_SKILLOPT_LOGS_DIR:-$_SKILLOPT_RUNTIME_ROOT}}/mlps-skillopt-$(date +%Y%m%d).log"
SKILLOPT_RUNTIME_DATA="${_SKILLOPT_METRICS_DATA_DIR:-$_SKILLOPT_RUNTIME_ROOT}/mlps-skillopt-runtime.json"
# --- End shared core ---

# Actions whose API requires --Region (verified with `aliyun config <Op> --help`).
# Never inject a region for cross-region reads (ListDiscoveredResources uses
# --Regions and defaults to all regions — adding one would silently narrow scope).
_skillopt_config_requires_region() {
    case "$1" in
        DescribeDiscoveredResource|GetResourceConfigurationTimeline|GetResourceComplianceTimeline)
            return 0 ;;
        *)
            return 1 ;;
    esac
}

skillopt_repair_error() {
    local error_code="$1"; shift
    local product="$1";    shift
    local action="$1";     shift
    local params=("$@")

    if [[ "$SKILLOPT_ENABLED" != "true" ]]; then
        skillopt_log "repair skipped (disabled): $error_code"
        return 1
    fi

    if ! skillopt_is_readonly_action "$action"; then
        skillopt_log "repair skipped (mutating action): $product $action"
        return 1
    fi

    skillopt_log "repair start: error=$error_code cmd=$product $action"
    local repair_failed=1

    case "$error_code" in
        Throttling.User|Throttling|ServiceUnavailable|InternalError|UnknownError)
            # Transient: retry identical parameters with bounded backoff.
            # Never add flags — Config has no --Period / --Timeout switch.
            skillopt_log "repair[$error_code]: bounded exponential backoff"
            local sleep_s
            for sleep_s in "${SKILLOPT_BACKOFF[@]}"; do
                skillopt_log "repair[$error_code]: wait ${sleep_s}s"
                sleep "$sleep_s"
                if skillopt_run_aliyun "$product" "$action" "${params[@]+"${params[@]}"}"; then
                    skillopt_log "repair[$error_code]: succeeded after ${sleep_s}s"
                    repair_failed=0
                    break
                fi
            done
            ;;

        MissingParameter.RegionId|InvalidParameter.RegionId|MissingRegionId|Invalid.region.Value)
            if _skillopt_config_requires_region "$action"; then
                local region="${ALIBABA_CLOUD_REGION_ID:-cn-hangzhou}"
                skillopt_log "repair[Region]: adding --Region $region for $action"
                if skillopt_run_aliyun "$product" "$action" \
                    "${params[@]+"${params[@]}"}" --Region "$region"; then
                    repair_failed=0
                fi
            else
                skillopt_log "repair[Region]: $action does not take --Region — HALT and fix the caller's scope"
            fi
            ;;

        Forbidden|NoPermission)
            skillopt_log "repair[Forbidden]: RAM policy suggestion"
            skillopt_log "HINT: grant the minimal config:<Operation> action; Resource is '*' for 2019-01-08"
            ;;

        ConnectionTimeout|ConnectTimeout|RequestTimeout)
            # The aliyun CLI exposes global --read-timeout / --connect-timeout.
            # They are client flags, so re-issue the same request once unchanged
            # rather than inventing an operation-level --Timeout parameter.
            skillopt_log "repair[Timeout]: retrying once with the same parameters"
            if skillopt_run_aliyun "$product" "$action" "${params[@]+"${params[@]}"}"; then
                repair_failed=0
            fi
            ;;

        DataRetentionExceeded|InvalidTimeRange|TimeRangeExceeded|InvalidParameter.StartTime|InvalidParameter.TimeRange)
            # Config retains configuration history ~10 years; there is no 14/30-day
            # product limit to shrink to. Silently rewriting --StartTime would
            # narrow the audit window and produce a wrong answer.
            skillopt_log "repair[TimeRange]: window rejected — HALT and re-derive StartTime/EndTime (epoch ms) with the user"
            ;;

        QuotaExceeded)
            skillopt_log "repair[Quota]: Config quota reached (200 rules/account, 5 delivery tasks/account) — HALT and free capacity"
            ;;

        ResourceNotFound)
            # Config uses its own taxonomy (ConfigRuleNotExists,
            # DeliveryChannelNotExists, AccountNotExisted). Do not probe other
            # products (that would bypass this product's wrapper).
            skillopt_log "repair[ResourceNotFound]: re-list the owning collection (ListConfigRules / DescribeDeliveryChannels) before retrying"
            ;;

        *)
            skillopt_log "repair: no handler for $error_code"
            ;;
    esac

    skillopt_update_runtime "$error_code" "$repair_failed"

    if [[ $repair_failed -eq 0 ]]; then
        printf '%s\n' "$SKILLOPT_LAST_OUTPUT"
    fi

    return $repair_failed
}

skillopt_optimize_params() {
    local product="$1"
    local action="$2"

    if [[ "$SKILLOPT_ENABLED" != "true" ]]; then
        return 0
    fi

    # Observe only. Injecting parameters here (e.g. --Period) would send flags
    # that `aliyun config <Op>` does not accept and turn a warning into a
    # hard parameter error.
    local runtime_data='{}'
    [[ -f "$SKILLOPT_RUNTIME_DATA" ]] && \
        runtime_data="$(jq '.' "$SKILLOPT_RUNTIME_DATA" 2>/dev/null || echo '{}')"
    local error_rate query_count
    error_rate="$(printf '%s' "$runtime_data" | jq -r '.error_rate // 0')"
    query_count="$(printf '%s' "$runtime_data" | jq -r '.query_count // 0')"
    skillopt_log "optimize: $product $action (params=${#SKILLOPT_PARAMS[@]} error_rate=${error_rate}% queries=${query_count}) — no parameter injection"
}




# --- MLPS product scope ---
# This wrapper owns only the products this skill reads directly. Every other
# product MUST go through its own skill's *-harness-wrapper.sh, so a stray
# argument can never turn into a naked `aliyun <other-product>` call here.
mlps_resolve_product() {
    case "${1:-}" in
        config|sts) printf '%s\n' "$1" ;;
        *) echo "[mlps] unsupported product '${1:-}' (use the owning product wrapper)" >&2; return 2 ;;
    esac
}

# --- MLPS read-only policy gate ---
# Deny-by-default enforcement of assets/read-only-policy.json (P12 fact source).
# A missing or unparsable policy is fatal — it never degrades to an implicit
# allow. Write actions need an explicit, current-session confirmation recorded
# in MLPS_WRITE_CONFIRMATION; the value is the user's own words (audit trail).
mlps_policy_check() {
    local product="$1" action="$2"
    local policy="${MLPS_READ_ONLY_POLICY:-${_SKILLOPT_SKILL_ROOT}/assets/read-only-policy.json}"
    local write_type svc_type

    if [[ ! -f "$policy" ]]; then
        echo "[mlps] read-only policy not found: $policy (refusing $product $action)" >&2
        exit 2
    fi
    if ! jq -e . "$policy" >/dev/null 2>&1; then
        echo "[mlps] read-only policy is not valid JSON: $policy (refusing $product $action)" >&2
        exit 2
    fi

    # Schema guard. A string where an array belongs turns index() into a
    # substring probe ("Describe" would match "DescribeComplianceSummary"), so a
    # malformed policy must fail closed instead of degrading to a looser match.
    write_type="$(jq -r '(.write_actions // []) | type' "$policy" 2>/dev/null)" || write_type="invalid"
    svc_type="$(jq -r --arg p "$product" '(.services[$p] // []) | type' "$policy" 2>/dev/null)" \
        || svc_type="invalid"
    if [[ "$write_type" != "array" ]]; then
        echo "[mlps] read-only policy malformed: .write_actions is $write_type, not an array (refusing $product $action)" >&2
        exit 2
    fi
    if [[ "$svc_type" != "array" ]]; then
        echo "[mlps] read-only policy malformed: .services.$product is $svc_type, not an array (refusing $product $action)" >&2
        exit 2
    fi

    if jq -e --arg a "$action" \
        '(.write_actions // []) as $w | ($w | type == "array") and ($w | index($a) != null)' \
        "$policy" >/dev/null 2>&1; then
        if [[ -n "${MLPS_WRITE_CONFIRMATION:-}" ]]; then
            echo "[mlps] write action $product $action allowed by MLPS_WRITE_CONFIRMATION" >&2
            return 0
        fi
        echo "[mlps] write action $product $action requires explicit user confirmation (MLPS_WRITE_CONFIRMATION)" >&2
        exit 2
    fi

    if jq -e --arg p "$product" --arg a "$action" \
        '(.services[$p] // []) as $s | ($s | type == "array") and ($s | index($a) != null)' \
        "$policy" >/dev/null 2>&1; then
        return 0
    fi

    echo "[mlps] action $product $action is not in the read-only allowlist" >&2
    exit 2
}

# --- MLPS argv scan (position-independent gate) ---
# The wrapper must authorize the action no matter where it appears in argv.
# ``mlps_policy_check`` binds to argv[1], so a caller could hide the real action
# behind a leading flag (``config --endpoint URL DeleteConfigRules``). This scan
# skips flags and their values, then requires every remaining positional token
# to be a read-only allowlisted action; any write action is refused unless
# MLPS_WRITE_CONFIRMATION carries the user's current-session confirmation.
mlps_policy_scan() {
    local product="$1"; shift
    local policy="${MLPS_READ_ONLY_POLICY:-${_SKILLOPT_SKILL_ROOT}/assets/read-only-policy.json}"
    local tok action="" write_type svc_type expect_value=0

    if [[ ! -f "$policy" ]] || ! jq -e . "$policy" >/dev/null 2>&1; then
        echo "[mlps] read-only policy missing or invalid: $policy (refusing $product)" >&2
        exit 2
    fi
    write_type="$(jq -r '(.write_actions // []) | type' "$policy" 2>/dev/null)" || write_type="invalid"
    svc_type="$(jq -r --arg p "$product" '(.services[$p] // []) | type' "$policy" 2>/dev/null)" || svc_type="invalid"
    if [[ "$write_type" != "array" || "$svc_type" != "array" ]]; then
        echo "[mlps] read-only policy malformed (refusing $product)" >&2
        exit 2
    fi

    for tok in "$@"; do
        if (( expect_value )); then
            expect_value=0
            continue
        fi
        case "$tok" in
            --*=*|-?=*) continue ;;  # value is embedded: --key=value
            -*) expect_value=1; continue ;;  # value is next token
        esac
        if jq -e --arg a "$tok" '(.write_actions // []) | index($a) != null' "$policy" >/dev/null 2>&1; then
            if [[ -n "${MLPS_WRITE_CONFIRMATION:-}" ]]; then
                echo "[mlps] write action $product $tok allowed by MLPS_WRITE_CONFIRMATION" >&2
                action="$tok"
                continue
            fi
            echo "[mlps] write action $product $tok requires explicit user confirmation (MLPS_WRITE_CONFIRMATION)" >&2
            exit 2
        fi
        if jq -e --arg p "$product" --arg a "$tok" '(.services[$p] // []) | index($a) != null' "$policy" >/dev/null 2>&1; then
            action="$tok"
        else
            echo "[mlps] action $product $tok is not in the read-only allowlist" >&2
            exit 2
        fi
    done
    if [[ -z "$action" ]]; then
        echo "[mlps] no allowlisted action found in argv (refusing $product)" >&2
        exit 2
    fi
}

if [ -n "$BASH_VERSION" ]; then
    export -f mlps_policy_scan
    export -f skillopt_init skillopt_log skillopt_is_readonly_action \
              skillopt_extract_error_code skillopt_run_aliyun skillopt_repair_error \
              skillopt_update_runtime skillopt_optimize_params \
              skillopt_cb_reset skillopt_session_init skillopt_trace_start skillopt_trace_span \
              skillopt_trace_span_io skillopt_trace_end
fi
