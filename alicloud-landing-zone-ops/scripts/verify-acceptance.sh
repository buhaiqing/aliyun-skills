#!/bin/bash
# verify-acceptance.sh — 一次跑完 spec 的 A1–A17 + A19–A25 验收项（共 25 项；可复算，供 CI / 交付前自检）
#   注：spec 的 A18 指「全部验收一次跑完」这一元验收本身，不单独对应 chk 行；
#   A8 拆为 A8a（围栏配对）/ A8b（markdownlint）两个子项，故 chk 行合计 25。
#
# 设计：每项只判断"通过/不通过"，不打印中间过程；失败项把复算命令打出来。
# 退出码：0 全通过 · 1 有失败项
#
# 独立检查脚本的执行时机（本脚本只跑静态门禁；这两个还要在交付流程中单独跑）：
#   check-cgc-api-coverage.py   治理域 19 API + 参数名/枚举值白名单。
#     · 静态门禁：本脚本 A1（离线比对内置基线与 references/api-sdk-usage.md）。
#     · 交付前/CI 实时：加 --api-docs <file> 与官方元数据比对；文档 API 表变更后必须重跑。
#   check-deliverable-contract.py   LZ 评估/实施双文档交付契约 R1–R11。
#     · 静态门禁：本脚本 A24 只跑 --self-test（反例注入自证）。
#     · 生成交付文档后（SKILL.md M6）：对真实产物跑
#       `python3 scripts/check-deliverable-contract.py --assessment <a> --implementation <i>`
#       且 exit 0 才可交付；A24 通过不代表真实文档已过契约。
set -uo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(dirname "$SCRIPT_DIR")"
REPO="$(cd "$SKILL_DIR/.." && pwd)"
cd "$REPO" || exit 2

pass=0; fail=0; failed_items=()

chk() { # chk <id> <描述> <命令>  —— 命令 exit 0 视为通过
    local id="$1" desc="$2"; shift 2
    if "$@" >/tmp/acc-$id.log 2>&1; then
        printf 'PASS  %-4s %s\n' "$id" "$desc"; pass=$((pass+1))
    else
        printf 'FAIL  %-4s %s  ⇒ 复算: %s\n' "$id" "$desc" "$*"; fail=$((fail+1)); failed_items+=("$id")
    fi
}

# A1 19 个 API 一致 + 参数名/枚举值白名单（fail-closed：必须出现 PARAM_CHECK=ok）
chk A1 "治理域 19 API 覆盖 + 参数/枚举白名单（两脚本各司其职）" bash -c "python3 $SKILL_DIR/scripts/check-cgc-api-coverage.py | grep -q 'MISSING=0 EXTRA=0 UNKNOWN_CALLS=0' && python3 $SKILL_DIR/scripts/check-api-names.py | grep -q 'VIOLATIONS=0'"

# A2 5 蓝图 + 13 搭建项且每项带档位
chk A2 "5 蓝图 / 13 搭建项 / 档位齐全" bash -c '
  f=alicloud-landing-zone-ops/references/blueprints-and-build-items.md
  b=$(grep -cE "^\| \`(standard|standard-cen|cloud-native|finance|medical)\` " $f)
  i=$(grep -cE "^\| (资源规划|身份权限|合规审计|财务|网络|运维) \|" $f)
  bad=$(grep -E "^\| (资源规划|身份权限|合规审计|财务|网络|运维) \|" $f | grep -vcE "必选|推荐|可选")
  [ "$b" -eq 5 ] && [ "$i" -eq 13 ] && [ "$bad" -eq 0 ]'

# A3 116 条防护规则与三档分布
chk A3 "防护规则 116（7/13/96）" python3 "$SKILL_DIR/scripts/check-guardrail-rules.py"

# A4 M1–M5 五段 + M0 主入口
chk A4 "M1–M5 五段 + M0" bash -c '
  s=alicloud-landing-zone-ops/SKILL.md
  [ "$(grep -c "^### M[1-5] " $s)" -eq 5 ] && [ "$(grep -c "^### M0 " $s)" -eq 1 ]'

# A5 基线断言 ≥25 且结构合规
chk A5 "基线断言表 ≥25 且可执行" python3 "$SKILL_DIR/scripts/check-lz-baseline-table.py"

# A6 破坏性面进 Safety Gates + user_confirmation
chk A6 "破坏性 op 隔离与确认字段" bash -c '
  s=alicloud-landing-zone-ops/SKILL.md
  grep -q DecommissionGovernance $s && grep -q user_confirmation $s && grep -q DeleteAccountFactoryBaseline $s'

# A7 仓库 wrapper-first 门禁
chk A7 "wrapper-first 文档门禁" bash -c 'bash scripts/validate-wrapper-first-docs.sh | tail -1 | grep -q "0 FAIL"'

# A8 围栏 + markdownlint
chk A8a "围栏配对与 JSON 块" python3 scripts/audit-fence-parity.py alicloud-landing-zone-ops
chk A8b "markdownlint 0 error" npx --no-install markdownlint-cli2 "alicloud-landing-zone-ops/**/*.md"

# A9 脚本语法 + wrapper 契约（dry-run / 非法 ApiName / 插件缺失）
chk A9 "脚本语法与 wrapper 三态退出码" bash -c '
  bash -n alicloud-landing-zone-ops/scripts/*.sh || exit 1
  w=alicloud-landing-zone-ops/scripts/landing-zone-harness-wrapper.sh
  bash $w --dry-run GetGovernanceServiceStatus >/dev/null 2>&1; [ $? -eq 0 ] || exit 1
  bash $w getStatus >/dev/null 2>&1; [ $? -eq 2 ] || exit 1'

# A24 交付契约 validator 自证（含反例注入）——原误标为 A10，与 spec 的 GCL 4 维 A10 撞号
chk A24 "交付契约 R1–R11 + 注入反例" bash -c 'python3 alicloud-landing-zone-ops/scripts/check-deliverable-contract.py --self-test 2>&1 | tail -1 | grep -q "PASS"'

# A10 GCL Critic 4 维盲评战绩（Correctness/Safety/Traceability/Spec Compliance）
#     证据必须是**独立 Critic** 落盘的 JSON；缺文件或缺维度 ⇒ fail-closed（不静默当通过）
chk A10 "GCL 4 维盲评战绩（critic-scores JSON）" python3 "$SKILL_DIR/scripts/check-critic-scores.py"

# A11 云 SSO 并入 ram-ops
chk A11 "云 SSO 归 ram-ops（无悬空委派）" bash -c '
  [ "$(grep -c cloudsso alicloud-ram-ops/SKILL.md)" -ge 3 ] && \
  [ "$(grep -c cloudsso-ops alicloud-ram-ops/SKILL.md)" -eq 0 ] && \
  [ "$(grep -c "" alicloud-ram-ops/references/cloudsso-multi-account.md)" -ge 60 ]'

# A12 ram wrapper 支持 cloudsso（注入地域级 endpoint）
chk A12 "ram wrapper cloudsso 分支" bash -c '
  bash -n alicloud-ram-ops/scripts/ram-harness-wrapper.sh || exit 1
  bash -x alicloud-ram-ops/scripts/ram-harness-wrapper.sh cloudsso ListDirectories 2>&1 | grep -q "cloudsso\..*\.aliyuncs\.com"'

# A13 actiontrail 多账号投递
chk A13 "actiontrail 多账号投递补全" bash -c '
  grep -q IsOrganizationTrail alicloud-actiontrail-ops/SKILL.md && \
  grep -q landingzone-enterprise alicloud-actiontrail-ops/references/multi-account-delivery.md'

# A14 config 账号组 + LZ 护栏
chk A14 "config 账号组与 116 条护栏语义" bash -c '
  [ "$(grep -cE "Aggregator|账号组" alicloud-config-ops/SKILL.md)" -ge 3 ] && \
  grep -q 116 alicloud-config-ops/references/aggregator-and-lz-guardrails.md && \
  grep -qE "不能关闭|不可关闭" alicloud-config-ops/references/aggregator-and-lz-guardrails.md'

# A16 文档里出现的所有 aliyun <product> <Api> 都真实存在（委托产品域的名字白名单）
chk A16 "API/参数/枚举白名单（本 skill + 被改动的 3 个 skill）" bash -c "python3 $SKILL_DIR/scripts/check-api-names.py && python3 $SKILL_DIR/scripts/check-api-names.py --paths alicloud-ram-ops alicloud-actiontrail-ops alicloud-config-ops"

# A17 文档内部一致性（锚点 / GCL 模板变量 / rubric 阈值）
chk A17 "锚点 + 模板变量 + rubric 阈值一致性" python3 "$SKILL_DIR/scripts/check-docs-consistency.py"

# A21 SKILL.md 尺寸/ token 声称值与实测一致（tiktoken；±10%）
chk A21 "SKILL.md token 声称值 vs 实测（含 3 次注入自证）" bash -c "python3 $SKILL_DIR/scripts/check-doc-budget.py >/dev/null && python3 $SKILL_DIR/scripts/check-doc-budget.py --self-test | tail -1 | grep -q PASS"

# A22 元数据时效（过期=真失败，非仅打印）+ 边界自证
chk A22 "api-meta 时效门禁 + 边界自证 7 条（含 refresh 往返）" bash -c "python3 $SKILL_DIR/scripts/check-api-names.py >/dev/null && python3 $SKILL_DIR/scripts/check-api-names.py --self-test-meta | tail -1 | grep -q PASS"

# A23 门禁有牙：8 例真实破坏注入必须全 KILLED（副本隔离，真实文件零写入）
chk A23 "门禁有牙自证（8 例注入全 KILLED）" bash -c "python3 $SKILL_DIR/scripts/verify-gate-teeth.py | tail -1 | grep -q 'killed=8/8'"

# A25 teeth harness 并发安全回归：两实例并发 / 真实目录零写入 / 门禁保真
chk A25 "verify-gate-teeth 并发安全回归（4 例）" python3 "$SKILL_DIR/scripts/verify-gate-teeth_concurrency_test.py"

# A19 CLI 命令在插件里真实存在（kebab-case；config 账号组无 CLI）
chk A19 "CLI 命令面（5 个产品域）" python3 "$SKILL_DIR/scripts/check-cli-surface.py"

# A20 治理命令 dry-run 冒烟（真实参数解析 + 动作映射 + 地域端点；不发网络）
chk A20 "文档内治理命令全量 --cli-dry-run（99 条）+ 2 条反例" bash -c "python3 $SKILL_DIR/scripts/check-cli-dryrun.py | head -1 | grep -q 'FAILURES=0' && python3 $SKILL_DIR/scripts/check-cli-dryrun.py --self-test | tail -1 | grep -q PASS"

# A15 全仓结构门禁不回归
chk A15 "全仓 skill 结构门禁 0 失败" bash -c 'python3 scripts/validate_all_skills.py | tail -3 | grep -q "Failed: 0"'

echo
echo "SUMMARY pass=$pass fail=$fail"
[ "$fail" -eq 0 ] || { echo "FAILED: ${failed_items[*]}"; exit 1; }
exit 0
