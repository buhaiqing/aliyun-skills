<!-- markdownlint-disable MD003 MD013 MD022 MD024 MD034 MD041 MD060 -->

# Monitoring — Alibaba Cloud Cloud Config (配置审计)

## Overview

Cloud Config is a **governance/audit service**, not an application workload. It
has no servers, no agent, and **no product-owned CloudMonitor metric namespace**.
The documented CloudMonitor integration is **event-based** (system events), and
the documented observability surfaces are:

| Surface | What it tells you | Evidence |
|---------|-------------------|----------|
| Recorder status | Is the service enabled and collecting? | `DescribeConfigurationRecorder` |
| Delivery channels | Are snapshots/history/events shipped, and to where? | `DescribeDeliveryChannels` (2019-01-08), `GetConfigDeliveryChannel` (2020-09-07, SDK) |
| Integrated services | Are EventBridge / CloudMonitor deliveries on? | `ListIntegratedService` (2020-09-07, SDK) |
| Delivered data | Freshness, volume, and content of the audit stream | SLS query / OSS object listing / MNS consumer lag |
| API + trace layer | Error rate, throttling, wrapper bypass | `.runtime/traces/` from the harness wrapper |

> **No product metrics.** Cloud Config does not publish a documented
> `acs_config`-style CloudMonitor metric namespace. **UNVERIFIED:** whether any
> such namespace exists in a given account — it is absent from the product
> documentation used for this skill. Do not build dashboards or metric alarms
> on it. Derive the numbers you need from delivered data (SLS SQL) or from the
> read APIs below; those derived values are **yours**, not product metrics.

## Delivery Channels (Resource Data)

### What each channel can receive

| Content | `dataType` in SLS | SLS | OSS | MNS |
|---------|-------------------|-----|-----|-----|
| Configuration change history | `ConfigurationItemChangeNotification` | Yes | Yes | Yes |
| Resource scheduled snapshot | `ConfigurationSnapshot` | Yes | Yes | No |
| Compliance snapshot (compliant + non-compliant) | `CompliantSnapshot` | Yes | No | No |
| Non-compliance event | `NonCompliantNotification` | Yes | No | Yes |

- **Scheduled snapshots** default to **00:00 and 12:00 (UTC+8)**, that is
  `16:00Z` and `04:00Z`. The 2020-09-07 channel object exposes the schedule as
  `DeliverySnapshotTime` in `HH:mmZ` (UTC).
- **SLS large files:** if a delivered file exceeds **1 MB** and
  `OversizedDataOSSTargetArn` is **not** set, the file is **dropped** (not
  truncated, not retried). Set the oversized target if large configuration
  documents matter.
- **MNS filters:** `DeliveryChannelCondition` can restrict a topic to a minimum
  risk level (`{"filterType":"RuleRiskLevel","value":"1","multiple":false}`,
  `1` = high, `2` = medium, `3` = low) and/or specific resource types
  (`{"filterType":"ResourceType","values":["ACS::ECS::Instance"],"multiple":true}`).
- **Limits:** 5 delivery tasks per account and 5 per account group.
- **Billing:** the delivery task itself is not charged; SLS / OSS / MNS charges
  apply on the destination side. See
  [well-architected-assessment.md](well-architected-assessment.md) §2.4.

### Channel state (read-only)

```bash
# 2019-01-08 read; the write op PutDeliveryChannel is deprecated.
./scripts/config-harness-wrapper.sh DescribeDeliveryChannels \
  | jq '.DeliveryChannels[] | {
      id: .DeliveryChannelId,
      name: .DeliveryChannelName,
      type: .DeliveryChannelType,
      status: .Status,
      change: .ConfigurationItemChangeNotification,
      snapshot: .ConfigurationSnapshot,
      noncompliant: .NonCompliantNotification
    }'
```

`Status` is `1` (enabled) or `0` (disabled). The 2019-01-08 response does **not**
expose the SLS compliance-snapshot toggle; read it with the 2020-09-07
`GetConfigDeliveryChannel` API (SDK/OpenAPI only, field `CompliantSnapshot`).

```bash
# 2020-09-07 only — requires the JIT Go SDK path, not `aliyun config`.
# GetConfigDeliveryChannel(DeliveryChannelId) returns:
#   Status, DeliveryChannelType, DeliveryChannelTargetArn,
#   DeliveryChannelAssumeRoleArn, DeliveryChannelCondition,
#   ConfigurationSnapshot, CompliantSnapshot,
#   ConfigurationItemChangeNotification, NonCompliantNotification,
#   DeliverySnapshotTime, OversizedDataOSSTargetArn
```

### Target ARN forms (validate before blaming delivery)

| Type | `DeliveryChannelTargetArn` |
|------|----------------------------|
| OSS | `acs:oss:{RegionId}:{Aliuid}:{bucketName}` |
| MNS | `acs:mns:{RegionId}:{Aliuid}:/topics/{topicName}` |
| SLS | `acs:log:{RegionId}:{Aliuid}:project/{projectName}/logstore/{logstoreName}` |
| Delivery role | `acs:ram::{Aliuid}:role/aliyunserviceroleforconfig` |

## EventBridge (Event-Driven Notifications)

Cloud Config can forward **configuration change events** and **non-compliance
events** to EventBridge. Enable/disable them under
**投递 > 投递至集成服务** in the console, or with the 2020-09-07
`UpdateIntegratedServiceStatus` API (write; requires confirmation).

| Integrated service | Event type | Default switch |
|--------------------|------------|----------------|
| EventBridge | 配置变更事件 (`ConfigurationItemChangeNotification`) | **Off** |
| EventBridge | 不合规事件 (`NonCompliantNotification`) | **On** |
| CloudMonitor | 配置变更事件 (`ConfigurationItemChangeNotification`) | **Off** |
| CloudMonitor | 不合规事件 (`NonCompliantNotification`) | **On** |

**Cross-account rule:** only `NonCompliantNotification` is supported for
account-group (aggregated) delivery — the integrated-service record exposes
`AggregatorDeliveryDataType` with exactly that value. Do not promise
cross-account change-history delivery through EventBridge.

### Event identity

Events are CloudEvents 1.0. The event **source is the resource's own cloud
service**, not `config`:

| Field | Value |
|-------|-------|
| `source` | `acs.<service>` — example `acs.ram` for a RAM role |
| `type` (change) | `<service>:Config:ConfigurationItemChangeNotification` — example `ram:Config:ConfigurationItemChangeNotification` |
| `type` (non-compliance) | `<service>:Config:NonCompliantNotification` — example `ram:Config:NonCompliantNotification` |
| `data.dataType` | `ConfigurationItemChangeNotification` or `NonCompliantNotification` |
| `data.accountId` | Owning account / member account |
| `data.resourceType` | `ACS::<Service>::<Type>` |
| `data.resourceId`, `data.regionId`, `data.captureTime` | Resource identity and capture timestamp (ms) |
| `data.riskLevel` | `Critical` / `Warning` / `Info` (non-compliance only) |

> One older product sample renders the same event type without the `Config:`
> segment (`ram:ConfigurationItemChangeNotification`). Confirm the exact string
> in the console event-pattern selector before wiring a rule; do not hard-code
> a guess.

### Event pattern (example: RAM role changes)

```json
{
  "source": ["acs.ram"],
  "type": [
    "ram:Config:ConfigurationItemChangeNotification",
    "ram:Config:NonCompliantNotification"
  ]
}
```

### Integration status (2020-09-07, SDK only)

```text
ListIntegratedService() ->
  Data[]: {
    ServiceCode: eventbridge | cms | bpstudio,
    ServiceName, Status (true/false),
    IntegratedTypes: "ConfigurationItemChangeNotification,NonCompliantNotification",
    AggregatorDeliveryDataType: "NonCompliantNotification"
  }

GetIntegratedServiceStatus(ServiceCode) -> single-service status
```

`Status=false` means the toggle is off even if the channel itself is healthy —
this is the first thing to check when "EventBridge receives nothing".

## CloudMonitor (System Events, Not Metrics)

Cloud Config integrates with CloudMonitor through **system events**:

1. Console → 云监控 → **事件中心 > 系统事件**.
2. Filter **产品 = 配置审计**, **事件类型 = 不合规事件** (and, if enabled,
   **配置变更事件**).
3. Alarm with a **system-event alarm rule** (报警服务 → 事件报警), routing to
   contacts, DingTalk/Feishu/WeCom/Slack/webhook.

Because there is no metric namespace, **do not** look for metric alarms,
dashboards, or `acs_config` series. If you need charts and thresholds, compute
them from the delivered data and alarm in SLS (next section).

Check the toggle state with `ListIntegratedService` (`ServiceCode=cms`). The
console switch lives under **投递 > 投递至集成服务 > 云监控 > 不合规事件**
(per-account and account-group switches).

## Derived Health Signals

These are **derived** by the operator from documented fields — not product
metrics. The thresholds are starting points; tune per account size.

| Signal | Evidence | Healthy (example) | If unhealthy |
|--------|----------|-------------------|--------------|
| Recorder healthy | `DescribeConfigurationRecorder` → `ConfigurationRecorderStatus` | `REGISTERED` | Enable/repair; check `CreateSLRFail`, `CloudConfigServiceRoleNotExisted` |
| Scope non-empty and intentional | Recorder `ResourceTypes` | > 0 and matches policy | Widen with confirmation; custom scope does not auto-add new services |
| Delivery channel enabled | `DescribeDeliveryChannels` → `Status` | ≥ 1 channel `Status=1` | Create/repair channel |
| Delivery content matches policy | channel booleans | Change history + snapshots (+ events) as required | Toggle content; note 2019-01-08 cannot read the SLS compliance toggle |
| Delivery freshness | SLS `max(captureTime)` | Within ~1h on an active account | Check target, role, oversized-file drop |
| Snapshot cadence | `max(captureTime)` where `dataType='ConfigurationSnapshot'` | ≤ 24h old | Verify `DeliverySnapshotTime`, channel status |
| Non-compliance events flowing | SLS count where `dataType='NonCompliantNotification'` | > 0 when non-compliant resources exist | Check EventBridge/CMS/`NonCompliantNotification` toggle |
| Integration toggles | `ListIntegratedService` (SDK) | `Status=true` for required services | `UpdateIntegratedServiceStatus` (write, confirm) |
| Rule quota headroom | `ListConfigRules` → `TotalCount` | ≤ 200, with headroom | Remove unused rules with confirmation; request quota |
| Delivery task headroom | channel count | ≤ 5 per account/group | Consolidate channels |
| API failure rate | wrapper traces | < 1% failed `config` calls | Open [troubleshooting.md](troubleshooting.md) with `RequestId` |

Quick probe:

```bash
./scripts/config-harness-wrapper.sh DescribeConfigurationRecorder \
  | jq -r '.ConfigurationRecorder.ConfigurationRecorderStatus'
./scripts/config-harness-wrapper.sh DescribeDeliveryChannels \
  | jq -r '.DeliveryChannels[] | "\(.DeliveryChannelType)\t\(.Status)\t\(.DeliveryChannelTargetArn)"'
./scripts/config-harness-wrapper.sh DescribeComplianceSummary \
  | jq '.ComplianceSummary'
```

## SQL Analysis on SLS-Delivered Data

**Prerequisites:** the logstore must have an index. A logstore created from the
Cloud Config console has **no preset index**; enable indexing (and JSON field
types) in SLS before analysis. Delegate dashboard/alert construction to
`alicloud-sls-ops`.

### Change volume by resource type (last 7 days)

```sql
* | SELECT resourceType, count(*) AS changes
FROM log
WHERE dataType = 'ConfigurationItemChangeNotification'
  AND captureTime >= to_unixtime(now()) * 1000 - 604800000
GROUP BY resourceType
ORDER BY changes DESC
LIMIT 20
```

### Daily change volume (last 14 days)

```sql
* | SELECT date_format(from_unixtime(captureTime / 1000), '%Y-%m-%d') AS day,
         count(*) AS changes
FROM log
WHERE dataType = 'ConfigurationItemChangeNotification'
GROUP BY date_format(from_unixtime(captureTime / 1000), '%Y-%m-%d')
ORDER BY day DESC
LIMIT 14
```

### Top non-compliant rules by resource count (compliance snapshots)

```sql
* | SELECT configRuleName, riskLevel, count(*) AS non_compliant_resources
FROM log
WHERE dataType = 'CompliantSnapshot' AND complianceType = 'NON_COMPLIANT'
GROUP BY configRuleName, riskLevel
ORDER BY non_compliant_resources DESC
LIMIT 20
```

### Removed resources by type

```sql
* | SELECT resourceType, count(*) AS removals
FROM log
WHERE dataType = 'ConfigurationItemChangeNotification'
  AND resourceEventType = 'REMOVE'
GROUP BY resourceType
ORDER BY removals DESC
LIMIT 20
```

Notes:

- `captureTime` is epoch **milliseconds**; divide by 1000 before
  `from_unixtime`.
- `resourceEventType` values observed in product samples are `DISCOVERED` and
  `REMOVE`; confirm any other value against your own data before filtering.
- Non-compliance events nest the rule under
  `evaluationResultIdentifier.evaluationResultQualifier.configRuleName`.
  Compliance snapshots expose `configRuleName` at the top level — prefer them
  for rule-level aggregation.
- An empty result is ambiguous: it can mean "nothing changed", "delivery is
  broken", or "the index is wrong". Cross-check channel state before alerting
  on absence.

## Recommended Alerts

| Alert | Source | Route | Notes |
|-------|--------|-------|-------|
| Non-compliant high-risk resource appears | EventBridge `NonCompliantNotification` or CMS system event | SLS alert / FC / CMS event alarm | Include `riskLevel`, `accountId`, `resourceType` |
| Delivery data stale > 2h (active account) | SLS `max(captureTime)` | SLS alert | Pair with channel `Status` to avoid false alarms on quiet accounts |
| Recorder not `REGISTERED` | Scheduled `DescribeConfigurationRecorder` | Ticket to platform team | Covers accidental service shutdown |
| Rule added/disabled/deleted | ActionTrail (`config:PutConfigRule`, `StopConfigRules`, `DeleteConfigRules`) | Audit review | Config does not record who changed the rule |
| Integration toggle off | `ListIntegratedService` (SDK) | Weekly governance check | Event-driven alerting silently stops |
| Delivery task count near 5 | channel count | Governance review | Prevent failed channel creation |

## Observability Boundaries

- **Who changed a resource:** Cloud Config records state, not API callers.
  Delegate to `alicloud-actiontrail-ops` (`config:*` management events).
- **10-minute window:** intra-window churn can be invisible; never claim
  per-mutation forensics from this service.
- **Async delivery:** absence of SLS/OSS/MNS data at time *T* is not proof that
  nothing changed; verify target and role first.
- **No metric namespace:** CloudMonitor integration is event-based; dashboards
  must be built from delivered data.
- **Retention:** configuration history is retained for 10 years by the product;
  downstream retention in SLS/OSS is your choice and your cost.

## Related

- [troubleshooting.md](troubleshooting.md) — delivery and permission errors.
- [well-architected-assessment.md](well-architected-assessment.md) — cost and
  reliability of delivery.
- [core-concepts.md](core-concepts.md) — 10-minute window, retention, quotas.
- [api-sdk-usage.md](api-sdk-usage.md) — 2020-09-07 channel/integration APIs.
