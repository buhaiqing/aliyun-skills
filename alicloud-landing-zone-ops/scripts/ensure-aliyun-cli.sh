#!/bin/bash
# ensure-aliyun-cli.sh — aliyun CLI 版本 / 治理产品能力 / 插件 自检与自动安装
#
# 为什么需要：`aliyun governance <Api>` 只有在 (a) CLI 版本足够 (b) 产品域存在
# (c) 装了 `aliyun-cli-governance` 插件 三个条件同时成立时才可用；缺任一条
# 的表现都是 `'X' is not a valid api`，容易被误判成"API 不存在"。
#
# 用法：
#   ./ensure-aliyun-cli.sh                 # 只读自检（默认）
#   ./ensure-aliyun-cli.sh --json          # 只读自检，机器可读
#   ./ensure-aliyun-cli.sh --fix           # 缺什么装什么（改机器，需显式开启）
#   ./ensure-aliyun-cli.sh --fix --dry-run # 打印安装计划，不执行
#
# 环境变量：
#   ALIYUN_MIN_VERSION   最低 CLI 版本（默认 3.3.23，仓内基线 AGENTS.md §14.0）
#   ALIYUN_REQUIRED_PLUGINS  需要的插件（空格分隔）
#
# 退出码：0 全部就绪 · 10 CLI 缺失 · 11 版本过低 · 12 治理能力缺失
#         13 插件缺失（未开启 --fix）· 14 安装失败 · 2 用法错误
set -uo pipefail
# 注意：不开 `set -e`。本脚本的职责就是把失败**分级报告**，中途退出会丢掉诊断。

MIN_VERSION="${ALIYUN_MIN_VERSION:-3.3.23}"
REQUIRED_PLUGINS="${ALIYUN_REQUIRED_PLUGINS:-governance resourcemanager config actiontrail cloudsso}"
# 治理能力探针：产品域存在时必须打印该 API 版本
GOVERNANCE_API_VERSION="2021-01-20"

FIX=false
DRY_RUN=false
JSON=false
for arg in "$@"; do
    case "$arg" in
        --fix) FIX=true ;;
        --dry-run) DRY_RUN=true ;;
        --json) JSON=true ;;
        -h|--help) sed -n '2,26p' "$0"; exit 0 ;;
        *) echo "unknown option: $arg" >&2; exit 2 ;;
    esac
done

log() { $JSON || echo "$*" >&2; }
emit() { # key=value 累积到 JSON
    JSON_KV+=("$1")
}

JSON_KV=()

# semver 比较：$1 >= $2
version_ge() {
    local IFS=.
    # shellcheck disable=SC2206
    local a=($1) b=($2)
    local i
    for i in 0 1 2; do
        local x="${a[$i]:-0}" y="${b[$i]:-0}"
        # 去掉可能的后缀（如 3.3.23-beta）
        x="${x%%[!0-9]*}"; y="${y%%[!0-9]*}"
        [ -z "$x" ] && x=0; [ -z "$y" ] && y=0
        if [ "$x" -gt "$y" ]; then return 0; fi
        if [ "$x" -lt "$y" ]; then return 1; fi
    done
    return 0
}

RC=0

# ---------- 1. CLI 是否存在 ----------
if ! command -v aliyun >/dev/null 2>&1; then
    log "[FAIL] CLI_NOT_FOUND  aliyun 不在 PATH 上"
    emit "cli=missing"
    emit "min_version=$MIN_VERSION"
    RC=10
else
    CLI_PATH="$(command -v aliyun)"
    CLI_VERSION="$(aliyun version 2>/dev/null | head -1 | tr -d '[:space:]')"
    CLI_VERSION="${CLI_VERSION#v}"
    emit "cli=present"
    emit "cli_path=$CLI_PATH"
    emit "cli_version=$CLI_VERSION"
    emit "min_version=$MIN_VERSION"
    log "[INFO] cli=$CLI_VERSION path=$CLI_PATH min=$MIN_VERSION"
    if version_ge "$CLI_VERSION" "$MIN_VERSION"; then
        log "[OK]   VERSION_OK"
    else
        log "[FAIL] VERSION_TOO_OLD  $CLI_VERSION < $MIN_VERSION"
        RC=11
    fi
fi

# ---------- 2. 治理能力探针（版本号通过不代表产品域存在） ----------
# 判据对齐 help 的两种真实形态（R-GATE-HAS-TEETH：装了插件走插件版 help，无 Version 行）：
#   旧版内置 help：`ALIBABA_CLOUD_ORIGINAL_PRODUCT_HELP=true aliyun help governance` → 含 `Version: 2021-01-20`
#   插件版 help（默认）：含 `provided by the installed plugin 'aliyun-cli-governance'` 与 `enroll-account` 等命令
# 任一形态命中即判 capable；两者皆无才判 missing（此时才是 CLI 太旧或产品域不存在）。
GOV_CAPABLE=false
if command -v aliyun >/dev/null 2>&1; then
    GOV_HELP="$(aliyun help governance 2>&1)"
    GOV_HELP_ORIG="$(ALIBABA_CLOUD_ORIGINAL_PRODUCT_HELP=true aliyun help governance 2>&1)"
    if printf '%s' "$GOV_HELP_ORIG" | grep -q "Version: $GOVERNANCE_API_VERSION"; then
        GOV_CAPABLE=true
        log "[OK]   GOVERNANCE_CAPABLE api=$GOVERNANCE_API_VERSION (legacy-help)"
        emit "governance=capable"
        emit "governance_help_form=legacy"
    elif printf '%s' "$GOV_HELP" | grep -q "aliyun-cli-governance"; then
        GOV_CAPABLE=true
        log "[OK]   GOVERNANCE_CAPABLE api=$GOVERNANCE_API_VERSION (plugin-help)"
        emit "governance=capable"
        emit "governance_help_form=plugin"
    else
        log "[FAIL] GOVERNANCE_CAPABILITY_MISSING  期望 'Version: $GOVERNANCE_API_VERSION'（legacy-help）或 plugin-help 含 aliyun-cli-governance（升级 CLI / 装插件解决）"
        emit "governance=missing"
        [ "$RC" -eq 0 ] && RC=12
    fi
fi

# ---------- 3. 插件 ----------
MISSING_PLUGINS=()
if command -v aliyun >/dev/null 2>&1; then
    INSTALLED="$(aliyun plugin list 2>/dev/null | awk 'NR>2 {print $1}')"
    for p in $REQUIRED_PLUGINS; do
        if printf '%s\n' "$INSTALLED" | grep -qx "aliyun-cli-$p"; then
            log "[OK]   PLUGIN_OK aliyun-cli-$p"
        else
            MISSING_PLUGINS+=("$p")
            log "[FAIL] PLUGIN_MISSING aliyun-cli-$p"
        fi
    done
fi
emit "missing_plugins=${MISSING_PLUGINS[*]:-}"
[ ${#MISSING_PLUGINS[@]} -gt 0 ] && [ "$RC" -eq 0 ] && RC=13

# ---------- 4. 修复 ----------
install_plan() {
    local os
    os="$(uname -s)"
    if command -v aliyun >/dev/null 2>&1 && version_ge "${CLI_VERSION:-0.0.0}" "$MIN_VERSION"; then
        echo "cli: skip (${CLI_VERSION} >= $MIN_VERSION)"
    elif [ "$os" = "Darwin" ] && command -v brew >/dev/null 2>&1; then
        echo "cli: brew upgrade aliyun-cli || brew install aliyun-cli"
    else
        echo "cli: curl -fsSL https://aliyuncli.alicdn.com/install.sh | bash -s -- --version <stable>"
    fi
    for p in "${MISSING_PLUGINS[@]:-}"; do
        [ -n "$p" ] && echo "plugin: aliyun plugin install --names aliyun-cli-$p"
    done
}

if $FIX && { [ "$RC" -ne 0 ] || [ ${#MISSING_PLUGINS[@]} -gt 0 ]; }; then
    log "[PLAN] 修复计划："
    while IFS= read -r line; do log "       $line"; done < <(install_plan)
    if $DRY_RUN; then
        log "[DRY-RUN] 未执行任何安装"
    else
        # CLI 升级（仅在缺失或过低时）
        if ! command -v aliyun >/dev/null 2>&1 || ! version_ge "${CLI_VERSION:-0.0.0}" "$MIN_VERSION"; then
            if [ "$(uname -s)" = "Darwin" ] && command -v brew >/dev/null 2>&1; then
                log "[EXEC] brew upgrade aliyun-cli || brew install aliyun-cli"
                brew upgrade aliyun-cli >&2 2>/dev/null || brew install aliyun-cli >&2 || { log "[FAIL] INSTALL_CLI_FAILED"; exit 14; }
            else
                log "[EXEC] 官方安装脚本"
                curl -fsSL https://aliyuncli.alicdn.com/install.sh | bash -s >&2 || { log "[FAIL] INSTALL_CLI_FAILED"; exit 14; }
            fi
            log "[INFO] CLI 已安装/升级，重新执行本脚本确认"
            exit 0
        fi
        if [ ${#MISSING_PLUGINS[@]} -gt 0 ]; then
            log "[EXEC] aliyun plugin install --names ${MISSING_PLUGINS[*]}"
            # shellcheck disable=SC2086
            aliyun plugin install --names ${MISSING_PLUGINS[*]} >&2 || { log "[FAIL] INSTALL_PLUGIN_FAILED"; exit 14; }
            # 复算：装完必须真的在列表里
            INSTALLED2="$(aliyun plugin list 2>/dev/null | awk 'NR>2 {print $1}')"
            STILL=()
            for p in "${MISSING_PLUGINS[@]}"; do
                printf '%s\n' "$INSTALLED2" | grep -qx "aliyun-cli-$p" || STILL+=("$p")
            done
            if [ ${#STILL[@]} -gt 0 ]; then
                log "[FAIL] PLUGIN_STILL_MISSING ${STILL[*]}"
                exit 14
            fi
            log "[OK]   PLUGINS_INSTALLED ${MISSING_PLUGINS[*]}"
            RC=0
        fi
    fi
fi

if $JSON; then
    # 组装合法 JSON：key=value → "key":"value"（值里的双引号去掉，避免破坏 JSON）
    _json_body=""
    for _kv in "${JSON_KV[@]}"; do
        _k="${_kv%%=*}"; _v="${_kv#*=}"
        _v="${_v//\"/}"
        [ -n "$_json_body" ] && _json_body="$_json_body,"
        _json_body="$_json_body\"$_k\":\"$_v\""
    done
    printf '{%s}\n' "$_json_body"
fi

if [ "$RC" -ne 0 ]; then
    log "[NEXT] 修复：$0 --fix（或 $0 --fix --dry-run 先看计划）"
fi
exit "$RC"
