#!/bin/bash
# SkillOpt Core Library for alicloud-actiontrail-ops
# Self-repair and dynamic optimization for ActionTrail CLI commands.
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
SKILLOPT_LOG_LABEL="ActionTrail-SkillOpt"
SKILLOPT_SKILL_TAG="alicloud-actiontrail-ops"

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
SKILLOPT_LOG_FILE="${ALIBABA_CLOUD_LOG_DIR:-${_SKILLOPT_LOGS_DIR:-$_SKILLOPT_RUNTIME_ROOT}}/actiontrail-skillopt-$(date +%Y%m%d).log"
SKILLOPT_RUNTIME_DATA="${_SKILLOPT_METRICS_DATA_DIR:-$_SKILLOPT_RUNTIME_ROOT}/actiontrail-skillopt-runtime.json"
# --- End shared core ---
# --- Product overlay: read-only predicate + error-code extraction ---
# Shared core classifies only Describe*/List*/Get*/Query*/Search*/Check* as
# read-only. ActionTrail's primary read APIs are Lookup* (LookupEvents,
# LookupInsightEvents), so the shared predicate would disable repair for them.
skillopt_is_readonly_action() {
    case "$1" in
        Describe*|List*|Get*|Lookup*|Query*|ExecuteQuery|Search*|Check*)
            return 0 ;;
        *)
            return 1 ;;
    esac
}

# Shared core matches "Error code: X"; the aliyun CLI prints "ErrorCode: X"
# (verified on 3.3.23: `ERROR: SDK.ServerError\nErrorCode: TrailNotFoundException`).
# Without this overlay repair never triggers for real CLI failures.
skillopt_extract_error_code() {
    local output="$1"
    local code
    code="$(printf '%s' "$output" | jq -r '.Code // empty' 2>/dev/null || true)"
    if [[ -z "$code" ]]; then
        code="$(printf '%s' "$output" | sed -n 's/.*ErrorCode: *\([A-Za-z0-9_.]*\).*/\1/p' | head -1)"
    fi
    if [[ -z "$code" ]]; then
        code="$(printf '%s' "$output" | sed -n 's/.*Error code: *\([A-Za-z0-9_.]*\).*/\1/p' | head -1)"
    fi
    printf '%s' "$code"
}

# ISO-8601 UTC helpers (GNU date first, BSD date fallback).
_at_iso_to_epoch() {
    local v="$1"
    date -u -d "$v" +%s 2>/dev/null || date -u -j -f "%Y-%m-%dT%H:%M:%SZ" "$v" +%s 2>/dev/null || true
}

# StartTime keeping a <days>-day window that ends at EndTime (or now).
_at_window_start() {
    local days="$1" end_val="${2:-}" end_epoch=""
    [[ -n "$end_val" ]] && end_epoch="$(_at_iso_to_epoch "$end_val")"
    [[ -n "$end_epoch" ]] || end_epoch="$(date -u +%s)"
    local start_epoch=$((end_epoch - days * 86400))
    date -u -d "@$start_epoch" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || \
        date -u -r "$start_epoch" +%Y-%m-%dT%H:%M:%SZ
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
        Throttling.User|Throttling)
            # ActionTrail flow control is per-second; no extra API parameter is
            # valid here (--Period only exists on the SDK-only
            # DescribeTrailDeliveryMetricData and is rejected by the CLI).
            skillopt_log "repair[Throttling]: exponential backoff (no flag injection)"
            local attempt=0 sleep_s
            for sleep_s in "${SKILLOPT_BACKOFF[@]}"; do
                skillopt_log "repair[Throttling]: wait ${sleep_s}s (attempt $((attempt+1)))"
                sleep "$sleep_s"
                if skillopt_run_aliyun "$product" "$action" "${params[@]}"; then
                    skillopt_log "repair[Throttling]: succeeded after ${sleep_s}s"
                    repair_failed=0
                    break
                fi
                attempt=$((attempt + 1))
            done
            ;;

        AnalysisTimeRangeExceeded|InvalidTimeRangeException|InvalidParameterDateOutOfRange|InvalidParameterStartTimeOutOfDate|InvalidParameterStartTimeExceedsCurrent|InvalidParameterStartTime|InvalidParameterEndTime|LookupEventsParameterError|InvalidParameterCombination|InvalidLookupAttributesException|InvalidQueryParameter|InvalidParameterValue|InvalidParameter|InvalidJSON)
            skillopt_log "repair[InvalidParam]: adjust time window or JSON params"

            local window_days=7
            case "$error_code" in
                AnalysisTimeRangeExceeded)               window_days=7 ;;
                InvalidParameterDateOutOfRange)          window_days=30 ;;
                InvalidParameterStartTimeOutOfDate)      window_days=90 ;;
                InvalidParameterStartTimeExceedsCurrent) window_days=1 ;;
                InvalidTimeRangeException|InvalidParameterStartTime|InvalidParameterEndTime) window_days=30 ;;
                LookupEventsParameterError)              window_days=7 ;;
            esac

            local end_val="" has_start=false i
            for ((i=0; i<${#params[@]}; i++)); do
                case "${params[$i]}" in
                    --StartTime) has_start=true ;;
                    --EndTime)   [[ $((i+1)) -lt ${#params[@]} ]] && end_val="${params[$((i+1))]}" ;;
                esac
            done

            local new_params=() skip_next=false modified=false
            if $has_start; then
                local new_start
                new_start="$(_at_window_start "$window_days" "$end_val")"
                for ((i=0; i<${#params[@]}; i++)); do
                    local arg="${params[$i]}"
                    if $skip_next; then skip_next=false; continue; fi
                    if [[ "$arg" == "--StartTime" && $((i+1)) -lt ${#params[@]} ]]; then
                        new_params+=("--StartTime" "$new_start")
                        skip_next=true
                        modified=true
                        skillopt_log "repair[TimeRange]: StartTime ${params[$((i+1))]} → $new_start (${window_days}d window)"
                    else
                        new_params+=("$arg")
                    fi
                done
            else
                # ActionTrail JSON-valued parameters; re-serialize to catch quoting damage.
                local jp=(EventSelectors InsightSelectors)
                for ((i=0; i<${#params[@]}; i++)); do
                    local arg="${params[$i]}"
                    if $skip_next; then skip_next=false; continue; fi
                    local is_json_param=false p
                    for p in "${jp[@]}"; do
                        if [[ "$arg" == "--$p" ]]; then
                            is_json_param=true
                            break
                        fi
                    done
                    if $is_json_param && [[ $((i+1)) -lt ${#params[@]} ]]; then
                        local raw_val="${params[$((i+1))]}" fixed_val
                        fixed_val="$(printf '%s' "$raw_val" | jq -c '.' 2>/dev/null || printf '%s' "$raw_val")"
                        [[ "$raw_val" != "$fixed_val" ]] && modified=true
                        new_params+=("$arg" "$fixed_val")
                        skip_next=true
                    else
                        new_params+=("$arg")
                    fi
                done
            fi

            if $modified; then
                skillopt_log "repair[InvalidParam]: retrying with modified params"
                if skillopt_run_aliyun "$product" "$action" "${new_params[@]}"; then
                    skillopt_log "repair[InvalidParam]: succeeded"
                    repair_failed=0
                fi
            else
                skillopt_log "repair[InvalidParam]: no modification applicable"
            fi
            ;;

        TrailNotFoundException|TrailNotFound)
            # ActionTrail has no ResourceNotFound; the only not-found code is
            # TrailNotFoundException. Verify the trail before a single retry.
            skillopt_log "repair[TrailNotFound]: verify trail exists before retry"
            local trail=""
            for ((i=0; i<${#params[@]}; i++)); do
                case "${params[$i]}" in
                    --Name|--NameList)
                        [[ $((i+1)) -lt ${#params[@]} ]] && trail="${params[$((i+1))]}"
                        ;;
                esac
            done

            if [[ -n "$trail" ]]; then
                skillopt_log "repair[TrailNotFound]: probe DescribeTrails --NameList $trail"
                local probe_seen=false
                if skillopt_run_aliyun "$product" DescribeTrails --NameList "$trail" 2>/dev/null; then
                    [[ "$SKILLOPT_LAST_OUTPUT" == *"$trail"* ]] && probe_seen=true
                fi
                if $probe_seen; then
                    skillopt_log "repair[TrailNotFound]: trail visible, retrying once"
                    if skillopt_run_aliyun "$product" "$action" "${params[@]}"; then
                        repair_failed=0
                    fi
                else
                    skillopt_log "repair[TrailNotFound]: '$trail' not visible to this account/region"
                fi
            else
                skillopt_log "repair[TrailNotFound]: no --Name/--NameList to verify"
            fi
            ;;

        Forbidden|NoPermission)
            skillopt_log "repair[Forbidden]: RAM policy suggestion"
            skillopt_log "HINT: Ensure AK has policy: {\"Action\":[\"actiontrail:*\"],\"Effect\":\"Allow\",\"Resource\":\"*\"}"
            ;;

        NeedServiceLinkedRole)
            skillopt_log "repair[ServiceLinkedRole]: ActionTrail service-linked role missing"
            skillopt_log "HINT: Enable ActionTrail once in the console for this account, then retry"
            ;;

        NeedOssRamAuthorize|NeedSlsRamAuthorize|InsufficientBucketPolicyException|InsufficientSlsPolicyException)
            skillopt_log "repair[DeliveryAuthorize]: delivery target lacks the service role permission"
            skillopt_log "HINT: Grant the ActionTrail service role write access to the OSS bucket / SLS project, then retry"
            ;;

        ConnectionTimeout|ConnectTimeout|InternalError|InternalFailure|InternalServerError|ServiceUnavailable)
            # No valid CLI timeout flag exists (--Timeout is rejected with exit 2).
            skillopt_log "repair[Transient]: retrying once without flag injection"
            if skillopt_run_aliyun "$product" "$action" "${params[@]}"; then
                repair_failed=0
            fi
            ;;

        MaximumNumberOfTrailsExceededException|MaximumNumberOfDeliveryHistoryJobsExceededException|MaximumNumberOfOrganizationTrailExceeded|QuotaExceeded)
            skillopt_log "repair[Quota]: $error_code — delete an unused trail/job first; no automatic retry"
            ;;

        TrailAlreadyExistsException)
            skillopt_log "repair[TrailExists]: trail already exists; use UpdateTrail instead of CreateTrail"
            ;;

        InvalidAction|InvalidAcceptLanguage|IncompleteSignature)
            skillopt_log "repair[Request]: $error_code — check API name, AcceptLanguage, and signature/clock skew"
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

    skillopt_log "optimize: $product $action (${#SKILLOPT_PARAMS[@]} params)"

    local runtime_data='{}'
    [[ -f "$SKILLOPT_RUNTIME_DATA" ]] && \
        runtime_data="$(jq '.' "$SKILLOPT_RUNTIME_DATA" 2>/dev/null || echo '{}')"

    local error_rate query_count
    error_rate="$(printf '%s' "$runtime_data" | jq -r '.error_rate // 0')"
    query_count="$(printf '%s' "$runtime_data" | jq -r '.query_count // 0')"

    if awk "BEGIN { exit !($error_rate > 5) }" 2>/dev/null; then
        if [[ $SKILLOPT_RETRIES -lt 6 ]]; then
            SKILLOPT_RETRIES=$((SKILLOPT_RETRIES + 1))
            skillopt_log "optimize: error_rate=${error_rate}% → retries=$SKILLOPT_RETRIES"
        else
            skillopt_log "optimize: error_rate=${error_rate}% (retries capped at $SKILLOPT_RETRIES)"
        fi
    fi

    if awk "BEGIN { exit !($query_count > 1000) }" 2>/dev/null; then
        # Never inject flags: ActionTrail's CLI rejects unknown parameters (exit 2).
        skillopt_log "optimize: high query_count=${query_count} → narrow the time window at the call site"
    fi
}


if [ -n "$BASH_VERSION" ]; then
    export -f skillopt_init skillopt_log skillopt_is_readonly_action \
              skillopt_extract_error_code skillopt_run_aliyun skillopt_repair_error \
              skillopt_update_runtime skillopt_optimize_params \
              skillopt_cb_reset skillopt_session_init skillopt_trace_start skillopt_trace_span \
              skillopt_trace_span_io skillopt_trace_end
fi
