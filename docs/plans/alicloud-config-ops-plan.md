# PLAN — alicloud-config-ops

> 对应 SPEC：`docs/specs/alicloud-config-ops.md`
> 执行纪律：TDD（先写可验证的期望/评测用例，再写文档与脚本）· GCL（Generator ↔ Critic）· 每阶段验证后再进入下一阶段。

---

## 1. 任务总览

| # | 任务 | 产出 | 依赖 | 优先级 |
|---|------|------|------|--------|
| T1 | 脚手架 + wrapper 链 | `scripts/{config-harness-wrapper.sh,config-skillopt-wrapper.sh,harness-lib.sh}` | — | P0 |
| T2 | `SKILL.md` | 主入口、Runtime Rules、执行流程、Safety Gate | T1 | P0 |
| T3 | 核心 references | `core-concepts.md`、`api-sdk-usage.md`、`cli-usage.md` | T2 | P0 |
| T4 | 运维 references | `troubleshooting.md`、`integration.md`、`monitoring.md`、`well-architected-assessment.md`、`prompt-examples.md` | T2 | P0 |
| T5 | 资产 + GCL | `assets/eval_queries.json`、`assets/example-config.yaml`、`references/rubric.md`、`references/prompt-templates.md` | T2,T3,T4 | P0 |
| T6 | 验证与 GCL 评审 | validator/markdownlint/JSON/链接/Critic 结论 | T1–T5 | P0 |
| T7 | 复利登记 | `SKILL-MATRIX.md`、`TODO.md`、`docs/ARCHITECTURE.md` 决策 | T6 | P1 |

并行边界：T3 与 T4 文件互不相交，可并行；T5 依赖 T2–T4 的占位符命名；T1 可先于 T2 并行。

---

## 2. 任务分解

### T1 脚手架 + wrapper 链
- 创建 `alicloud-config-ops/{references,assets,scripts}`。
- 复制 `alicloud-sas-ops/scripts/harness-lib.sh` → 改产品标签 `CONFIG-SkillOpt`、`alicloud-config-ops`、RAM 提示 `config:*`、错误分类保留通用分支。
- 写 `config-harness-wrapper.sh`：source `harness-lib.sh`，`PRODUCT=config`，`skillopt_wrap "$PRODUCT" "$SUBCMD" "$@"`。
- 写 `config-skillopt-wrapper.sh`：校验 canonical wrapper 存在后 `exec`。
- 验证：`bash -n` 三个脚本；`_SKILLOPT_SKIP_WRAPPER_CHECK=1 ./scripts/config-harness-wrapper.sh --help` 不因语法失败。

### T2 SKILL.md
- frontmatter：`name: alicloud-config-ops`；description 以 "Use when..." 开头，覆盖 配置审计/Cloud Config/合规审计/资源清单/配置时间线/合规规则；排除 billing/RAM/ActionTrail/SAS。
- 章节顺序遵循模板：Overview → CLI applicability → Product Skill Mission → Runtime Rules（含 `EXECUTION MANDATORY RULE` 块）→ Five Core Standards → Well-Architected Framework Integration → Trigger & Scope → Delegation Rules → Variable Convention → API and Response Conventions → Quick Start → Capabilities at a Glance → Execution Flows → Failure Recovery Reference → Reference Directory → Operational Best Practices → Token Efficiency → Quality Gate (GCL) → Changelog → See Also。
- Execution Flows（先只读，后有副作用）：
  1. 资源清单分页
  2. 单资源详情 + 配置时间线
  3. 规则列表/详情 + 合规统计
  4. 单次规则评估（有副作用，确认门）
  5. 启停规则（有副作用，确认门）
  6. 删除规则（破坏性，双确认 + GCL）
- Safety Gate 表：op / 风险 / 确认要求 / 回滚或不可逆说明。
- 每个 op：Pre-flight → CLI → （JIT SDK fallback 仅在 2020-09-07 特性）→ Validation → Failure Recovery。
- 验证：`EXECUTION MANDATORY RULE`、`harness-wrapper`、`skillopt-wrapper` 三字面量存在；无破坏性 op 出现在示例。

### T3 核心 references
- `core-concepts.md`：产品模型图、概念表、10 分钟窗口、10 年留存、账号组、合规包、限制表、与其他产品边界（标注推断）。
- `api-sdk-usage.md`：2019-01-08 op 分组表、主 op 参数、返回字段、分页、JSON path 集中块、2020-09-07 仅 SDK。
- `cli-usage.md`：安装/验证、`aliyun config <Op>`、参数格式、deprecated 警告、CLI 覆盖缺口。
- 验证：每个 op 名都出现在 `aliyun config --help`。

### T4 运维 references
- `troubleshooting.md`：≥10 真实错误码（表格：码 / HTTP / 原因 / 动作），诊断顺序，HALT vs Retry 矩阵，RAM 权限参考。
- `integration.md`：环境变量、`.env` 加载、JIT Go SDK（2020-09-07）、wrapper 说明、输出捕获。
- `monitoring.md`：资源配置投递（SLS/OSS/MNS）、EventBridge 不合规事件、CloudMonitor 集成；明确配置审计没有自建 CMS 指标。
- `well-architected-assessment.md`：五支柱映射（安全/可靠/性能/成本/运营）。
- `prompt-examples.md`：10–15 条只读为主的可复制示例。
- 验证：错误码均能在 API 文档错误码表中找到。

### T5 资产 + GCL
- `assets/eval_queries.json`：20 条，10 true / 10 false；false 覆盖账单、RAM、ActionTrail、SAS、WAF、ECS 创建、KMS、RDS。
- `assets/example-config.yaml`：`vars:`（region_id、resource_type、rule_id、page_size）+ `delivery_channel:`（sls/oss/mns 三类，含注释）。
- `references/rubric.md`：frontmatter（skill、api、cli_applicability、gcl_level: required、max_iter: 2、rubric_version "1.0.0"、references）；维度 1–5 + Safety=0 ABORT + per-op 子规则。
- `references/prompt-templates.md`：Generator 模板、Critic 模板、Critic Test & Regression Assessment 段、输出严格 JSON。
- 验证：JSON/YAML 可解析；rubric 与 SKILL.md 的 classification/max_iter 一致。

### T6 验证与 GCL 评审
- `bash scripts/validate-wrapper-first-docs.sh`（仓库根）→ PASS。
- `npx markdownlint-cli2 "alicloud-config-ops/SKILL.md"` → 0 error。
- `python3 -m json.tool` eval queries；YAML 解析。
- 占位符完整性：`grep -nE '\{\{[^}]*$|\{\{[^}]*\}?[^}]*$'`。
- 链接检查：所有相对链接存在。
- Critic（独立 reviewer subagent）按 rubric 盲评 → 记录 verdict；问题修复后重评，最多 2 轮。
- `bash scripts/skill-change-critic-gate.sh classify → template → verify --run`。

### T7 复利登记
- `SKILL-MATRIX.md` 新增行。
- `TODO.md` 记录完成项与后续（如 2020-09-07 高级能力、账号组 SDK 流程）。
- `docs/ARCHITECTURE.md` 决策表：CLI 版本选型理由。
- 验证：`python3 scripts/gen_skill_matrix.py check`（若脚本支持）。

---

## 3. 依赖关系

```mermaid
flowchart LR
  T1[T1 wrappers] --> T2[T2 SKILL.md]
  T2 --> T3[T3 core refs]
  T2 --> T4[T4 ops refs]
  T3 --> T5[T5 assets+GCL]
  T4 --> T5
  T5 --> T6[T6 verify/GCL]
  T6 --> T7[T7 compound]
```

---

## 4. 风险与缓解

| 风险 | 缓解 |
|---|---|
| 编造 API 参数/字段 | 只用 `--help` 与官方 API 页核实；未核实标 UNVERIFIED 或省略 |
| 把 2020-09-07 的能力写成 CLI 命令 | 明确标注 SDK/OpenAPI only，并在 CLI 覆盖缺口表中列出 |
| 破坏性操作示例 | Worked Example 只用只读；删除流程单独 Safety Gate |
| 子 Agent 产物风格漂移 | SPEC 固定文件清单、章节、错误码与占位符；统一 Critic 评审 |
| wrapper 与共享核心版本漂移 | harness-lib 从已通过 gate 的 sas 复制，只改产品常量 |

---

## 5. 里程碑

| 里程碑 | 交付物 | 验证 |
|---|---|---|
| M1 | T1+T2 | validator 通过 |
| M2 | T3+T4 | op/错误码对照 |
| M3 | T5 | JSON/YAML 解析 + GCL 字段一致 |
| M4 | T6 | markdownlint 0 error + Critic PASS |
| M5 | T7 | matrix/TODO 登记 |
