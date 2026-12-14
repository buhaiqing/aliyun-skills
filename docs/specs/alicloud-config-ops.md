# SPEC — alicloud-config-ops（配置审计 Cloud Config 运维技能）

> 状态：Draft · 作者：omp · 日期：2026-12-09
> 上游原则：`AGENTS.md` §0.1 / §4 Iron Rule（Spec → Plan → Implement）· §12 GCL
> 产品入口：<https://www.alibabacloud.com/help/zh/doc-detail/127388.htm>
> 实现参考：`alicloud-skill-generator/SKILL.md` + `references/alicloud-skill-template.md`

---

## 1. 目标与成功标准

**目标**：交付 `alicloud-config-ops/`，让 Agent 能安全地查询阿里云配置审计的资源清单、配置变更历史、合规规则与合规统计，并在明确确认后执行规则评估/启停等有副作用操作。

成功标准（每一项可验证）：

| # | 标准 | 验证方式 |
|---|------|----------|
| S1 | wrapper-first 合规：SKILL.md 含 `EXECUTION MANDATORY RULE` 块并同时引用 `harness-wrapper` 与 `skillopt-wrapper`，且 `scripts/config-harness-wrapper.sh` 存在 | `bash scripts/validate-wrapper-first-docs.sh` exit 0 |
| S2 | 可执行流程只使用 CLI 可验证的 op（`aliyun config --help` 列出的 25 个之一） | 逐个 op 与 `aliyun config --help` 对照 |
| S3 | 故障策略覆盖 ≥10 个真实的 Config 错误码，每码有来源 API 文档页 | 对照 `api-config-2019-01-08-*` 错误码表 |
| S4 | `assets/eval_queries.json` 合法 JSON，约 20 条，true/false 各半，触发边界不与 `advisor`/`sas`/`actiontrail` 混淆 | `python3 -m json.tool` + 人工审阅 |
| S5 | frontmatter 完整（name/description/license/compatibility/metadata.cli_applicability/cli_support_evidence/environment），description < 1024 字符 | 结构检查 |
| S6 | 破坏性/有副作用 op 均有 Safety Gate 与「用户显式确认」要求；Worked Example 只用只读 op | 文档审阅 |
| S7 | GCL：`references/rubric.md` + `references/prompt-templates.md` + `## Quality Gate (GCL)`，classification `required`（存在 `Delete*`），`max_iter=2`，`rubric_version: "1.0.0"` | 文件存在 + 字段一致 |
| S8 | `SKILL.md` 通过 markdownlint | `npx markdownlint-cli2 alicloud-config-ops/SKILL.md` |
| S9 | 在 `SKILL-MATRIX.md` 与 `TODO.md` 登记 | diff 审阅 |
| S10 | Runtime Rules 声明 wrapper-first，Fallback 仅限 wrapper 缺失/测试 | 文档审阅 |

---

## 2. 核心设计

### 2.1 产品模型（已核实）

配置审计（Cloud Config）是**资源审计服务**：追踪资源配置历史并做持续合规审计。

```text
云服务资源查询接口
        │
        ▼
资源监控范围（按资源类型白名单）
        │  每 10 分钟窗口记录配置变更
        ▼
跨地域资源清单 ──► 配置变更历史（默认保存 10 年）
        │
        ▼
合规评估（托管规则 / 自定义 FC 规则；变更触发或定时触发）
        │
        ├──► 不合规修正（OOS 模板 / FC 自定义修正）
        └──► 资源投递（SLS / OSS / MNS：定时快照、变更历史、合规快照、不合规事件）
```

关键事实（来源：`https://www.alibabacloud.com/help/zh/cloud-config/latest/what-is-cloud-config`）：

- 10 分钟窗口：窗口内「改了又改回」的抖动无法感知。
- 监控范围粒度 = 资源类型；默认全类型时新对接产品自动纳入，自定义范围则不自动纳入。
- 资源状态：保有中 / 已删除；合规结果：合规 / 不合规 / 不适用 / 已忽略。
- 账号组：管理账号集中管理成员账号的规则与合规包；成员不可改。
- 使用限制：规则 200/账号；投递任务 5/账号、5/账号组；账号组 5/管理账号；成员 200/账号组。（`.../latest/limits`）

### 2.2 交付物结构

```text
alicloud-config-ops/
├── SKILL.md
├── TODO.md
├── references/
│   ├── core-concepts.md              # 产品模型、概念、限制、依赖
│   ├── api-sdk-usage.md              # op 分组、参数、返回字段、分页
│   ├── cli-usage.md                  # aliyun config 命令映射
│   ├── troubleshooting.md            # ≥10 真实错误码 + 诊断顺序
│   ├── integration.md                # wrapper、凭证、环境、JIT SDK
│   ├── monitoring.md                 # 投递/事件可观测性（非 CMS 指标）
│   ├── well-architected-assessment.md
│   ├── prompt-examples.md            # 用户可复制的自然语言示例
│   ├── rubric.md                     # GCL（required, max_iter=2）
│   └── prompt-templates.md           # GCL Generator/Critic 模板
├── assets/
│   ├── eval_queries.json             # 20 条触发评测
│   └── example-config.yaml           # 变量与投递渠道示例
└── scripts/
    ├── config-harness-wrapper.sh     # 规范入口
    ├── config-skillopt-wrapper.sh    # 兼容 shim，exec 到 harness wrapper
    └── harness-lib.sh                # 产品本地 SkillOpt 层（复用共享核心）
```

职责：`SKILL.md` 只写做什么与主流程；`references/` 写完整命令、字段、错误与恢复；`assets/` 放模板；`scripts/` 是唯一 CLI 入口。

---

## 3. 接口规格

### 3.1 CLI 基线（已核实）

| 项 | 值 | 证据 |
|---|---|---|
| CLI | `aliyun` 3.3.23 | `aliyun version` |
| 产品名 | `config` | `aliyun config --help` |
| API 版本 | `2019-01-08` | `aliyun config --help` |
| 插件（可选） | `aliyun-cli-config` | `aliyun config --help` 提示 |
| 当前 API | `2020-09-07`（账号组/合规包/修正），核心 CLI 不暴露 | ❌ 误写示例：`aliyun config ListCompliancePacks --help` → `not a valid api`（实测该命令不存在） |

### 3.2 2019-01-08 op 分组（CLI 可调用，25 个，★=Deprecated）

| 功能 | Op |
|---|---|
| 资源清单/详情 | `ListDiscoveredResources`、`DescribeDiscoveredResource`、`GetDiscoveredResourceCounts`、`GetDiscoveredResourceSummary`、`GetSupportedResourceTypes` |
| 监控范围 | `DescribeConfigurationRecorder`、`StartConfigurationRecorder`、`PutConfigurationRecorder`★ |
| 配置/合规时间线 | `GetResourceConfigurationTimeline`、`GetResourceComplianceTimeline` |
| 规则 | `ListConfigRules`、`DescribeConfigRule`、`ActiveConfigRules`★、`StopConfigRules`、`DeleteConfigRules` |
| 评估 | `StartConfigRuleEvaluation`、`DescribeEvaluationResults`、`PutEvaluations`★ |
| 合规统计 | `DescribeCompliance`、`DescribeComplianceSummary` |
| 投递渠道 | `DescribeDeliveryChannels`★、`PutDeliveryChannel`★ |
| 旧账号组参数 | `ListAggregateDiscoveredResources`★、`GetAggregateDiscoveredResource`★ |

### 3.3 主 op 参数（CLI 核实）

| Op | 必填 | 可选 |
|---|---|---|
| `ListDiscoveredResources` | `PageNumber`、`PageSize`（1–100） | `ResourceTypes`、`Regions`、`ResourceId`、`ResourceDeleted`（0 已删除 / 1 保有中，默认 1）、`MemberId`★、`MultiAccount`★ |
| `DescribeConfigRule` | `ConfigRuleId` | `MemberId`★、`MultiAccount`★ |
| `StartConfigRuleEvaluation` | —（`ConfigRuleId` 与 `CompliancePackId` 二选一） | `RevertEvaluation` |
| `GetResourceConfigurationTimeline` | `Region`、`ResourceId`、`ResourceType` | `StartTime`、`EndTime`（Long 时间戳）、`Limit`、`NextToken`、`MemberId`★、`MultiAccount`★ |
| `GetResourceComplianceTimeline` | `Region`、`ResourceId`、`ResourceType` | 同上；注意 `MemberId` 此处为 String，其余接口为 Long |
| `GetSupportedResourceTypes` | 无 | 无 |

约定：每次调用前 `aliyun config <Op> --help` 核对参数。Config 的多数列表参数是**半角逗号分隔**（如 `ResourceTypes`、`Regions`）；仅当 `--help` 明确标注 RepeatList 时才用 `.N` 后缀，明确要求 JSON 数组时才用 `'["a","b"]'`。

### 3.4 返回字段约定

- 所有响应含 `RequestId`。
- 列表响应嵌套容器（如 `DiscoveredResourceProfiles`），容器内 `TotalCount` / `PageNumber` / `PageSize` / 资源数组。
- 资源条目核心字段：`AccountId`、`Region`、`ResourceId`、`ResourceName`、`ResourceType`、`ResourceStatus`、`ResourceCreationTime`、`ResourceDeleted`、`Tags`。
- 分页读取：`PageNumber` 递增直到累计条数 ≥ `TotalCount`；`PageSize` 最大 100。
- 时间线类接口用 `NextToken` 续读。

### 3.5 2020-09-07（SDK/OpenAPI only）

账号组、合规包、修正、高级搜索、聚合投递等（如 `CreateAggregator`、`ListCompliancePacks`、`CreateRemediation`）。本技能**只文档化、不提供 CLI 命令**；需要时走 Go SDK（JIT）并注明版本 `2020-09-07`。

---

## 4. 集成方式

### 4.1 Runtime Harness（强制）

```text
config-skillopt-wrapper.sh  ──exec──►  config-harness-wrapper.sh
                                            │ source
                                            ▼
                                       harness-lib.sh
                                            │ skillopt_wrap (共享核心)
                                            ▼
                    alicloud-runtime-harness-ops/scripts/harness-core-lib.sh
```

- 所有 `aliyun config` 调用必须经 `scripts/config-harness-wrapper.sh`。
- `harness-lib.sh` 从 `alicloud-sas-ops/scripts/harness-lib.sh` 复制，仅改产品标签、RAM 提示（`config:*`）与错误分类。
- trace 写入 `.runtime/traces/`，含 `invocation.entrypoint = "wrapper"`。

### 4.2 GCL

- classification `required`（暴露 `DeleteConfigRules` / `StopConfigRules`），`max_iter=2`。
- `rubric.md` 评分维度：正确性、安全性、证据完整性、恢复质量、Token 效率。
- `prompt-templates.md` 提供 Generator / Critic 模板，Critic 独立盲评。
- `SKILL.md` 的 `## Quality Gate (GCL)` 链接两份文件并列出最受审查的 op。

### 4.3 仓库登记

- `SKILL-MATRIX.md`：新增一行（生命周期 ✅ / 监控告警 — / 诊断排障 ✅ / 安全合规 ✅ / 治理编排 ✅）。
- `TODO.md`：登记交付与后续项。
- `docs/ARCHITECTURE.md` 决策表：记录「为何 2019-01-08 CLI 为主、2020-09-07 仅文档化」。

---

## 5. 非功能需求

| 维度 | 要求 |
|---|---|
| 安全 | 默认只读；`StartConfigurationRecorder`/`StartConfigRuleEvaluation`/`StopConfigRules`/`DeleteConfigRules`/`PutConfigRule`/`PutDeliveryChannel` 必须先展示影响并获得用户显式确认；禁止在示例中演示删除 |
| 凭据 | 只读 `ALIBABA_CLOUD_ACCESS_KEY_ID/SECRET/REGION_ID`；日志中 secret 一律 `****`；不打印 AK |
| 可观测 | wrapper trace + `invocation` 来源块；诊断日志 `[HH:MM:SS] [PHASE] key=value` |
| 性能 | 分页顺序读取，`PageSize=100`；不重复拉取；不把大 JSON 全量塞入上下文，先 `jq` 提炼 |
| Token 效率 | 静态资源类型表不硬编码（用 `GetSupportedResourceTypes`）；错误表一行一码；JSON path 集中声明 |
| 幂等 | 只读 op 天然幂等；写 op 重复调用语义（如重复评估）需说明 |
| 兼容 | macOS(BSD) 与 Linux(GNU) 双分支（wrapper 由共享核心处理） |

---

## 6. 事实基线与来源

| 事实 | 来源 |
|---|---|
| 产品能力、10 分钟窗口、10 年留存 | `.../latest/what-is-cloud-config` |
| 使用限制 | `.../latest/limits` |
| 资源类型以 API 为准 | `GetSupportedResourceTypes` 文档 |
| op 列表/参数/错误码 | `aliyun config <Op> --help` + `.../api-config-2019-01-08-<op>` |
| 账号组/合规包存在 | `llms.txt` + `account-groups-overview` / `compliance-packages-overview` |

真实错误码（来自 API 文档错误码表）：`NoPermission`、`MemberNotBelongToMaster`、`AccountNotExisted`、`ServiceUnavailable`、`ConfigRuleNotExists`、`ConfigRuleExists`、`ExceedMaxRuleCount`、`DeliveryChannelNotExists`、`DeliveryChannelOssUnreachable`、`DeliveryChannelSlsUnreachable`、`DeliveryChannelMnsUnreachable`、`Invalid.DeliveryChannelTargetArn.Format`、`ProcessIsRunning`、`RDMemberNoPermission`、`CloudConfigServiceRoleNotExisted`、`ConfigRuleStatusNotActive`、`ConfigRuleStatusNotInActive`、`Invalid.ConfigRuleIds.SizeExceed`、`DryRunOperation`、`IdempotentParameterMismatch`、`IdempotentResultPending`、`IdempotentRequestInProgress`、`CreateSLRFail`。
