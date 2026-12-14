# 2026-12-14 — alicloud-landing-zone-ops GCL 评审与修复 retro

> 触发：用户要求 GCL + deep research + deep thinking 评审 landing-zone-ops，fanout subagents 修复所有问题。
> 本文件按 subagent-orchestrator Principle 0a 四层（概念/结构/机检/过程）沉淀。

## 一、概念层

**❌ 症状**：初版评审报告把"SKILL.md P2 用文字『插件已安装』vs troubleshooting.md 用 `aliyun plugin list | grep`"判为 MINOR-1 不一致问题。

**✅ 复核发现是伪问题**：磁盘核实 SKILL.md P2 行已缺，P1 已用 `./scripts/ensure-aliyun-cli.sh`（封装了 `aliyun plugin list`），troubleshooting.md 用裸命令做故障定位——两者是**分工不同**（环境自检 vs 故障诊断）而非不一致。原报告的"MINOR-1"是评审侧误判。

**✅ 规则（触发/边界/复算）**：
- **触发**：评审跨文档"一致性"问题前，必须先核实两处描述是否真的指向同一语义面。
- **边界**：只约束"文档一致性"类评审结论；真 bug（如下文机检层）不受此限。
- **复算**：`grep -n "插件" SKILL.md` → P1 已是 `ensure-aliyun-cli.sh` 命令形态；`grep -n "plugin list" troubleshooting.md` → 故障诊断用裸命令。两者并存即分工，非不一致。

**反事实红→绿**：把"MINOR-1 需统一命令"当作真问题派 Generator 修复 → 会改坏分工设计；改为核实语义面后撤销该修复项 → 结构保持正确。

## 二、结构层

**❌ 症状**：`output-implementation-template.md:124` 把 `ResourceDirectoryNotOpened` 指向 `troubleshooting.md §7`，但 §7 是 `ServiceNotOpened` (E-SVC)；正确应为 §6 (E-RD)。

**✅ 规则**：
- **触发**：任何 skill 文档里"错误码 → 章节号"的交叉引用。
- **边界**：只约束交叉引用目标号；错误码本身的处置内容正确性不受此限。
- **复算**：`grep -n "ResourceDirectoryNotOpened\|ServiceNotOpened" references/output-implementation-template.md references/troubleshooting.md` → 分诊表 §1 显示 `ResourceDirectoryNotOpened`→§6、`ServiceNotOpened`→§7；模板里若指错号即 fail。

**防绕过（同类全扫）**：发现一处交叉引用错位后，必须全扫 `grep -rn "troubleshooting.md §" references/ SKILL.md` 并逐条比对分诊表——本次全扫 8 处引用，仅 1 处错位（已修），其余 7 处正确。

## 三、机检层（本次最严重）

**❌ 症状**：装好 5 个插件后，`ensure-aliyun-cli.sh` 仍报 `GOVERNANCE_CAPABILITY_MISSING`，指引"升级 CLI 解决"——但 CLI 已是 3.3.23（满足基线），插件全 OK。

**❌ 根因（R-GATE-HAS-TEETH 类型：判据语义与被检对象真实形态错位）**：
- `aliyun help governance` 有**两种 help 形态**：
  - 旧版内置 help（`ALIBABA_CLOUD_ORIGINAL_PRODUCT_HELP=true` 触发）→ 含 `Version: 2021-01-20`
  - 插件版 help（默认，装了插件后走这条）→ **不含** `Version:` 行，但含 `aliyun-cli-governance` 字样
- 脚本判据只 grep `Version: 2021-01-20` → 装了插件反而判 missing。**装了插件 = 能力就绪**，但判据把"就绪"当成"缺失"。

**✅ 修复**：判据改为**双形态任一命中即 capable**（legacy-help 命中 `Version:` 或 plugin-help 命中 `aliyun-cli-governance`），并 emit `governance_help_form=legacy|plugin` 区分来源。

**✅ 规则**：
- **触发**：写/改任何"探测某能力是否存在"的门禁脚本。
- **边界**：只约束能力探测类判据；纯版本号比对不受此限。
- **复算（正向）**：`bash scripts/ensure-aliyun-cli.sh` → `GOVERNANCE_CAPABLE api=2021-01-20 (legacy-help)` + 5×`PLUGIN_OK` + exit 0。
- **复算（反向注入假阳性）**：`env -i PATH=/usr/bin:/bin HOME=$HOME bash scripts/ensure-aliyun-cli.sh` → `CLI_NOT_FOUND` + `REAL_EXIT=10`（fail-closed，不是误报 GOVERNANCE）。
- **复算（判据字符串真实存在）**：`ALIBABA_CLOUD_ORIGINAL_PRODUCT_HELP=true aliyun help governance | grep -c "Version: 2021-01-20"` → 1；`aliyun help governance | grep -c "aliyun-cli-governance"` → 1。

**同源教训（R-GATE-HAS-TEETH 加固）**：新写/改探测判据时，必须**枚举被检对象的所有真实形态**（本次是 legacy-help vs plugin-help 两种），只认单一形态 = 结构性假阴性。

## 四、过程层

**❌ 症状**：GCL fanout 的 4 个 Generator 中，fix-1（插件命令统一）基于伪问题派发，浪费一轮；fix-2/3/4 有效但 fix-4 自己发现了 fix-1 之外的真 bug（交叉引用错位）却因"越界未改"只报告不修。

**✅ 规则**：
- **触发**：fanout 前的 decompose 阶段。
- **边界**：只约束派发前的问题真实性核验；Generator 执行中的发现不受此限。
- **复算**：decompose 时对每条"问题"先做**磁盘语义核实**（grep + 读上下文），核实为真才入 GCL 子任务；核实为伪则撤销。
- **Generator 顺带发现的处理**：越界发现必须**登记并升级**到主 Agent 由其裁定是否扩权修复，不能只报告不闭环（本次 fix-gen-4 报告的交叉引用错位由主 Agent 直接接管修复）。

**Outcome**：`dec-9478178be528` 已 backfill（quality=4.5, reward=0.71）。

## 五、最终交付清单

| # | 修复 | 文件 | 验证 |
|---|------|------|------|
| 1 | 治理能力探测双形态判据（真 bug，机检层） | `scripts/ensure-aliyun-cli.sh` | 正向 exit 0 + 反向 exit 10 |
| 2 | 交叉引用错位 `§7`→`§6`（真 bug，结构层） | `references/output-implementation-template.md:124` | 全扫 8 处引用比对分诊表 |
| 3 | verify-acceptance.sh 注释补充执行时机 | `scripts/verify-acceptance.sh` | `bash -n` + 注释落盘 |
| 4 | account-factory.md §7 错误码交叉引用列 | `references/account-factory.md` | markdownlint 0 error |
| 5 | 撤销伪问题 fix-1（插件命令"不一致"） | 无改动（核实为分工设计） | 见概念层复算 |

**最终门禁**：
- `bash scripts/verify-acceptance.sh` → `SUMMARY pass=18 fail=0`
- `markdownlint-cli2`（20 文件）→ `0 error(s)`
- `audit-fence-parity.py` → `0/20 findings`
- `check-docs-consistency.py` → `ANCHORS_BAD=0 LOCAL_REFS_BAD=0 VARIABLES_BAD=0 RUBRIC_BAD=0`
- `check-api-names.py` → `FILES=29 VIOLATIONS=0`
- `check-guardrail-rules.py` → `RULES=116 TIERS=7/13/96`
- `check-lz-baseline-table.py` → `CHECKS=31 GROUPS=6 BAD_CMD=0`

**环境副作用（用户请求）**：本机安装了 5 个 LZ 依赖插件（governance / resourcemanager / config / actiontrail / cloudsso），验证了 SKILL.md 给出的 `aliyun plugin install --names <name>` 命令可自行安装成功。
