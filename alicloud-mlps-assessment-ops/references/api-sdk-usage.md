---
name: alicloud-mlps-assessment-ops-api-sdk-usage
description: >-
  等保预评估用到的只读 API 操作映射：config / sas / actiontrail /
  resourcemanager / sts，含请求参数、响应路径、分页约定、证据类型映射与属主 wrapper。
license: MIT
metadata:
  skill: alicloud-mlps-assessment-ops
  standard: GB/T 22239-2019
  api_profile: "Config 2019-01-08 (RPC) + peer product read-only APIs"
  last_updated: "2026-12-10"
  parent: ../SKILL.md
---

# API / SDK 用法（API & SDK Usage）

**唯一事实源**：`assets/read-only-policy.json`（deny-by-default）。本文件只做
「哪个 action 取哪类证据」的映射，不替代 API 参考；条目在官方 2019-01-08 参考核对前
保持 **UNVERIFIED**（见 `TODO.md`）。运行前以 `aliyun <product> <Action> --help` 为准，
字段不存在就删映射，不要猜。

## 1. 证据类型与 API 的对应

| 证据 `type` | 来源 | 可用于 `pass`？ | TTL |
|---|---|---|---|
| `api_response` | 任意只读 API 响应（脱敏后落 payload） | 是（machine） | 7d |
| `config_rule` | Config 规则评估结果 | 是，但缺省 cap=`partial`（`mapping_strength` 决定，`INV-13`） | 24h |
| `scan_report` | SAS 基线/漏洞扫描结果 | 是（machine） | 7d |
| `document` / `interview` / `screenshot` | 客户材料 | 需 `span_ref`（`INV-14`），否则最高 `partial` | 180d / 90d / 7d |

铁律：Config 规则的 `COMPLIANT` **不是**条款判定，只是证据；判定由 `judge_control`
按 `evidence_spec.predicate` 复算。

## 2. 操作映射（只读）

| 产品（版本） | Action | 用途 | 关键请求参数 | 关键响应路径 |
|---|---|---|---|---|
| config（2019-01-08） | `ListConfigRules` | 枚举规则与等保预检包映射 | `PageNumber` `PageSize` `ConfigRuleState` | `ConfigRules.ConfigRuleList[].ConfigRuleId/.ConfigRuleName/.State/.RiskLevel`、`TotalCount` |
| config | `DescribeConfigRule` | 单条规则定义与触发条件 | `ConfigRuleId` | `ConfigRule.*`（`Source`、`Scope`、`InputParameters`） |
| config | `DescribeComplianceSummary` | 合规总览计数（按资源/按规则） | 无 | `ComplianceSummary.*`（`CompliantCount`/`NonCompliantCount`） |
| config | `DescribeEvaluationResults` | 某规则/资源的评估明细 | `ConfigRuleId`、`ResourceType`、`ComplianceType` | `EvaluationResults.EvaluationResultList[].ComplianceType/.EvaluationResultIdentifier` |
| config | `GetDiscoveredResourceCounts` | 边界计数（不拉明细） | `ResourceTypes`（JSON 数组） | `DiscoveredResourceCounts[].ResourceType/.Count` |
| config | `GetDiscoveredResourceSummary` | 资源类型分布 | 无 | `DiscoveredResourceSummaryList[].ResourceType/.ResourceCount` |
| config | `ListDiscoveredResources` | 资源清单（分页） | `ResourceTypes` `PageNumber` `PageSize` | `DiscoveredResourceList[].ResourceId/.ResourceType/.ResourceCreationTime` |
| config | `DescribeDiscoveredResource` | 单资源详情 | `ResourceId` `ResourceType` | `DiscoveredResourceDetail.*` |
| config | `DescribeConfigurationRecorder` | 记录器状态（P6） | 无 | `ConfigurationRecorder.*`（是否存在、`Status`） |
| config | `GetSupportedResourceTypes` | 受支持资源类型 | 无 | `ResourceTypes[]` |
| config | `GetResourceComplianceTimeline` | 单资源合规时间线 | `ResourceId` `ResourceType` `StartTime` `EndTime` | `ResourceComplianceTimeline.*` |
| sas | `DescribeCheckWarningSummary` | 基线检查汇总 | `CurrentPage` `PageSize` `Lang` | `WarningSummarys[]`、`Count` |
| sas | `DescribeCheckWarnings` | 基线检查明细 | `RiskId` 或 `Uuid`、`CurrentPage` | `CheckWarnings[]`（`Item`/`Status`） |
| sas | `DescribeCloudCenterInstances` | 资产清单/在线状态 | `CurrentPage` `PageSize` `Criteria` | `Instances[]`（`InstanceId`/`Region`）、`TotalCount` |
| sas | `DescribeVulList` | 漏洞清单（分页） | `Type` `CurrentPage` `PageSize` | `VulRecords[]`（`Name`/`Level`/`Status`） |
| sas | `GetSecurityScoreRule` | 安全分规则配置 | `Lang` | `SecurityScoreRule.*` |
| actiontrail | `DescribeTrails` | 是否存在全地域全事件跟踪（P9） | `IncludeShadowTrails` | `TrailList[].Name/.HomeRegion/.IsMultiRegionTrail/.Status` |
| actiontrail | `LookupEvents` | 事件抽查（留存/防篡改佐证） | `StartTime` `EndTime` `MaxResults` `NextToken` | `Events[]`、`NextToken` |
| resourcemanager | `ListAccounts` | 多账号边界枚举 | `PageNumber` `PageSize` | `Accounts[]`（`AccountId`/`Status`）、`TotalCount` |
| sts | `GetCallerIdentity` | 身份回显（P4） | 无 | `AccountId` `Arn` `UserId` |

> `sas GetSecurityScoreRule` 与部分响应字段标注为待核实：`aliyun sas --help` 不列出即从
> registry / 本表删除（不保留"可能有用"的条目）。

## 3. 调用与属主

| 产品 | 调用路径 | 说明 |
|---|---|---|
| config | `./scripts/mlps-harness-wrapper.sh <Action>` | 本 skill 属主；省略产品名默认 `config` |
| sts | `./scripts/mlps-harness-wrapper.sh sts GetCallerIdentity` | 本 skill 属主；**禁止裸调 `aliyun sts`**（会产生 `entrypoint="direct"` 审计失败） |
| sas | `../alicloud-sas-ops/scripts/sas-harness-wrapper.sh <Action>` | 非属主，本 wrapper 会 exit 2 |
| actiontrail | `../alicloud-actiontrail-ops/scripts/actiontrail-harness-wrapper.sh <Action>` | 非属主 |
| resourcemanager | `../alicloud-resourcemanager-ops/scripts/resourcemanager-harness-wrapper.sh <Action>` | 非属主 |
| 资源级配置读取（ECS/RDS/SLB/VPC…） | 对应 `alicloud-<product>-ops` wrapper | 用于补充 `api_response` 证据 |

跨产品调用必须共享 `HARNESS_SESSION_ID`，证据落同一个 `evidence/` 目录，`source.service`
写真实产品名（不是 `config`）。

## 4. 请求/响应形状

```bash
# config：分页 + JSON 数组参数
./scripts/mlps-harness-wrapper.sh ListConfigRules --PageNumber 1 --PageSize 50
./scripts/mlps-harness-wrapper.sh GetDiscoveredResourceCounts \
  --ResourceTypes '["ACS::RDS::DBInstance","ACS::SLB::LoadBalancer"]'

# sts：身份
./scripts/mlps-harness-wrapper.sh sts GetCallerIdentity

# actiontrail：时间窗口（跨平台日期，二选一分支）
./scripts/mlps-harness-wrapper.sh LookupEvents \
  --StartTime "$(date -u -d '7 days ago' +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -v-7d +%Y-%m-%dT%H:%M:%SZ)" \
  --EndTime "$(date -u +%Y-%m-%dT%H:%M:%SZ)" --MaxResults 50
```

写入证据时的最小切片（`evidence/EV-0001.json` 要点）：

```jsonc
{
  "evidence_id": "EV-0001",
  "type": "api_response",
  "control_ids": ["GB/T 22239-2019:8.1.4.3.b"],
  "source": {
    "account_id": "1234567890123456",
    "region": "cn-hangzhou",
    "service": "config",
    "api": "DescribeEvaluationResults",
    "params_ref": "evidence/EV-0001.params.json",
    "trace_id": "skillopt-20261210-101500-abc123"
  },
  "collected_at": "2026-12-10T02:15:03Z",
  "payload_ref": "evidence/EV-0001.payload.json",
  "payload_sha256": "9f2c…f10",
  "redactions": ["/EvaluationResults/0/EvaluationResultIdentifier/ResourceId"],
  "claims": [
    {"path": "$.EvaluationResults.EvaluationResultList[0].ComplianceType", "op": "eq", "value": "COMPLIANT"}
  ],
  "method": "cli",
  "freshness": {"as_of": "2026-12-10T02:15:03Z", "ttl_hours": 168, "stale": false}
}
```

`claims[].path` 是**相对 payload 的 JSONPath**，判定时按 `evidence_spec.predicate` 复算；
`verdict_hint` 只是提示，不参与判定；`payload` 必须先脱敏再落盘（`INV-08` 在渲染前还会再查一次）。

## 5. 分页与配额

| 产品 | 分页参数 | 终止条件 | 备注 |
|---|---|---|---|
| config | `PageNumber` + `PageSize`（单页 ≤ 100） | 取满 `TotalCount` | 只读重试安全 |
| sas | `CurrentPage` + `PageSize` | 取满 `TotalCount` | 未开通 ⇒ DEGRADED |
| actiontrail | `MaxResults` + `NextToken` | `NextToken` 为空 | 单次窗口太大易触发限流，按 7 天切片 |
| resourcemanager | `PageNumber` + `PageSize` | 取满 `TotalCount` | 多账号需要管理账号权限 |

限流（`Throttling.*`）：指数退避 1s→2s→4s，最多 3 次；仍失败记 DEGRADED 并把相关条款标
`unknown`。禁止通过切换账号/区域"再试"来绕过限流。

## 6. 边界与红线

| 红线 | 说明 |
|---|---|
| 只读 | 只用 §2 表内 action；写 action（`StartConfigRuleEvaluation`、`StartConfigurationRecorder`、`StopConfigRules`、`DeleteConfigRules`）需当前会话显式确认并记录 `user_confirmation`，默认拒绝 |
| 不抽全量 | 边界用计数 API 确认（`GetDiscoveredResourceCounts` / SAS 资产数 / `ListAccounts`），不拉全量明细 |
| 不猜字段 | 响应里没有的路径不写进 `claims`；`predicate` 必须能对 payload 复算 |
| 不冒充 | Config 规则合规 ≠ 条款符合；平台侧材料不可得 ⇒ 标 `unverified`，不写 `na` |
