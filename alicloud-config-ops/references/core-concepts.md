<!-- markdownlint-disable MD003 MD013 MD022 MD024 MD034 MD041 MD060 -->

# Core Concepts — Alibaba Cloud Cloud Config (配置审计)

## What is Cloud Config?

配置审计 (Cloud Config, API product **Config**) is a resource audit service. It does three
things and nothing else:

- **Configuration history** — records every configuration change of monitored resources
- **Compliance audit** — evaluates those resources against managed or custom rules
- **Delivery** — ships snapshots, change history, and non-compliance events to SLS / OSS / MNS

It is **not** an API-call audit log (that is ActionTrail) and **not** a host security product
(that is Security Center). See [Boundaries](#boundaries-vs-adjacent-products).

| Property | Value |
|---|---|
| Product | Config (配置审计) |
| CLI API version | `2019-01-08` (25 operations, some deprecated) |
| Current OpenAPI version | `2020-09-07` (account groups, compliance packs, remediation — SDK/OpenAPI only) |
| Endpoint (中国站 / 国际站) | `config.cn-shanghai.aliyuncs.com` / `config.ap-southeast-1.aliyuncs.com` |
| Endpoint is site-level, not region-level | follows the account's site, not the target region ([集成概览](https://help.aliyun.com/zh/document_detail/2402069.html)) |
| RAM action prefix | `config:` |

## Product Model

```text
Cloud service resource query APIs
        │
        ▼
监控范围 Monitoring scope  (whitelist of resource TYPES)
        │   one configuration record per 10-minute window
        ▼
跨地域资源清单 Inventory ──────► 配置变更历史 Configuration timeline (retained 10 years)
        │
        ▼
合规评估 Compliance evaluation
  (managed rule / custom FC rule; change-triggered or scheduled)
        │
        ├──► 修正 Remediation (OOS template / custom FC function)
        └──► 投递 Delivery (SLS / OSS / MNS)
```

Everything the CLI can read is a projection of this pipeline: inventory → timeline → evaluation.

## Key Concepts

| Concept | Meaning |
|---|---|
| **资源类型 ResourceType** | Grouping of entities, in `ACS::{Service}::{Resource}` form (e.g. `ACS::ECS::Instance`). The unit of monitoring scope. |
| **监控范围 Monitoring scope** | The set of monitored resource types. Granularity is the **resource type**, never an individual resource. |
| **资源清单 Inventory** | Cross-region aggregate of all resources of monitored types. One row per resource per region. |
| **资源配置详情 Configuration** | Full JSON configuration of a resource at a point in time (`Configuration` string field). |
| **配置变更历史 Configuration timeline** | Ordered configuration snapshots; each node carries `ConfigurationDiff` and the operation event. |
| **合规检测历史 Compliance timeline** | Ordered evaluation records produced when a rule evaluates a resource. |
| **规则 Rule** | A function (managed, or a Function Compute function) plus scope + trigger. States: `ACTIVE` / `EVALUATING` / `INACTIVE`. |
| **规则模板 Managed rule** | Alibaba-provided rule (`SourceOwner=ALIYUN`); custom rules use `CUSTOM_FC` and a function ARN. |
| **合规包 Compliance pack** | A curated set of rules for one compliance scenario (CIS, PCI-DSS, 等保, …). |
| **合规库 Compliance library** | Catalog of compliance-pack templates and rule templates used to seed rules/packs. |
| **账号组 Account group (Aggregator)** | Management account's unit for centrally managing a subset of members. Members cannot modify group rules. |
| **管理账号 / 成员** | Resource Directory management account / member account. Account groups live above members. |
| **投递渠道 Delivery channel** | Target for resource data: `SLS`, `OSS`, or `MNS`. |
| **修正 Remediation** | Automated correction of a non-compliant resource via OOS template or custom function. |

## Collection Semantics

### 10-minute window

Cloud Config senses configuration change in **10-minute windows**. A resource that changes and is
changed back inside the same window may leave **no trace**. Do not use the timeline as a
transaction log for sub-10-minute incidents.

### 10-year retention

Configuration change history is retained **10 years by default**. Retention is therefore not a
reason to export to OSS/SLS for compliance archives — export for query/join convenience, not for
durability.

### Scope behaviour

| Scope setting | Effect |
|---|---|
| Default (all resource types) | Newly onboarded cloud services are **automatically** added to scope |
| Custom resource types | Newly onboarded services are **not** added automatically — re-check `GetSupportedResourceTypes` |

### Timeline start points

| Resource | Timeline starts at |
|---|---|
| Existing when the service was enabled | Service activation time |
| Created after activation | Resource creation time |

## Resource States and Compliance Results

### Resource state

| Field | Value | Meaning |
|---|---|---|
| `ResourceDeleted` | `1` | 保有中 (exists) — also the **default query filter** |
| `ResourceDeleted` | `0` | 已删除 (deleted) |

Deleted resources stay queryable: pass `ResourceDeleted=0` to `ListDiscoveredResources` to audit
resources that no longer exist. `ResourceDeleted` is a lifecycle flag; it is unrelated to
`ResourceStatus`.

`ResourceStatus` is **free text defined by each cloud service** and may be empty (OSS buckets have
no status). Observed values include `Running`, `Stopped`, `InUse`. Never hardcode an enum.

### Compliance result

| `ComplianceType` | Meaning |
|---|---|
| `COMPLIANT` | 合规 |
| `NON_COMPLIANT` | 不合规 |
| `NOT_APPLICABLE` | 不适用 (rule scope does not cover this resource) |
| `INSUFFICIENT_DATA` | 数据不充分 (evaluation could not decide) |

`NOT_APPLICABLE` is not a pass. `INSUFFICIENT_DATA` usually means a broken custom rule — check
`DescribeConfigRule.ConfigRule.evaluationStatus.lastErrorCode`.

The console also shows **已忽略 (ignored)**. Ignoring is an evaluation-result operation exposed only
in the 2020-09-07 API (`IgnoreEvaluationResults` / `RevertEvaluationResults`); the 2019-01-08
`ComplianceType` filter has no `IGNORED` value.

### Rule risk level

| `RiskLevel` | Meaning |
|---|---|
| `1` | 高风险 |
| `2` | 中风险 |
| `3` | 低风险 |

### Rule trigger

| `MessageType` | Behaviour |
|---|---|
| `ConfigurationItemChangeNotification` | Evaluate on configuration change |
| `ScheduledNotification` | Evaluate on a schedule: `One_Hour` … `TwentyFour_Hours` |

## Quotas and Limits

Official limits (<https://www.alibabacloud.com/help/zh/cloud-config/latest/limits>):

| Limit | Maximum |
|---|---|
| Rules per account | 200 |
| Delivery tasks per account | 5 |
| Account groups per management account | 5 |
| Delivery tasks per account group | 5 |
| Members per account group | 200 |

Operational limits learned from the API surface:

| Limit | Value | Source |
|---|---|---|
| `PageSize` (page-number ops) | 1–100 | `ListDiscoveredResources`, `ListConfigRules` `--help` |
| `Limit` (timeline ops) | 1–100, default 10 | `GetResourceConfigurationTimeline` `--help` |
| Rule IDs per `StopConfigRules` / `DeleteConfigRules` call | ≤ 20 (comma-separated) | `--help` |

## Dependency Graph

```text
RAM credentials (config:*)
    └── Cloud Config API (config.cn-shanghai.aliyuncs.com  # 中国站; 国际站 = ap-southeast-1)
            ├── Inventory / timeline      ← cloud service resource query APIs
            ├── Rules                     ← Function Compute (custom rules)
            ├── Remediation               ← OOS templates / Function Compute
            └── Delivery                  → SLS / OSS / MNS  (delegate to those skills)
```

Cross-account reads additionally depend on Resource Directory (账号组) being enabled and on the
caller being the management account or a delegated administrator.

## Boundaries vs Adjacent Products

> This comparison is an **engineering inference**, not an official Alibaba Cloud cross-product
> matrix. Use it to route a request to the right skill; confirm details in each product's docs.

| Question | Cloud Config | ActionTrail | Security Center | Cloud Advisor (成本管家) |
|---|---|---|---|---|
| What is this resource's configuration now / historically? | **Yes** | No (records API calls, not resource state) | Partial (host/container baseline) | No |
| Who called which API, from where? | No | **Yes** | No | No |
| Is this host/container compromised or vulnerable? | No | No | **Yes** | No |
| Which resources are idle / cost-wasteful? | No | No | No | **Yes** |
| Does this resource satisfy CIS / 等保 / PCI-DSS? | **Yes** (resource config scope) | No | Partial (host baseline) | No |
| Did a resource change in the last hour? | **Yes** (10-min granularity) | Yes (API-call granularity) | No | No |

Routing rules of thumb:

- "Who deleted the disk?" → ActionTrail (the API event), then Cloud Config (the resource's last
  configuration) for impact.
- "Is this ECS instance's security group wrong?" → Cloud Config (rule + timeline), not Security Center.
- "Host has a CVE" → Security Center.
- "This EIP is idle, how much am I wasting?" → Cloud Advisor / billing skills.

## Single Points of Failure

| SPOF | Impact | Mitigation |
|---|---|---|
| Service not enabled (`ConfigurationRecorderStatus` not registered) | Empty inventory, no timeline | `DescribeConfigurationRecorder` first; `StartConfigurationRecorder` with confirmation |
| Resource type outside monitoring scope | Resources silently missing from inventory | Compare `GetSupportedResourceTypes` with recorder `ResourceTypes` |
| Deleted-resource filter left at default (`1`) | Deleted resources invisible | Pass `ResourceDeleted=0` when auditing cleanup |
| Custom rule function broken | `INSUFFICIENT_DATA`, no compliance signal | Check `ConfigRuleEvaluationStatus.lastErrorCode` |
| Delivery channel target deleted (OSS bucket / SLS project / MNS topic) | Delivery fails after the fact | Verify target ARN before changing channels; delivery ops are deprecated in CLI |
