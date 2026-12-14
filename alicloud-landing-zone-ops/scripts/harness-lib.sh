#!/bin/bash
# alicloud-landing-zone-ops — harness library loader
#
# 单点来源：真正的实现在 alicloud-runtime-harness-ops/scripts/（invocation trace、重试、
# 自修复、Langfuse）。本文件只做「定位 + 加载 + 初始化」，不复制逻辑 —— 避免出现
# 第二套 skillopt_run_aliyun。
#
# 注意 1：core lib 内部有 `set -u` 不安全的引用（实测 skillopt_init 在 nounset 下静默
#         终止调用方 shell），所以加载与初始化期间临时关闭 nounset，结束后按原状态恢复。
# 注意 2：初始化失败只降级（无 trace 直调），不阻断 wrapper —— 与 §15.8「trace 缺失可
#         见但不静默失败」一致。
set -uo pipefail

_SKILLOPT_LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_SKILLOPT_SKILL_ROOT="$(dirname "$_SKILLOPT_LIB_DIR")"
SKILLOPT_REPORT=false
SKILLOPT_SKILL_TAG="alicloud-landing-zone-ops"
SKILLOPT_LOG_LABEL="LandingZone-SkillOpt"
SKILLOPT_CB_ENABLED=false
SKILLOPT_CORE_LOADED=false

_CORE_DIR="$_SKILLOPT_LIB_DIR/../../alicloud-runtime-harness-ops/scripts"
_LEGACY_DIR="$_SKILLOPT_LIB_DIR/../../alicloud-skillopt-ops/scripts"

_nounset_was_on() { case "$-" in *u*) return 0 ;; *) return 1 ;; esac; }
_nounset_restore() { if [ "$1" = "on" ]; then set -u; fi; }

_skillopt_source_core() {
    local dir="$1"
    if [ -f "$dir/harness-paths.sh" ] && [ -f "$dir/harness-core-lib.sh" ]; then
        # shellcheck source=/dev/null
        source "$dir/harness-paths.sh" && source "$dir/harness-core-lib.sh"
        return $?
    fi
    if [ -f "$dir/skillopt-paths.sh" ] && [ -f "$dir/skillopt-core-lib.sh" ]; then
        # shellcheck source=/dev/null
        source "$dir/skillopt-paths.sh" && source "$dir/skillopt-core-lib.sh"
        return $?
    fi
    return 1
}

_NS_WAS="$(_nounset_was_on && echo on || echo off)"
set +u
_loaded=false
if _skillopt_source_core "$_CORE_DIR"; then
    _loaded=true
elif _skillopt_source_core "$_LEGACY_DIR"; then
    _loaded=true
fi

if $_loaded; then
    SKILLOPT_CORE_LOADED=true
    # 日志落盘：core lib 的 skillopt_log 无条件重定向到 $SKILLOPT_LOG_FILE，
    # 为空时会报 `: No such file or directory`，所以先给一个真实路径。
    if [ -z "${SKILLOPT_LOG_FILE:-}" ]; then
        _skillopt_log_dir="${_SKILLOPT_LOGS_DIR:-$_SKILLOPT_SKILL_ROOT/.runtime/logs}"
        mkdir -p "$_skillopt_log_dir" 2>/dev/null || _skillopt_log_dir="/dev/null"
        SKILLOPT_LOG_FILE="$_skillopt_log_dir/wrapper.log"
    fi
    # 初始化失败不阻断：只意味着本轮没有 session/trace 目录
    if ! skillopt_init "alicloud-landing-zone-ops" "alicloud-landing-zone-ops"; then
        echo "[WARN] skillopt_init failed — continuing without harness session state" >&2
    fi
fi
_nounset_restore "$_NS_WAS"

if ! $SKILLOPT_CORE_LOADED; then
    echo "[WARN] runtime-harness core lib not found (looked in $_CORE_DIR and $_LEGACY_DIR)" >&2
    echo "[WARN] falling back to direct aliyun CLI — invocation block will be absent" >&2

    # 降级实现：只保证 wrapper 契约可用（不发 trace，不改调用行为）
    skillopt_wrap() {
        local product="$1"; shift
        local action="$1"; shift
        echo "[Wrapper-fallback] aliyun $product $action" >&2
        aliyun "$product" "$action" "$@"
    }
fi
