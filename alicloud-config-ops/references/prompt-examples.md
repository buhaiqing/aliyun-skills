<!-- markdownlint-disable MD003 MD013 MD022 MD024 MD034 MD041 MD060 -->

# Prompt Examples — Cloud Config (配置审计)

Copy-paste natural-language prompts for the `alicloud-config-ops` skill. Every
example below is **read-only**. The agent maps each prompt to a documented
operation, states the audit window, and asks once for anything it cannot infer
(region, resource ID, rule ID, time range).

- `[SDK-only]` marks a 2020-09-07 capability: the agent must use the JIT Go SDK
  / OpenAPI path. There is no `aliyun config` command for it.
- Destructive or side-effect prompts (`DeleteConfigRules`, `StopConfigRules`,
  `StartConfigurationRecorder`, `StartConfigRuleEvaluation`) are deliberately
  **absent**. Those flows require an explicit confirmation gate and GCL review,
  and are documented in `SKILL.md`, not offered as copy-paste templates.
- The agent never prints `ALIBABA_CLOUD_ACCESS_KEY_SECRET`.

## 资源清单与资源详情

1. "盘点 cn-hangzhou 的 ECS 实例，按资源类型给我一个数量统计，不要拉全量明细。"
2. "给我这个账号跨地域的资源概览：一共多少资源、分布在哪些地域？"
3. "配置审计支持哪些资源类型？把 ECS、OSS、RDS 相关的挑出来给我。"
4. "查一下实例 i-bp1example 的配置详情，重点看安全组、VPC 和标签。"

## 配置变更历史

5. "这个 ECS 实例最近 30 天的配置变更历史，按时间倒序给我前 20 条，只列变更项。"
6. "上周这个 OSS Bucket 的配置有哪些变更？时间范围是 12 月 1 日到 12 月 7 日。"
7. "把这条资源的配置变更历史和合规检测历史都拉出来，只看 11 月，先给我时间线概览。"

## 合规规则与合规统计

8. "现在账号里有多少不合规资源？按合规类型给我汇总，并说明数据的时间戳。"
9. "列出所有高风险且处于启用状态的规则，按规则名排序。"
10. "规则 cr-xxxxxxxx 的评估结果里，有哪些资源不合规？给我资源 ID、类型和地域。"
11. "这条规则的详情是什么：触发机制、生效范围、风险等级、绑定的合规包？"

## 投递与可观测性

12. "我现在配置了哪些投递渠道？每个渠道投递哪些内容、目标 ARN 是什么？"
13. "检查配置审计的投递是否正常：监控范围状态、渠道状态、最近一次快照时间。"

## 多账号 / 账号组 `[SDK-only]`

14. "在账号组 ca-xxxxxxxx 里，汇总所有成员账号的不合规资源数量，按账号拆分。" — `[SDK-only]`
15. "列出我资源目录下的账号组，以及每个账号组的成员数量和规则数量。" — `[SDK-only]`

## 边界澄清（不是 Cloud Config 的问题）

"这个安全组是谁在什么时候改的？" — Cloud Config records configuration
state, not API callers. The agent should route this to
`alicloud-actiontrail-ops` (`LookupEvents`) instead of guessing from a
configuration timeline.

## What Each Prompt Maps To

| # | Primary operation | Path | Access |
|---|-------------------|------|--------|
| 1 | `GetDiscoveredResourceCounts` (`GroupByKey=ResourceType`) + `ListDiscoveredResources` | CLI 2019-01-08 | read |
| 2 | `GetDiscoveredResourceSummary` + `GetDiscoveredResourceCounts` (`GroupByKey=Region`) | CLI 2019-01-08 | read |
| 3 | `GetSupportedResourceTypes` | CLI 2019-01-08 | read |
| 4 | `DescribeDiscoveredResource` | CLI 2019-01-08 | read |
| 5 | `GetResourceConfigurationTimeline` | CLI 2019-01-08 | read |
| 6 | `GetResourceConfigurationTimeline` | CLI 2019-01-08 | read |
| 7 | `GetResourceConfigurationTimeline` + `GetResourceComplianceTimeline` | CLI 2019-01-08 | read |
| 8 | `DescribeComplianceSummary` | CLI 2019-01-08 | read |
| 9 | `ListConfigRules` (`--RiskLevel 1 --ConfigRuleState ACTIVE`) | CLI 2019-01-08 | read |
| 10 | `DescribeEvaluationResults` (`--ComplianceType NON_COMPLIANT`) | CLI 2019-01-08 | read |
| 11 | `DescribeConfigRule` | CLI 2019-01-08 | read |
| 12 | `DescribeDeliveryChannels` (deprecated op, read-only use) | CLI 2019-01-08 | read |
| 13 | `DescribeConfigurationRecorder` + `DescribeDeliveryChannels` (+ SLS freshness) | CLI 2019-01-08 | read |
| 14 | `GetAggregateComplianceSummary` (`[UNVERIFIED name]` — confirm against the 2020-09-07 reference before use; aggregate equivalents may be `GetAggregateConfigRuleComplianceSummary`) | SDK 2020-09-07 | read |
| 15 | `ListAggregators` | SDK 2020-09-07 | read |

## Expected Agent Behavior

| Situation | Agent response |
|-----------|----------------|
| Region missing on a detail/timeline prompt | Ask once for `{{user.region_id}}`; do not guess "all regions" |
| Time window missing | Default to 30 days and state it explicitly |
| Resource/rule ID missing | Ask; never fabricate `i-...` / `cr-...` IDs |
| Empty inventory | Check recorder status, scope, `ResourceDeleted`, then report the cause |
| Empty timeline | Explain the 10-minute window and confirm the epoch-ms window |
| `[SDK-only]` prompt | State that 2020-09-07 is SDK/OpenAPI only, then use the JIT SDK path |
| Prompt asks for a write | Stop; present the Safety Gate and ask for explicit confirmation |
