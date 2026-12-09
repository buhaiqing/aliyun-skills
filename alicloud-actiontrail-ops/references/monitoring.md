# Monitoring — Alibaba Cloud ActionTrail (操作审计)

## Overview

ActionTrail itself is a monitoring and audit service. This reference covers how to
monitor the health of ActionTrail delivery, and how to use ActionTrail data to monitor
other Alibaba Cloud services.

## ActionTrail Delivery Monitoring

### Delivery Health (CLI)

`GetTrailStatus` is the CLI-reachable source of truth for delivery health:

```bash
aliyun actiontrail GetTrailStatus --Name {{user.trail_name}}
```

| Field | Meaning | Healthy value |
|-------|---------|---------------|
| `IsLogging` | Trail is actively delivering | `true` |
| `LatestDeliveryTime` | Last **successful** delivery | recent (within minutes/hours) |
| `LatestDeliveryError` | Last OSS delivery failure message | empty |
| `LatestDeliveryLogServiceTime` | Last SLS delivery timestamp | recent |
| `LatestDeliveryLogServiceError` | Last SLS delivery failure message | empty |
| `OssBucketStatus` | OSS bucket reachable | `true` |
| `SlsLogStoreStatus` | SLS logstore reachable | `true` |

### Delivery Metrics (SDK-only)

`DescribeTrailDeliveryMetricData` is **not exposed by the CLI** (`aliyun actiontrail
--help` — 48 OpenAPI operations, 46 CLI operations). Use the JIT Go SDK:

```go
resp, err := client.DescribeTrailDeliveryMetricData(
    &actiontrail.DescribeTrailDeliveryMetricDataRequest{
        MetricName: tea.String("delivery_oss_fail_count"), // or delivery_oss_success_count,
                                                           // delivery_sls_success_count, delivery_sls_fail_count
        TrailName:  tea.String("{{user.trail_name}}"),
        StartTime:  tea.String("2026-05-09T00:00:00Z"),
        EndTime:    tea.String("2026-05-10T00:00:00Z"),
        Period:     dara.Int64(3600), // int64; seconds; min 60, multiple of 60; 60/900/3600 recommended
    })
// resp.Body.MetricList[] -> { Count, Timestamp(ms) }
```

The four `MetricName` values: `delivery_sls_success_count`, `delivery_sls_fail_count`,
`delivery_oss_success_count`, `delivery_oss_fail_count`.

### Trail Status Overview

```bash
aliyun actiontrail DescribeTrails | jq '[.TrailList[]? | {name: .Name, status: .Status, region: .HomeRegion, allRegion: (.TrailRegion == "All")}]'
```

`Status`: `Enable` (delivering) / `Disable` (stopped) / `Fresh` (created, never started).

## Alerting with ActionTrail + SLS

When ActionTrail delivers events to SLS, configure SLS alert rules on the event patterns:

1. **Create a trail** with SLS delivery destination
2. **Configure SLS alert rules**:
   - Root account login events
   - Failed API calls (high error rate)
   - Unauthorized access attempts
   - Resource deletion events
   - Security group modifications
3. **Set up notification channels** (SMS, email, webhook)

### Example SLS Alert Queries

**Detect root account login:**

```sql
* | SELECT count(*) as login_count WHERE eventType = 'ConsoleSignin' AND userIdentity.type = 'root-account'
```

**Detect failed API calls:**

```sql
* | SELECT eventName, count(*) as error_count WHERE errorMessage != 'success' GROUP BY eventName
```

**Detect resource deletion:**

```sql
* | SELECT eventName, resourceName, userIdentity.userName WHERE eventName LIKE 'Delete%'
```

## ActionTrail Governance Metrics

Use `GetGovernanceMetrics` to assess configuration maturity:

```bash
aliyun actiontrail GetGovernanceMetrics
```

Response nests the verdict under `$.Data.GovernanceMetrics[]`; each entry carries the
governance item, its compliance state, and (when a concrete trail exists) a
`ColumnsSchema` JSON string with that trail's configuration.

This API reports whether:

- Trails are configured
- Multi-region trails exist
- SLS/OSS delivery is configured
- Insight is enabled
- Overall governance score

## Anomaly Detection with Insight

### Insight Types

| Insight Type | What It Detects | Use Case | Real-World Scenario |
|-------------|-----------------|----------|---------------------|
| `IpInsight` | Operations from unfamiliar IP addresses | Detect AccessKey theft | Hacker uses stolen AK from a new geographic region |
| `ApiCallRateInsight` | Unusual changes in API call frequency | Detect potential compromise or misconfiguration | Offboarding employee bulk-deletes resources |
| `ApiErrorRateInsight` | Unusual increase in API error rates | Detect service issues or permission problems | Deleted resource has hidden dependency — dependent calls fail |
| `AkInsight` | Unusual AccessKey call patterns | Detect AK misuse | Stolen AK used at abnormal hours or to unusual services |
| `PolicyChangeInsight` | Permission/policy changes | Detect unauthorized privilege escalation | Compromised account grants itself admin permissions |
| `PasswordChangeInsight` | Password change events | Detect account compromise | Attacker resets password after gaining access |
| `TrailConcealmentInsight` | Trail disable/deletion attempts | Detect audit evasion | Attacker disables the trail to cover tracks |

### Enable Insight

```bash
# Enable all 7 insight types for comprehensive monitoring
aliyun actiontrail EnableInsight --InsightType IpInsight
aliyun actiontrail EnableInsight --InsightType ApiCallRateInsight
aliyun actiontrail EnableInsight --InsightType ApiErrorRateInsight
aliyun actiontrail EnableInsight --InsightType AkInsight
aliyun actiontrail EnableInsight --InsightType PolicyChangeInsight
aliyun actiontrail EnableInsight --InsightType PasswordChangeInsight
aliyun actiontrail EnableInsight --InsightType TrailConcealmentInsight
```

### Query Insight Events

```bash
# Query a specific insight type (LookupAttribute — there is no --InsightType flag)
aliyun actiontrail LookupInsightEvents \
  --LookupAttribute.1.Key InsightType --LookupAttribute.1.Value IpInsight

# Query with time range (span <= 30 days, start within 90 days)
aliyun actiontrail LookupInsightEvents \
  --LookupAttribute.1.Key InsightType --LookupAttribute.1.Value ApiCallRateInsight \
  --StartTime "2026-05-01T00:00:00Z" \
  --EndTime "2026-05-15T23:59:59Z" \
  --MaxResults 50
```

Response events live at `$.Events[]` (same envelope as `LookupEvents`, with
`eventCategory: "Insight"` and an `insightDetails` block).

## Dashboards

### Key Metrics to Track

| Metric | Source | Purpose |
|--------|--------|---------|
| Trail count | `aliyun actiontrail DescribeTrails \| jq '.TrailList \| length'` (CLI) / `DescribeUserTrailCount` (SDK) | Ensure quota (5/region) not exceeded |
| Trails with active logging | `GetTrailStatus` per trail | Detect disabled trails |
| Delivery errors | `GetTrailStatus` → `LatestDeliveryError` / `LatestDeliveryLogServiceError` | Monitor delivery health |
| Delivery volume | `DescribeTrailDeliveryMetricData` (SDK-only) | Track delivered event volume |
| Event volume trend | `DescribeUserLogCount --StartDate <d> --EndDate <d>` (`$.Data.Counts[]`) | Track audit data growth |
| Alert count trend | `DescribeUserAlertCount --StartDate <d> --EndDate <d>` (`$.Data.Counts[]`) | Monitor security events |
| Insight event volume | `GetInsightsEventsCount --Date <yyyy-MM-dd>` (`$.Data[].Count`) | Track anomaly volume |
| Governance score | `GetGovernanceMetrics` (`$.Data.GovernanceMetrics[]`) | Track compliance maturity |

### Recommended Monitoring Frequency

| Check | Frequency | Action on Failure |
|-------|-----------|-------------------|
| Trail status | Daily | Re-enable logging if disabled |
| Delivery health (`LatestDeliveryError`) | Hourly | Investigate delivery failures |
| Insight events | Daily | Review anomalies |
| Governance score | Weekly | Improve configuration |
| Trail count | Weekly | Clean up unused trails |

## Multi-Metric Anomaly Inspection

### Supported Anomaly Patterns

| Pattern | Metrics Involved | Detection Logic | Severity | Interpretation |
|---------|-----------------|-----------------|----------|----------------|
| AK 篡改模式 | `IpInsight` + `AkInsight` + `ApiCallRateInsight` | 新 IP + 异常 AK 调用 + 调用率突增 3x+ | Critical | AccessKey 可能被盗用并正在执行批量操作 |
| 权限提升+审计隐藏 | `PolicyChangeInsight` + `TrailConcealmentInsight` | 策略变更后 5 min 内 Trail 被禁用 | Critical | 攻击者提权后试图关闭审计 |
| 密码重置+异地登录 | `PasswordChangeInsight` + `IpInsight` | 密码变更后来自新 IP 的登录 | Critical | 账户可能被接管 |
| API 错误风暴 | `ApiErrorRateInsight` + `ApiCallRateInsight` | 错误率突增 AND 总调用量下降 | Warning | 可能资源删除导致级联依赖不可用 |
| 大规模删除事件 | `LookupEvents` (`EventName` 前缀 `Delete`) + `GetGovernanceMetrics` | 删除事件 > 10/5 min + 审计配置评分下滑 | Critical | 批量删除资源，可能是恶意操作或配置脚本错误 |
| Root 账户异常活动 | `LookupEvents` (`EventType=ConsoleSignin`, root) + `IpInsight` | Root 登录 + 来自新 IP 或新区域 | Warning | Root 账户异常登录，需立即验证 |

### Recovery & Cross-Skill Delegation

| Pattern | Primary Skill | Delegated Skill | Action |
|---------|--------------|-----------------|--------|
| AK 篡改 | `alicloud-actiontrail-ops` | `alicloud-ram-ops` (禁用/轮转 AK) | 立即禁用可疑 AK |
| 权限+审计隐藏 | `alicloud-actiontrail-ops` | `alicloud-ram-ops` (审计权限变更) | 恢复 Trail + 审计权限变更记录 |
| 批量删除 | `alicloud-actiontrail-ops` | 产品 Skill (如 `alicloud-ecs-ops`) | 确认删除事件并恢复资源 |

## Alert Storm Handling

1. **Aggregate by userIdentity**: Multiple Insight events for same user → single security event
2. **Prioritize by severity**: `TrailConcealmentInsight` and `PolicyChangeInsight` always take priority over `ApiErrorRateInsight`
3. **Correlate time window**: Multiple Insight events within ±2 min of each other likely share the same root actor

## Alert-Driven Diagnostic Decision Tree

```text
[ActionTrail Alert/Insight Event]
    │
    ├── Step 1: Verify event — Check Insight event details and timestamp
    │
    ├── Step 2: Check user activity — Lookup all events for userIdentity in time window
    │
    ├── Step 3: Multi-insight correlation — Check if multiple Insight types fire for same user
    │       └── Match anomaly pattern from table above
    │
    ├── Step 4: Cross-Skill diagnosis
    │       ├── If user AK change → Delegate to `alicloud-ram-ops`
    │       ├── If resource deletion → Delegate to affected product skill
    │       └── If trail disabled → Re-enable trail immediately
    │
    └── Step 5: Generate security incident report
```