---
name: alicloud-landing-zone-ops
description: >-
  Landing Zone 落地与治理编排（阿里云云治理中心 CGC / 云治理 governance）。用
  Landing Zone 蓝图搭建多账号骨架（资源目录资源夹 Core/Applications、核心账号
  日志/安全/共享服务/财务、RS 财务托管），配置 116 条配置审计防护规则、统一投递
  ActionTrail/Config 审计日志到日志账号（多账号跟踪 landingzone-enterprise、账号组
  enterprise），用账号工厂（账号基线 + EnrollAccount）批量生产合规账号，用云 SSO
  统一身份权限，用治理成熟度检测（RunEvaluation）拿五大支柱评分并出报告，
  并对建成后的 Landing Zone 做基线巡检与漂移检查。用户提到 "Landing Zone"、
  "LZ"、"上云框架"、"多账号架构"、"资源目录搭建"、"账号工厂"、"账号基线"、
  "防护规则"、"合规护栏"、"审计日志统一投递"、"治理成熟度"、"云治理中心"、
  "CGC"、"governance"、"guest account vending"、"blueprint" 时使用。
  NOT for 单个产品资源 CRUD（转 ecs-ops/rds-ops 等）、纯账单分析（billing-ops）、
  等保条款预检（mlps-assessment-ops）、跨产品健康巡检建议（advisor-ops）。
license: MIT
compatibility: >-
  Official Alibaba Cloud CLI (`aliyun` >= 3.3.23) with product plugin
  `aliyun-cli-governance` for the full Governance 2021-01-20 API surface; Go 1.21+
  runtime (JIT SDK fallback); valid credentials for the Resource Directory
  management account (or a member with delegated admin); network access to
  regional endpoint `governance.<region>.aliyuncs.com`. Root/permission scope: the management
  account must hold ResourceDirectoryFullAccess-equivalent permissions.
metadata:
  author: alicloud
  version: "1.0.0"
  last_updated: "2026-12-14"
  runtime: Harness AI Agent, Claude Code, Cursor, or compatible Agent runtimes
  go_version_minimum: "1.21"
  type: orchestration-plus-product
  cli_applicability: dual-path
  api_profile: "Governance 2021-01-20 (RPC)"
  gcl_classification: required
  gcl_max_iter: 5
  token_budget_estimate: "~13400 tokens SKILL.md; ~23300 with core-concepts+rubric+prompt-templates"
  references_index:
    - path: "references/core-concepts.md"
      load_condition: "always"
    - path: "references/cgc-capabilities.md"
      load_condition: "判断云治理中心能做什么 / 服务开通状态 / 两套成熟度检测"
    - path: "references/api-sdk-usage.md"
      load_condition: "调用 governance API（账号工厂 / 成熟度检测 / 服务开关）"
    - path: "references/blueprints-and-build-items.md"
      load_condition: "M1 选蓝图、M2 骨架编排、涉及 CEN/DMZ 网络"
    - path: "references/guardrail-rules.md"
      load_condition: "M4 配置/审计防护规则，或解释某条规则档位与作用域"
    - path: "references/account-factory.md"
      load_condition: "M3 账号工厂：账号基线、开账号、结算方式、RAM 默认域名"
    - path: "references/identities-sso.md"
      load_condition: "M4 身份权限：云 SSO 目录与访问配置模板"
    - path: "references/audit-log-delivery.md"
      load_condition: "M4 审计日志统一投递（ActionTrail / Config → OSS/SLS）"
    - path: "references/lz-baseline-checks.md"
      load_condition: "M2 验收、M5 巡检、用户问“LZ 是否真的合规”"
    - path: "references/sdk-integration.md"
      load_condition: "需要用 Python/Go SDK 而非 CLI（批量循环、CI、Go 服务）"
    - path: "references/output-assessment-template.md"
      load_condition: "M0 产出评估结果文档"
    - path: "references/output-implementation-template.md"
      load_condition: "M0 产出具体实施文档"
    - path: "references/cli-usage.md"
      load_condition: "拼命令、参数格式、RepeatList、插件安装"
    - path: "references/rubric.md"
      load_condition: "GCL 执行时"
    - path: "references/prompt-templates.md"
      load_condition: "GCL 执行时"
    - path: "references/prompt-examples.md"
      load_condition: "用户需要自然语言用法示例"
    - path: "references/integration.md"
      load_condition: "委托下游 skill / 与 terraform、topo-discovery 协作"
    - path: "references/troubleshooting.md"
      load_condition: "执行出错、错误码排查"
    - path: "references/well-architected-assessment.md"
      load_condition: "需要本 skill 自身五支柱自评"
---

# Alibaba Cloud Landing Zone — alicloud-landing-zone-ops

> **一句话定位**：输入一段 Landing Zone 诉求，产出**可机检的评估文档 + 可执行的实施文档**，并把「蓝图决策 → 骨架编排 → 账号工厂 → 护栏与审计 → 成熟度检测」串成一条路径。其中账号工厂与治理成熟度检测是本 skill 直接持有 API 的部分，其余通过 delegation 落到产品 skill。

## 0. 关键事实（先读，避免编造 API）

| # | 事实 | 影响 |
|---|------|------|
| F1 | **Landing Zone 搭建本身没有 OpenAPI**。Governance 2021-01-20 只有 3 组共 19 个 API：账号工厂 10 + 治理成熟度检测 6 + 服务开通/关闭 3。 | LZ 搭建 = 控制台向导（人执行）或分解为 RD+CloudSSO+Config+ActionTrail+CEN+ACK 的 API 序列（本 skill 编排），**禁止声称存在 `CreateLandingZone`**。 |
| F2 | CLI 产品名 `governance`（不是 `cgc`）；**插件命令是 kebab-case**（`list-enrolled-accounts`），OpenAPI 的 PascalCase 名不是合法命令；完整 API 面需插件 `aliyun-cli-governance`。 | Pre-flight 必须探测插件并给出安装命令。 |
| F3 | SDK 三处命名不同：CLI `governance`、Python `alibabacloud_governance20210120`、Go `services/governance`。 | 文档并列三者，否则 Agent 会判"产品不存在"。 |
| F4 | 成熟度检测有**两套独立**：云治理成熟度 + AI 治理成熟度，同五大支柱（安全/稳定/成本/效率/性能），独立计分与报告。 | M5 取数时必须问清是"云治理"还是"AI 治理"Tab。 |
| F5 | 防护规则 116 条（必选 7 / 推荐 13 / 可选 96），作用节点三种：资源目录全局 108 / Core 文件夹 5 / 日志账号 3。 | 必选规则不可关闭；作用域选 Root 才覆盖全目录。 |
| F6 | 统一审计投递落地物固定命名：多账号跟踪 `landingzone-enterprise`、全局账号组 `enterprise`。已存在则复用不新建。 | M4 幂等探测直接用这两个名字。 |

## 五大核心标准

| # | 标准 | 本 Skill 如何实现 |
|---|------|------------------|
| 1 | 清晰边界 | SHOULD/SHOULD NOT + 6 模式（M0–M5）自动识别 + delegation 矩阵（§Delegation）不越界 |
| 2 | 结构化 I/O | `{{env.*}}` / `{{user.*}}` / `{{output.*}}` 三级占位符 + LZ 画像 YAML + 巡检报告 JSON |
| 3 | 明确可执行步骤 | M1–M5 每模式首步为可直接复制的命令；每步有期望输出 |
| 4 | 完整失败策略 | `troubleshooting.md` ≥10 错误码；插件缺失/凭证缺失/规则冲突/异步检测超时各有分支 |
| 5 | 单一职责 | 只做 LZ 决策、编排、账号工厂、成熟度检测；资源级 CRUD 全部委托 |

## Trigger & Scope

### SHOULD Use

| 场景 | 用户表述 | 模式 |
|------|---------|:----:|
| 要一份上云方案 / 评估报告 / 实施文档 | "给我一份 Landing Zone 评估报告"、"出个实施文档给运维照着做" | M0 |
| 选蓝图、评估能否搭 LZ | "我们要上 Landing Zone，标准蓝图还是带 CEN 的？"、"我们金融行业用哪套蓝图" | M1 |
| 搭多账号骨架 | "帮我规划资源夹和核心账号"、"日志账号/安全账号怎么分"、"开资源目录" | M2 |
| 验收刚搭完的 LZ | "LZ 搭好了，怎么确认合规"、"核心账号都建对了吗" | M2 → 巡检 |
| 批量开业务账号 | "按基线开 20 个业务账号"、"新账号自动套标签和护栏" | M3 |
| 护栏与审计 | "把防护规则全开"、"审计日志集中到日志账号"、"谁来管 116 条规则" | M4 |
| 身份权限 | "多账号统一登录"、"云 SSO 访问配置怎么配" | M4 |
| 治理评分与报告 | "我们治理成熟度多少分"、"出个治理报告"、"风险项在哪" | M5 |
| 漂移巡检 | "LZ 上线半年了有没有跑偏" | M5 |

### SHOULD NOT Use

| 场景 | 委托给 |
|------|--------|
| 单个 ECS/RDS/OSS 的创建改删 | `alicloud-ecs-ops` / `alicloud-rds-ops` / `alicloud-oss-ops` 等 |
| 只要账单与成本分摊明细 | `alicloud-billing-ops` |
| 等保 2.0 条款预检与证据包 | `alicloud-mlps-assessment-ops` |
| 跨产品健康巡检建议（Advisor 口径） | `alicloud-advisor-ops` |
| 只要资源拓扑清单，不做治理 | `alicloud-topo-discovery` |
| IoC 化：把 LZ 写成 Terraform 模块 | `alicloud-terraform-ops` |
| 治理成熟度分数之外的架构评审 | `alicloud-arch-advisor` |

### 委托矩阵（Delegation）

| LZ 支柱 | 本 skill 动作 | 委托目标 | 说明 |
|---------|--------------|----------|------|
| 资源规划 | 决策 + 编排 | `alicloud-resourcemanager-ops` | 开通 RD、建资源夹、建/邀请成员、查账号结构（本 skill `blueprints-and-build-items.md` 给顺序与幂等探测） |
| 合规审计（规则） | 决策 + 编排 | `alicloud-config-ops` | 账号组/合规包/规则启用；执行语义见其 `alicloud-config-ops/references/aggregator-and-lz-guardrails.md`（账号组 `enterprise`、必选 7 条不可关、资源夹作用域） |
| 合规审计（日志） | 决策 + 编排 | `alicloud-actiontrail-ops` / `alicloud-sls-ops` / `alicloud-oss-ops` | 多账号跟踪 `landingzone-enterprise`；执行细节见其 `alicloud-actiontrail-ops/references/multi-account-delivery.md`（`IsOrganizationTrail`、跨账号授权、回滚） |
| 身份权限 | 决策 + 编排 | `alicloud-ram-ops`（云 SSO 已并入，见其 `alicloud-ram-ops/references/cloudsso-multi-account.md`） | 目录、访问配置、用户组绑定；LZ 时序见本 skill `identities-sso.md`；`cloudsso` 需显式地域级 `--endpoint` |
| 网络（CEN/DMZ） | 编排 | `alicloud-cen-ops` / `alicloud-vpc-ops` / `alicloud-nat-ops` / `alicloud-alb-ops` | 云企业网实例、转发路由器、DMZ 出入口 |
| 运维（企业级 ACK） | 编排 | `alicloud-ack-ops` | ACK Pro 集群与权限 |
| IaC 落地 | 建议 | `alicloud-terraform-ops` | 需要可重复部署时 |
| GCL 质量门禁 | 调用 | `alicloud-gcl-runner-ops` | 本 skill `gcl_classification: required` |

## 用户体验契约（UX Contract）

> 判据：用户在一次会话内**不需要重复回答同一个问题**，任何一步都能看到"现在在哪、下一步做什么、我需要做什么"。

### U1 一次问清，最多 7 项，每项带默认值

首次进入任何模式，先一次性给 intake（不要边做边问）：

| # | 问什么 | 默认值（用户不说就用） | 为什么必须问 |
|---|--------|----------------------|-------------|
| 1 | 业务目标（一句话） | 无默认 | 决定蓝图与阶段划分 |
| 2 | 行业与合规 | 通用（无特殊合规） | 金融/医疗才需要额外合规包 |
| 3 | 账号规模（预计成员数） | 10 | 决定是否要账号工厂批量 |
| 4 | 审计要求 | 集中到日志账号 | 决定投递目标（OSS/SLS/两者） |
| 5 | 身份方式 | 云 SSO | 决定 M4 身份分支 |
| 6 | 网络要求 | 不启用 CEN | 决定是否加 CEN/DMZ |
| 7 | 约束（预算/地域/上线时间） | 无特殊约束 | 影响成本与阶段排序 |

规则：能从环境取到的**不问**（地域、现有资源夹、是否已开通 RD 用只读命令取）；用户已回答过的**不再问**；默认值必须显式回报"我按 X 处理，如需改说一声"。

### U2 进度播报（每步一行，不刷屏）

```text
[1/6] 环境自检      → CLI 3.3.23 / 5 插件 OK
[2/6] 诉求解析      → 标准蓝图 + 集中审计（已确认 7 项输入）
[3/6] 现状取证      → 3 项 ok / 1 项 gap / 6 项 blocked(无凭证)
[4/6] 差距与风险    → 13 条差距（阻塞 5）
[5/6] 生成评估文档  → lz-assessment-<slug>.md
[6/6] 生成实施文档  → lz-implementation-<slug>.md + 自检通过
```

### U3 结论先行，再展开

任何回答的第一段 ≤3 行：结论 + 关键数字 + 需要用户做什么。细节放后面，用户可以选择不读。
禁止：先讲背景/方法论再给结论；把 116 条规则整表贴出来（只列命中档位与受影响条数）。

### U4 术语翻译（对用户说人话）

| 内部术语 | 对用户说 |
|----------|----------|
| 蓝图 / blueprint | "多账号环境的搭建模板" |
| 搭建项 | "这次要建的东西" |
| 防护规则 / guardrail | "自动检查你环境是否合规的规则" |
| 账号工厂 / 基线 | "批量开账号时自动套用的配置模板" |
| 多账号跟踪 | "把所有账号的操作日志汇总到一处" |
| `[BLOCKED:no-credentials]` | "这一项需要凭证才能查，我先标为待核实" |

### U5 需要用户决定的点，集中成一张表

不要在中途零散打断。把决策点攒到阶段边界，一次给出：

```text
需要你确认 3 项（其余我按默认继续）：
  1. 日志投递目标：SLS（实时）还是 OSS（长期存储）？[默认 SLS]
  2. 财务托管：统一结算还是各账号自主？[默认统一结算]
  3. 是否启用 CEN + DMZ（会产生带宽与 NAT 费用）？[默认不启用]
```

### U6 失败时说三件事

`出了什么问题` + `为什么（错误码含义）` + `下一步粘这条命令`。禁止只说"失败了"或只贴原始堆栈。

### U7 交付物可读性

两份文档顶部都必须有「3 行速读」：当前结论、阻塞项数量、下一步动作。表格优先于散文；每条差距/步骤都有 ID 可被引用（G-xx / S-xx）。

## Variable Convention

### 环境变量 — `{{env.*}}`（NEVER ask，缺失即 HALT）

| 变量 | 说明 |
|------|------|
| `{{env.ALIBABA_CLOUD_ACCESS_KEY_ID}}` | 管理账号（或委派管理员）AK ID |
| `{{env.ALIBABA_CLOUD_ACCESS_KEY_SECRET}}` | AK Secret，永不回显，日志脱敏 `****` |
| `{{env.ALIBABA_CLOUD_REGION_ID}}` | 默认地域（RD 为全局端点；CloudSSO 为**地域级**，必须显式 `--endpoint cloudsso.<region>.aliyuncs.com`；该变量同时用于 CEN/ACK 等区域资源） |

### 用户输入 — `{{user.*}}`（ask once, reuse）

| 变量 | 说明 | 模式 |
|------|------|:----:|
| `{{user.request}}` | 用户的原始诉求全文（GCL 模板的输入，不改写、不省略） | M0/M1 |
| `{{user.blueprint}}` | `standard` / `standard-cen` / `cloud-native` / `finance` / `medical` | M1 |
| `{{user.folder_tree}}` | 资源夹树（默认 Core / Applications） | M1/M2 |
| `{{user.core_accounts}}` | 核心账号：log / security / shared-services / finance | M1/M2 |
| `{{user.settlement_mode}}` | `financial-custody` / `financial-management` / `self-pay` | M2/M3 |
| `{{user.guardrail_tier}}` | `mandatory` / `mandatory+recommended` / `all` | M4 |
| `{{user.guardrail_scope}}` | `root` / 指定资源夹列表 | M4 |
| `{{user.log_delivery}}` | `sls` / `oss` / `both` + 地域与名称 | M4 |
| `{{user.account_batch}}` | 待开账号清单（名称/显示名/资源夹/结算/SSO 访问配置） | M3 |
| `{{user.eval_kind}}` | 用户说"云治理/综合"→`CloudGovernance`；说"AI 治理"→`AiGovernance`（API 枚举只接受这两个值） | M5 |
| `{{user.safety_confirm}}` | 破坏性操作的会话内显式确认原话 | 破坏性 op |

### 输出变量 — `{{output.*}}`

| 变量 | 说明 | 来源 |
|------|------|------|
| `{{output.rd_status}}` | 资源目录开通状态与资源夹/成员清单 | `resourcemanager` |
| `{{output.core_account_ids}}` | 核心账号 AccountId 映射 | RD / 账号工厂 |
| `{{output.guardrail_state}}` | 规则 enabled/tier/scope | `config` / 本 skill |
| `{{output.log_delivery_state}}` | 跟踪名、账号组名、投递目标 | `actiontrail` / `config` |
| `{{output.lz_check_report}}` | 基线断言结果 JSON（pass/fail/skip 三态） | M2/M5 |
| `{{output.maturity_scores}}` | 五支柱分数 + 风险项 | `RunEvaluation` 链路 |
| `{{output.report_url}}` | 成熟度报告下载地址 | `GenerateEvaluationReport` |

### 引擎变量（GCL 模板内部，非用户/环境输入）

| 变量 | 说明 | 来源 |
|------|------|------|
| `{{mode}}` | 本轮命中的执行模式（M0–M5） | Orchestrator 判定后注入 |
| `{{generator_output}}` | Generator 本轮产物全文（Critic 盲评的唯一输入） | Orchestrator 透传 |
| `{{recent_executions}}` | 同操作近期执行结果（Layer 1） | R2 `memory_preflight.py` |
| `{{known_traps}}` | 已知失败模式（Layer 2，不要重复） | R2 `memory_preflight.py` |
| `{{strategy_hints}}` | 本轮策略提示（Layer 3，只读） | R2 `memory_preflight.py` |
| `{{success_patterns}}` | 已知奏效做法（Layer 2+，优先复用） | R2 `memory_preflight.py` |

## Pre-flight Checks（M1–M5 共用）

| # | 检查 | 命令 | 期望 | 失败处置 |
|---|------|------|------|----------|
| P1 | CLI 版本 + 治理能力 + 五个插件（一次全查） | `./scripts/ensure-aliyun-cli.sh` | exit `0`，输出 `VERSION_OK` / `GOVERNANCE_CAPABLE` / 5 × `PLUGIN_OK` | 按下方「环境自检与自动安装」处置（exit 10/11/12/13/14 各有对应动作） |
| P3 | 产品域可达 | `aliyun governance get-governance-service-status --biz-region-id <region>`（只读） | 返回 `Status` 字段 | 见 `troubleshooting.md` E-AUTH/E-PLUGIN |
| P4 | 管理账号资格 | `aliyun resourcemanager GetResourceDirectory` | `ResourceDirectory.Status=Enabled` | 未开通 → M1 判"需先开通 RD" |
| P5 | 服务开通状态 | `GetGovernanceServiceStatus` | `Opened` | `Closed` → 提示 `OpenGovernanceService`（写操作，需确认） |
| P6 | 破坏性确认 | 用户原话 | 含"同意/确认/go" | 未拿到 → GCL ABORT（§8.1） |

## 环境自检与自动安装（CLI / 插件）

> 为什么单列：`aliyun governance` 可用需 **三个条件同时成立** —— CLI 版本足够、产品域存在、装了 `aliyun-cli-governance` 插件。缺任一条的表现都是 `ERROR: 'X' is not a valid api`，极易被误判成"API 不存在"而放弃方案。

| 项 | 事实 |
|----|------|
| 版本基线 | `aliyun` **>= 3.3.23**（仓内唯一版本基线，AGENTS.md §14.0）；本机 3.3.23 实测已含 `governance 2021-01-20`；brew stable 当前为 3.6.3 |
| 能力探针 | `aliyun help governance` 必须打印 `Version: 2021-01-20`；**版本号达标不等于产品域存在** |
| 必需插件 | `aliyun-cli-governance`（治理）、`aliyun-cli-resourcemanager`（RD）、`aliyun-cli-config`（配置审计）、`aliyun-cli-actiontrail`（操作审计）、`aliyun-cli-cloudsso`（云 SSO） |
| 缺插件症状 | `aliyun governance list-enrolled-accounts` → `ERROR: ... is not a valid api`（未装插件时任何命令都这样） |
| **命令命名（实测）** | 插件用 **kebab-case**：`list-enrolled-accounts`（不是 `ListEnrolledAccounts`）；参数同样 kebab，`RegionId`→`--biz-region-id`、`Language`→`--biz-language`。wrapper 两种写法都收（Pascal 自动翻译） |
| 离线验证一条命令 | 加 `--cli-dry-run`：打印 `API Action:` / `Endpoint:` / 参数映射，**不发网络** |
| config 账号组无 CLI | config 插件 v0.11.0 只有 28 条规则类命令；账号组走 Go SDK `config-20200907` 或控制台（`references/cli-usage.md` §4.6） |

```bash
# 1) 只读自检（默认；不改机器）
./scripts/ensure-aliyun-cli.sh
./scripts/ensure-aliyun-cli.sh --json          # 机器可读 key=value

# 2) 看修复计划但不执行
./scripts/ensure-aliyun-cli.sh --fix --dry-run

# 3) 缺什么装什么（会改本机环境，需显式开启）
./scripts/ensure-aliyun-cli.sh --fix
```

| 退出码 | 含义 | 处置 |
|:------:|------|------|
| 0 | 全部就绪 | 继续 P3 |
| 10 | CLI 缺失 | 装 CLI：macOS `brew install aliyun-cli`；通用 `curl -fsSL https://aliyuncli.alicdn.com/install.sh \| bash -s` |
| 11 | 版本过低 | `brew upgrade aliyun-cli` 或官方脚本装新版；升级后重跑自检 |
| 12 | 治理能力缺失 | 同上（版本达标但 `help governance` 无 `2021-01-20` ⇒ 该版本未含此产品域，升级） |
| 13 | 插件缺失（未开 `--fix`） | `aliyun plugin install --names aliyun-cli-governance`（其余同名替换）；或用 `--fix` |
| 14 | 安装失败 | 读 stderr；离线环境先下载插件包再 `aliyun plugin install --names <name> --path <file>` |

安装示例（逐条可粘贴，幂等：已装则跳过）：

```bash
aliyun plugin install --names aliyun-cli-governance
aliyun plugin install --names aliyun-cli-resourcemanager
aliyun plugin install --names aliyun-cli-config
aliyun plugin install --names aliyun-cli-actiontrail
aliyun plugin install --names aliyun-cli-cloudsso
# 复算：五条都必须出现在列表里
aliyun plugin list | grep -E 'aliyun-cli-(governance|resourcemanager|config|actiontrail|cloudsso)'
```

自检失败时的规则：

- P1 非 0 ⇒ **HALT**，不得进入 M1–M5；不得用"没有权限/API 不存在"替代环境结论。
- `--fix` 属于修改本机环境：仅在用户明确要求"帮我装好环境"时使用；否则只报自检结果与安装命令。
- 安装后必须**重跑** `./scripts/ensure-aliyun-cli.sh` 拿到 exit 0，才算环境就绪（禁凭"安装命令已执行"宣告成功）。

## Execution Modes

> 以下 M0–M5 中的 `aliyun ...` 为裸 CLI 示例；实际执行一律经 wrapper（`./scripts/landing-zone-harness-wrapper.sh <ApiName> [params]`，委托其他产品首个参数写产品名），详见 §EXECUTION MANDATORY RULE。

### M0 — 诉求 → 评估文档 + 实施文档（主入口）

> 用户只管描述诉求，本模式产出两份 AI 友好、可机检的文档。这是本 skill 的默认入口：一句"帮我上 Landing Zone"就进 M0。

```bash
# 0) 环境自检（不做完不产出文档）
./scripts/ensure-aliyun-cli.sh
# 1) 有凭证时先取证（无凭证直接跳到第 3 步，标 blocked）
aliyun resourcemanager GetResourceDirectory
aliyun governance get-governance-service-status --biz-region-id <region>
aliyun actiontrail DescribeTrails
证据:账号组列表无 CLI ⇒ SDK config-20200907 ListAggregators
```

执行顺序（六步，每步有可观察产出）：

| 步 | 动作 | 产出 / 判据 |
|:--:|------|------------|
| 1 | 环境自检 | `ensure-aliyun-cli.sh` exit 0；非 0 则先修环境（U6 三件事） |
| 2 | 诉求解析 | 按 UX U1 拿 7 项输入；缺省项用默认值并显式回报 |
| 3 | 蓝图选型 | 对照 `blueprints-and-build-items.md` 选 1 个蓝图 + 13 搭建项取舍表 |
| 4 | 现状取证 | A 层（离线）+ B 层（需凭证）；每项落 `ok/gap/blocked/unknown` |
| 5 | 生成评估文档 | `lz-assessment-<slug>.md`（模板：`output-assessment-template.md`） |
| 6 | 生成实施文档 | `lz-implementation-<slug>.md`（模板：`output-implementation-template.md`）+ `check-deliverable-contract.py` exit 0 |

硬规则：

- 两份文档必须过 `python3 scripts/check-deliverable-contract.py --assessment <a> --implementation <i>`（exit 0）。不过不交付。
- `blocked` 一律带 `[BLOCKED:no-credentials]`，禁止用 `ok` 或 `unknown` 掩盖"没查"。
- 实施文档的 `## 2` 主流程**不得**出现破坏性命令；破坏性只能进 `## 4` 并带 `user_confirmation`。
- 评估文档的每条差距（G-xx）必须被实施文档的至少一条验收（A-xx）引用；孤儿差距要显式标"本轮不做 + 原因"。

### M1 — 资格检查与蓝图决策

```bash
# 1) 管理账号资格（只读）
aliyun resourcemanager GetResourceDirectory
# 2) 现有资源夹与成员（避免与蓝图冲突）
aliyun resourcemanager ListFoldersForParent --ParentFolderId r-xxx
aliyun resourcemanager ListAccounts --PageNumber 1 --PageSize 50
# 3) 治理服务状态（决定是否需要 OpenGovernanceService）
aliyun governance get-governance-service-status --biz-region-id <region>
```

1. 依 `blueprints-and-build-items.md` 在 5 个蓝图中选型：标准 / 标准（云企业网络）/ 云原生 / 金融 / 医疗生物。
2. 输出「蓝图 × 搭建项 × 必选性 × 推荐部署账号」表，标出用户环境已存在项（幂等复用）。
3. 判定这轮是**控制台向导执行**（人做）还是**API 序列编排**（Agent 做），并说明依据。
4. 期望输出：`{{output.blueprint_plan}}`（链路选型 + 缺口清单）。

### M2 — 多账号骨架搭建编排

```bash
# 1) 资源夹（默认 Core / Applications）
aliyun resourcemanager CreateFolder --ParentFolderId r-xxx --FolderName Core
aliyun resourcemanager CreateFolder --ParentFolderId r-xxx --FolderName Applications
# 2) 核心账号：账号工厂（或 RD 直建）+ 绑定基线
aliyun governance list-account-factory-baseline-items
aliyun governance enroll-account --account-name-prefix prod-log --display-name "日志账号" --folder-id fd-xxx --payer-account-uid 1234567890123456
# 3) 骨架验收（见 lz-baseline-checks.md）
aliyun resourcemanager ListAccounts --PageSize 50
```

执行顺序有硬依赖，不可乱序：**RD 开通 → 资源夹 → 核心账号 → 财务托管关系 → 云 SSO → 审计投递 → 护栏 → （可选）CEN/DMZ / ACK**。每个写操作前先做幂等探测（同名资源夹/账号是否已存在），已存在则跳过并记录 `reused=true`。

创建类操作必须报成本项与释放方法（OSS/SLS 存储费、CEN 带宽费、ACK 集群费、多账号跟踪无额外费用）。

期望输出：`{{output.rd_status}}` + `{{output.core_account_ids}}` + 骨架段基线断言全 pass。

### M3 — 账号工厂（持续开号）

```bash
# 1) 看基线项与现有基线
aliyun governance list-account-factory-baseline-items
aliyun governance list-account-factory-baselines
# 2) 建/改基线（可逆）
aliyun governance create-account-factory-baseline --biz-region-id <region> --baseline-name corp-baseline \
  --baseline-items Name=<item> Version=<v>
# 3) 单个开号 / 批量套基线
aliyun governance enroll-account --account-name-prefix biz-app-01 --display-name "业务应用01" --folder-id fd-app ...
aliyun governance batch-enroll-accounts --biz-region-id <region> --baseline-id bf-xxxx \
  --accounts AccountUid=1111111111111111 --accounts AccountUid=2222222222222222
# 4) 查结果（异步）
aliyun governance list-enrolled-accounts --max-results 50
aliyun governance get-enrolled-account --account-uid 1111111111111111
```

参数映射与结算三态（财务托管 / 自主结算 / 其他账号）见 `account-factory.md`。批量 >5 个账号属批量写操作，Pre-flight 增加确认行。

期望输出：`ListEnrolledAccounts` 中目标账号 `Status=Success`。

### M4 — 护栏、审计投递与身份权限

```bash
# 1) 护栏规则（116 条，三档）；规则本体由配置审计执行
证据:账号组列表无 CLI ⇒ SDK config-20200907 ListAggregators
证据:聚合规则清单无 CLI ⇒ SDK config-20200907 ListAggregateConfigRules
# 2) 统一审计投递（幂等探测固定命名）
aliyun actiontrail DescribeTrails | grep -q landingzone-enterprise || echo "NEED_INIT"
证据:账号组列表无 CLI ⇒ SDK config-20200907 ListAggregators | grep -q enterprise || echo "NEED_INIT"
# 3) 身份权限（云 SSO）——必须显式地域级 endpoint，无全局端点
aliyun cloudsso ListDirectories --endpoint cloudsso.<region>.aliyuncs.com
aliyun cloudsso ListAccessConfigurations --DirectoryId d-xxx --endpoint cloudsso.<region>.aliyuncs.com
```

1. 护栏：按 `{{user.guardrail_tier}}` 选档（必选 7 条不可关），`{{user.guardrail_scope}}` 决定绑 Root 还是指定资源夹。
2. 审计投递：ActionTrail 多账号跟踪 `landingzone-enterprise` 覆盖全地域全类型事件；Config 全局账号组 `enterprise`。目标账号默认日志账号。
3. 身份权限：建云 SSO 目录 + 9 个内置访问配置（Administrator / Iam / Billing / AuditAdministrator / LogAdministrator / LogAudit / NetworkAdministrator / SecurityAudit / SecurityAdministrator）。
4. 期望输出：`{{output.guardrail_state}}` + `{{output.log_delivery_state}}`。

### M5 — 治理成熟度检测与漂移巡检

```bash
# 1) 触发检测（异步）
aliyun governance run-evaluation
aliyun governance list-evaluation-results
# 2) 检测项与不合规资源
aliyun governance list-evaluation-metadata
aliyun governance list-evaluation-metric-details --id <id>
aliyun governance list-evaluation-score-history
# 3) 报告
aliyun governance generate-evaluation-report
```

1. 先问清 `{{user.eval_kind}}`（云治理 / AI 治理），两套独立计分。
2. `RunEvaluation` 后按退避轮询 `ListEvaluationResults`（建议 30s/60s/120s，上限 10 次），禁止紧循环。
3. 漂移巡检 = `lz-baseline-checks.md` 全量断言 + `ListEvaluationMetricDetails` 风险项交叉验证。
4. 期望输出：`{{output.maturity_scores}}` + `{{output.report_url}}` + 巡检三态统计（pass/fail/skip）。

## EXECUTION MANDATORY RULE

> 所有对 `aliyun` / 产品 CLI 的调用必须经本 skill 的 wrapper，禁止裸调。

| 场景 | 命令 |
|------|------|
| 默认（治理中心） | `./scripts/landing-zone-harness-wrapper.sh <ApiName> [params]` |
| 委托其他产品 | `./scripts/landing-zone-harness-wrapper.sh resourcemanager ListAccounts --PageSize 50` |
| 旧版兼容 shim | `./scripts/landing-zone-skillopt-wrapper.sh <ApiName> [params]` |

- 首选 `scripts/landing-zone-harness-wrapper.sh`（`*harness-wrapper.sh`，产出含 `invocation` 块的 trace）；`*skillopt-wrapper.sh` 仅为向后兼容别名。
- 幂等探测与只读校验同样走 wrapper，不做例外。
- 仅测试场景可通过 `_SKILLOPT_SKIP_WRAPPER_CHECK=1` 绕过，且必须在该轮报告里标注。

## 失败与回滚（M0–M5 共用，§3 Recover）

每个模式失败时去哪读、做什么，`SKILL.md` 只给指针，细节在 references（单一事实源）：

| 模式 | 失败表现 | 回滚 / 恢复动作 | 细节来源 |
|---|---|---|---|
| M0 交付物 | 契约校验 fail（R1–R11 任一） | 按 `check-deliverable-contract.py` 的 `FAIL [R#]` 定位段落补齐；不重写整篇 | `references/output-*-template.md` + `assets/deliverable-contract.yaml` |
| M1 资格/蓝图 | Pre-flight P1–P6 非 0 | **HALT**，不进入 M2；按 `troubleshooting.md` 对应 E-* 处置 | `references/troubleshooting.md` |
| M2 骨架 | 资源夹/账号已存在或创建失败 | 幂等探测命中 ⇒ 记 `reused=true` 跳过；`EntityNotExists.Folder` 复核 ParentFolderId 后重跑单步 | `references/cli-usage.md` |
| M3 账号工厂 | 开号 `Failed` / 基线应用失败 | 读 `GetEnrolledAccount` 的 `Message`；基线项用 `UpdateAccountFactoryBaseline` 覆盖，不删重建 | `references/account-factory.md` |
| M4 护栏/审计 | 规则未生效 / 日志未进 Logstore | 只停用非必选档；投递链路按 actiontrail 的跨账号授权逐步复核 | `references/lz-baseline-checks.md` · `alicloud-actiontrail-ops/references/multi-account-delivery.md` |
| M5 巡检/漂移 | 基线断言 gap | 逐条按断言表的「失败处置」列整改；`blocked` 不计入 `ok` | `references/lz-baseline-checks.md` |

> 破坏性动作一律走 `## Safety Gates`：先会话内显式确认，再执行；回滚命令本身必须可执行（不写「恢复原状」这类无判据措辞）。

## Safety Gates（§8.1 硬规则）

| 破坏性 op | 风险 | 要求 |
|-----------|------|------|
| `DecommissionGovernance` | 关闭并退订云治理中心，LZ 管控面失效 | 会话内显式确认 + 先导出成熟度报告 + 列出依赖的投递/规则 |
| `DeleteAccountFactoryBaseline` | 删除账号基线，后续开号失去管控 | 显式确认 + 先 `GetAccountFactoryBaseline` 备份基线项 |
| RD 移除成员（`RemoveCloudAccount` / `DestroyResourceDirectory`） | 账号脱离管控，不可逆 | 显式确认 + 迁移计划（资源/账单/日志去向） |
| 批量关闭防护规则 | 合规面回退 | 显式确认 + 先记录当前 enabled 清单 |

其余约束：

| 红线 | 要求 |
|------|------|
| 必选 7 条规则不可关闭 | 任何"帮我关掉必选规则"的请求直接拒绝并解释 |
| 成本必须前置声明 | 创建 OSS/SLS/CEN/ACK 前给出计费方式与释放方法 |
| 凭证不外泄 | AK/SK 仅走 `{{env.*}}`，日志与报告一律 `****` |
| 异步不紧循环 | `RunEvaluation` / `EnrollAccount` 轮询带退避 |
| 无凭证不伪装成功 | 真实调用不可达时输出 `[BLOCKED:no-credentials]` 而非推测结果 |

## 五大支柱自评（Well-Architected）

| 支柱 | 本 skill 表现 |
|------|--------------|
| Security | 只读优先；4 类破坏性 op 强制确认；必选规则不可关；凭证不落盘 |
| Reliability | 幂等探测（同名资源复用）+ 异步退避 + 三态巡检（pass/fail/skip 不混用） |
| Performance | 单次巡检以并行只读命令聚合，避免逐资源串行 |
| Cost | 创建类必报成本；成本归属走 `billing-ops` 分账 |
| Efficiency | 116 条规则/13 搭建项/5 蓝图全量查表，不靠模型记忆 |

## Quality Gate (GCL)

| 属性 | 值 |
|:----|:---|
| Classification | `required` |
| max_iter | 5 |
| 触发 | 任何 M2/M3/M4 写操作建议、任何破坏性 op 判定、任何"LZ 已合规"结论 |
| 不触发 | 纯查表问答（"116 条规则怎么分档"） |

评分维度与模板：`references/rubric.md`、`references/prompt-templates.md`。Safety 维度恒为 1.0（任一违规即 ABORT，不存在 0.9）。

## References Map

| 文件 | 何时读 |
|------|--------|
| `references/core-concepts.md` | 总是（术语、两套检测、命名事实） |
| `references/cgc-capabilities.md` | 判断产品边界与服务状态机 |
| `references/api-sdk-usage.md` | 调 governance 19 个 API |
| `references/blueprints-and-build-items.md` | 蓝图/搭建项/CEN-DMZ |
| `references/guardrail-rules.md` | 116 条防护规则表 |
| `references/account-factory.md` | 账号基线、开号参数、结算三态 |
| `references/identities-sso.md` | 云 SSO 目录与 9 个访问配置 |
| `references/audit-log-delivery.md` | 审计日志统一投递 |
| `references/lz-baseline-checks.md` | 基线断言集（验收/巡检） |
| `references/sdk-integration.md` | 用 CLI / Python SDK / Go SDK 调治理域 |
| `references/output-assessment-template.md` | M0 评估文档模板 + 完整示例 |
| `references/output-implementation-template.md` | M0 实施文档模板 + 完整示例 |
| `references/cli-usage.md` | 命令拼装与参数格式 |
| `references/troubleshooting.md` | 错误码与恢复 |
| `references/integration.md` | 委托协作细节 |
| `references/prompt-examples.md` | 用户自然语言示例 |
| `references/rubric.md` / `prompt-templates.md` | GCL |
| `references/well-architected-assessment.md` | 自评细则 |

## 自检与交付门禁（可直接跑）

| 目的 | 命令 | 期望 |
|------|------|------|
| 环境（CLI 版本 / 治理能力 / 5 插件） | `./scripts/ensure-aliyun-cli.sh` | exit 0；缺什么给 exit 10/11/12/13 |
| 治理域 19 API 覆盖度 | `python3 scripts/check-cgc-api-coverage.py` | `APIS=19 MISSING=0 EXTRA=0 UNKNOWN_CALLS=0` |
| API/参数/枚举/嵌套 全量校验（唯一实现） | `python3 scripts/check-api-names.py` | `VIOLATIONS=0` 且 `CHECKED_CALLS>0`（零调用即 fail-closed；`META_AGE_DAYS≤120`，超期报红） |
| 116 条护栏规则三档分布 | `python3 scripts/check-guardrail-rules.py` | `RULES=116 TIERS=7/13/96` |
| 基线断言表结构 + 命令面 | `python3 scripts/check-lz-baseline-table.py` | `CHECKS=31 BAD_CMD=0 BAD_EXPECT=0 BAD_STATUS_VOCAB=0` |
| 交付双文档契约（R1–R11） | `python3 scripts/check-deliverable-contract.py --assessment <a> --implementation <i>` | exit 0 |
| 文档一致性（锚点/模板变量/rubric） | `python3 scripts/check-docs-consistency.py` | 四项 0 违规 |
| CLI 命令面（5 产品域） | `python3 scripts/check-cli-surface.py` | `BAD_COMMANDS=0` |
| 治理命令 dry-run 冒烟 | `python3 scripts/check-cli-dryrun.py --self-test` | 6 条 PASS + 非法参数 KILLED |
| SKILL.md token 声称值 vs 实测 | `python3 scripts/check-doc-budget.py` | `verdict=ok`（tiktoken 实测，±10%） |
| 门禁有牙（8 例真实破坏注入） | `python3 scripts/verify-gate-teeth.py` | `killed=8/8` |
| GCL 4 维盲评战绩 | `python3 scripts/check-critic-scores.py` | `DIMS_OK=4/4`（证据 `docs/superpowers/audit/lz-critic-scores.json`） |
| **一次跑完 24 项验收** | `bash scripts/verify-acceptance.sh` | `SUMMARY pass=24 fail=0` |

> 所有 check 脚本都带反例自证（`--self-test` 或注入说明）：改错一个 API 名/枚举值/锚点必须报红；报绿不代表检查有效，必须能看到对应注入被杀。

## Changelog

| 版本 | 日期 | 变更 |
|:----|:----|:----|
| 1.0.0 | 2026-12-14 | 初版：6 模式（M0 交付物 + M1–M5）+ CGC 19 API 全覆盖 + 116 条护栏规则 + 基线断言集 + 交付契约与 validator + wrapper-first + 环境自检 |
