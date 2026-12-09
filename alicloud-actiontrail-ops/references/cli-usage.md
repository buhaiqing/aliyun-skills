# CLI Usage — Alibaba Cloud ActionTrail (操作审计)

## Overview

The `aliyun` CLI (`>= 3.3.23`) exposes **46 of the 48** ActionTrail OpenAPI
operations. Confirm coverage any time with:

```bash
aliyun actiontrail --help          # Available Api List
aliyun actiontrail <Api> --help    # accepted parameters (exit 0 = exists, exit 2 = unknown API/flag)
```

Two operations are **SDK-only** — see [CLI Coverage Gaps](#cli-coverage-gaps).

## Command Structure

```bash
aliyun actiontrail <OperationName> --Parameter1 value1 --Parameter2 value2
```

- Array parameter, repeat style: `--LookupAttribute.1.Key <k> --LookupAttribute.1.Value <v>`
- `--region` is the global authentication/endpoint flag; ActionTrail APIs take **no**
  `--RegionId` parameter.
- Do **not** pass `--skillopt-*` / `--harness-*` to the native CLI — they are only
  stripped by the wrapper (`scripts/actiontrail-harness-wrapper.sh`).

### jq Best Practice (JSON Processing)

- Use `jq` for complex JSON transformations after `aliyun` commands
- Use `[]?` to safely handle empty/null arrays: `.TrailList[]?`
- Example (note the real field is `Name`, not `TrailName`):

```bash
aliyun actiontrail DescribeTrails | jq '{trails: [.TrailList[]? | {name: .Name, bucket: .OssBucketName, status: .Status}]}'
```

## CLI Operations Map

### Region Operations

| Operation | CLI Command | Description |
|-----------|-------------|-------------|
| DescribeRegions | `aliyun actiontrail DescribeRegions` | List supported regions (`$.Regions.Region[]`) |

### Trail Operations

| Operation | CLI Command | Description |
|-----------|-------------|-------------|
| CreateTrail | `aliyun actiontrail CreateTrail --Name <name> --OssBucketName <bucket>` | Create a trail |
| DescribeTrails | `aliyun actiontrail DescribeTrails` | List all trails |
| GetTrailStatus | `aliyun actiontrail GetTrailStatus --Name <name>` | Get trail status |
| UpdateTrail | `aliyun actiontrail UpdateTrail --Name <name> --OssBucketName <bucket>` | Update trail config |
| DeleteTrail | `aliyun actiontrail DeleteTrail --Name <name>` | Delete a trail |
| StartLogging | `aliyun actiontrail StartLogging --Name <name>` | Enable trail logging |
| StopLogging | `aliyun actiontrail StopLogging --Name <name>` | Disable trail logging |

> Trail count is `DescribeUserTrailCount` (SDK-only) — derive it from
> `DescribeTrails | jq '.TrailList | length'` when using the CLI.

### Event Operations

| Operation | CLI Command | Description |
|-----------|-------------|-------------|
| LookupEvents | `aliyun actiontrail LookupEvents --LookupAttribute.1.Key <k> --LookupAttribute.1.Value <v>` | Search historical events (no filter = last 7 days) |

**LookupAttribute contract** (one or two items per call; exact, case-sensitive match):

| Key | Value | Example |
|-----|-------|---------|
| ServiceName | Cloud service name | `Ecs` |
| EventName | Event name | `DeleteInstances` |
| User | Caller name | `Alice` |
| EventId | Event ID | `6EEC3A76-...` |
| ResourceType | Resource type | `ACS::ECS::Instance` |
| ResourceName | Resource name | `i-bp1...` |
| EventRW | Read/write type | `Read` / `Write` |
| EventAccessKeyId | AccessKey ID of the event | `LTAI...` |
| SensitiveAction | Whether the event is sensitive | `true` |
| SourceIpAddress | Source IP | `192.168.1.1` |
| EventType | Event type | `ConsoleSignin` |
| RoleName | Role name | `AliyunServiceRoleForActionTrail` |

**Allowed key pairs:** `ServiceName` + (`EventName`|`User`|`PrincipalId`|`RoleName`|
`ResourceName`|`EventRW`|`SensitiveAction`|`EventType`); `ResourceName` + (`ResourceType`|
`EventName`|`User`|`RoleName`|`ServiceName`); `EventType` + `EventName`. Same key twice →
the second value wins; more than two → only the first two apply.

### AccessKey Audit Operations

| Operation | CLI Command | Description |
|-----------|-------------|-------------|
| GetAccessKeyLastUsedInfo | `aliyun actiontrail GetAccessKeyLastUsedInfo --AccessKey <ak>` | Get AK last used info |
| GetAccessKeyLastUsedEvents | `aliyun actiontrail GetAccessKeyLastUsedEvents --AccessKey <ak> --ServiceName <svc>` | Get AK last used events |
| GetAccessKeyLastUsedIps | `aliyun actiontrail GetAccessKeyLastUsedIps --AccessKey <ak> --ServiceName <svc>` | Get AK last used IPs |
| GetAccessKeyLastUsedProducts | `aliyun actiontrail GetAccessKeyLastUsedProducts --AccessKey <ak>` | Get AK last used products |
| GetAccessKeyLastUsedResources | `aliyun actiontrail GetAccessKeyLastUsedResources --AccessKey <ak> --ServiceName <svc>` | Get AK last used resources |

> The parameter is `--AccessKey` (not `--AccessKeyId`). `Events`/`Ips`/`Resources`
> **require** `--ServiceName`; they also accept `--PageSize` and `--NextToken`.

### Insight Operations

| Operation | CLI Command | Description |
|-----------|-------------|-------------|
| EnableInsight | `aliyun actiontrail EnableInsight --InsightType <type>` | Enable insight |
| DisableInsight | `aliyun actiontrail DisableInsight --InsightType <type>` | Disable insight |
| GetInsightTypes | `aliyun actiontrail GetInsightTypes` | Get enabled insight types (map `InsightType → Enable/Disable`) |
| GetInsightSelectors | `aliyun actiontrail GetInsightSelectors --TrailName <name>` | Get insight selectors for a trail |
| PutInsightSelectors | `aliyun actiontrail PutInsightSelectors --TrailName <name> --InsightSelectors '<json array>'` | Set insight selectors |
| GetInsightsEventsCount | `aliyun actiontrail GetInsightsEventsCount --Date <yyyy-MM-dd>` | Insight event counts |
| LookupInsightEvents | `aliyun actiontrail LookupInsightEvents --LookupAttribute.1.Key InsightType --LookupAttribute.1.Value IpInsight` | Query insight events |

Valid `InsightType` values (7): `IpInsight`, `ApiCallRateInsight`,
`ApiErrorRateInsight`, `AkInsight`, `PolicyChangeInsight`, `PasswordChangeInsight`,
`TrailConcealmentInsight`.

> `LookupInsightEvents` filters through `--LookupAttribute.n.Key/Value`; it has **no**
> `--InsightType` flag. Time span is capped at **93 days**, start time within **90 days**.

### Data Replenishment Operations

| Operation | CLI Command | Description |
|-----------|-------------|-------------|
| CreateDeliveryHistoryJob | `aliyun actiontrail CreateDeliveryHistoryJob --TrailName <name>` | Create delivery job |
| ListDeliveryHistoryJobs | `aliyun actiontrail ListDeliveryHistoryJobs --PageNumber 1 --PageSize 20` | List delivery jobs |
| GetDeliveryHistoryJob | `aliyun actiontrail GetDeliveryHistoryJob --JobId <id>` | Get delivery job details |
| DeleteDeliveryHistoryJob | `aliyun actiontrail DeleteDeliveryHistoryJob --JobId <id>` | Delete delivery job |

### Data Event Selector Operations

| Operation | CLI Command | Description |
|-----------|-------------|-------------|
| ListDataEventSelectors | `aliyun actiontrail ListDataEventSelectors --MaxResults 20` | List **all** selectors (no trail filter; filter client-side on `TrailName`) |
| GetDataEventSelector | `aliyun actiontrail GetDataEventSelector --TrailName <name>` | Get selector config for a trail |
| PutDataEventSelector | `aliyun actiontrail PutDataEventSelector --TrailName <name> --EventSelectors '<json array>'` | Create/replace selector config |
| DeleteDataEventSelector | `aliyun actiontrail DeleteDataEventSelector --TrailName <name>` | Remove selector config for a trail |

`--EventSelectors` is a **JSON array string**, max 20 elements:

```json
[{"ServiceName":"Oss","ReadWriteType":"All","EventName":{"Equals":["GetObject","PutObject","DeleteObject"]}}]
```

| Field | Notes |
|-------|-------|
| `ServiceName` | Capitalized product name: `Oss`, `Rds`, `Ecs` |
| `ReadWriteType` | `Read`, `Write`, `All` |
| `EventName` | `{"Equals":[...]}` or `{"NotEquals":[...]}` |
| `ResourceArn` | `{"Equals":[...arn]}` or `{"NotEquals":[...]}` |

`--IsTrailAllRegion true` / `--TrailRegionIds cn-hangzhou,cn-shanghai` scope the
selector when the trail is not all-region.

### Advanced Query Operations

| Operation | CLI Command | Description |
|-----------|-------------|-------------|
| DescribeScenes | `aliyun actiontrail DescribeScenes --SearchCode <code>` | Query advanced-query scenes |
| DescribeSearchTemplates | `aliyun actiontrail DescribeSearchTemplates --SceneId <id>` | Query system templates of a scene |
| CreateAdvancedQueryTemplate | `aliyun actiontrail CreateAdvancedQueryTemplate --SimpleQuery true --TemplateSql '<sql>'` | Create template |
| UpdateAdvancedQueryTemplate | `aliyun actiontrail UpdateAdvancedQueryTemplate --TemplateId <id> --SimpleQuery true` | Update template |
| GetAdvancedQueryTemplate | `aliyun actiontrail GetAdvancedQueryTemplate --TemplateId <id>` | Get template |
| DeleteAdvancedQueryTemplate | `aliyun actiontrail DeleteAdvancedQueryTemplate --TemplateId <id>` | Delete template |
| CreateAdvancedQueryHistory | `aliyun actiontrail CreateAdvancedQueryHistory --SimpleQuery true --QuerySql '<sql>'` | Run/save a query |
| DescribeAdvancedQueryHistory | `aliyun actiontrail DescribeAdvancedQueryHistory` | List query history |
| DeleteAdvancedQueryHistory | `aliyun actiontrail DeleteAdvancedQueryHistory --QueryId <id>` | Delete a history entry |

### Global Events Storage Operations

| Operation | CLI Command | Description |
|-----------|-------------|-------------|
| GetGlobalEventsStorageRegion | `aliyun actiontrail GetGlobalEventsStorageRegion` | Get storage region (`$.StorageRegion`) |
| UpdateGlobalEventsStorageRegion | `aliyun actiontrail UpdateGlobalEventsStorageRegion --StorageRegion <region>` | Set storage region |

### Other Operations

| Operation | CLI Command | Description |
|-----------|-------------|-------------|
| GetGovernanceMetrics | `aliyun actiontrail GetGovernanceMetrics` | Governance score (`$.Data.GovernanceMetrics[]`) |
| DescribeUserLogCount | `aliyun actiontrail DescribeUserLogCount --StartDate <yyyy-MM-dd> --EndDate <yyyy-MM-dd>` | Event volume (`$.Data.Counts[]`) |
| DescribeUserAlertCount | `aliyun actiontrail DescribeUserAlertCount --StartDate <yyyy-MM-dd> --EndDate <yyyy-MM-dd>` | Alert volume (`$.Data.Counts[]`) |
| ListDataEventServices | `aliyun actiontrail ListDataEventServices --MaxResults 20` | Data-event capable services |
| DescribeResourceLifeCycleEvents | `aliyun actiontrail DescribeResourceLifeCycleEvents --ServiceName <svc> --ResourceType <type>` | Resource lifecycle events |

## Common CLI Examples

### Create a Trail with OSS Delivery

```bash
aliyun actiontrail CreateTrail \
  --Name my-audit-trail \
  --OssBucketName my-audit-bucket \
  --OssKeyPrefix audit-logs \
  --EventRW All
```

### Create a Trail with SLS Delivery

```bash
aliyun actiontrail CreateTrail \
  --Name my-sls-trail \
  --SlsProjectArn acs:log:cn-hangzhou:1234567890:project/my-sls-project \
  --EventRW Write
```

### Enable Trail Logging

```bash
aliyun actiontrail StartLogging --Name my-audit-trail
```

### Check Trail Status

```bash
aliyun actiontrail GetTrailStatus --Name my-audit-trail
```

### List All Trails

```bash
aliyun actiontrail DescribeTrails
```

### Search Events by Time Range

```bash
aliyun actiontrail LookupEvents \
  --StartTime "2026-05-01T00:00:00Z" \
  --EndTime "2026-05-15T23:59:59Z" \
  --MaxResults 50
```

### Search Events by Service and Event Name

```bash
aliyun actiontrail LookupEvents \
  --LookupAttribute.1.Key ServiceName --LookupAttribute.1.Value Ecs \
  --LookupAttribute.2.Key EventName --LookupAttribute.2.Value DeleteInstances \
  --MaxResults 20
```

### Search Console Login Events

```bash
aliyun actiontrail LookupEvents \
  --LookupAttribute.1.Key EventType --LookupAttribute.1.Value ConsoleSignin \
  --MaxResults 20
```

### Audit a Specific AccessKey

```bash
aliyun actiontrail GetAccessKeyLastUsedInfo --AccessKey LTAI5t****
aliyun actiontrail GetAccessKeyLastUsedEvents --AccessKey LTAI5t**** --ServiceName Ecs --PageSize 50
```

### Enable Insight Analysis

```bash
# Enable IP insight — detect operations from unfamiliar IPs
aliyun actiontrail EnableInsight --InsightType IpInsight

# Enable API call rate insight — detect unusual API call volume
aliyun actiontrail EnableInsight --InsightType ApiCallRateInsight

# Enable API error rate insight — detect unusual error spikes
aliyun actiontrail EnableInsight --InsightType ApiErrorRateInsight

# Enable AccessKey insight — detect unusual AK call patterns
aliyun actiontrail EnableInsight --InsightType AkInsight

# Enable policy change insight — detect permission changes
aliyun actiontrail EnableInsight --InsightType PolicyChangeInsight

# Enable password change insight — detect password changes
aliyun actiontrail EnableInsight --InsightType PasswordChangeInsight

# Enable trail concealment insight — detect trail tampering
aliyun actiontrail EnableInsight --InsightType TrailConcealmentInsight
```

### Query Insight Events

```bash
# Query IP insight events
aliyun actiontrail LookupInsightEvents \
  --LookupAttribute.1.Key InsightType --LookupAttribute.1.Value IpInsight

# Query with time range (span <= 93 days, within 90 days)
aliyun actiontrail LookupInsightEvents \
  --LookupAttribute.1.Key InsightType --LookupAttribute.1.Value ApiCallRateInsight \
  --StartTime "2026-05-01T00:00:00Z" \
  --EndTime "2026-05-15T23:59:59Z" \
  --MaxResults 50
```

### Enable OSS Data Event Collection

```bash
aliyun actiontrail PutDataEventSelector \
  --TrailName my-audit-trail \
  --EventSelectors '[{"ServiceName":"Oss","ReadWriteType":"All","EventName":{"Equals":["GetObject","PutObject","DeleteObject"]}}]'
```

### Create Compliance Trail

```bash
# Create a trail that meets compliance requirements
aliyun actiontrail CreateTrail \
  --Name compliance-trail \
  --OssBucketName my-audit-bucket \
  --OssKeyPrefix compliance \
  --EventRW All \
  --TrailRegion All

# Enable logging immediately
aliyun actiontrail StartLogging --Name compliance-trail
```

### Delete a Trail (Destructive)

```bash
# First, confirm the trail exists (NameList is a comma-separated string)
aliyun actiontrail DescribeTrails --NameList my-audit-trail

# Then delete
aliyun actiontrail DeleteTrail --Name my-audit-trail
```

## CLI Coverage Gaps

Verified with `aliyun actiontrail --help` on CLI 3.3.23. Exactly two OpenAPI
operations have **no CLI mapping**; everything else in the 2020-07-06 API set is
exposed:

| Operation | Description | CLI workaround |
|-----------|-------------|----------------|
| DescribeUserTrailCount | Trail count per account (includes organization trails) | `aliyun actiontrail DescribeTrails \| jq '.TrailList \| length'`, or JIT Go SDK |
| DescribeTrailDeliveryMetricData | Delivery metrics (`delivery_sls_success_count`, `delivery_sls_fail_count`, `delivery_oss_success_count`, `delivery_oss_fail_count`; requires `TrailName`, `StartTime`, `EndTime`, `Period`) | JIT Go SDK, or judge delivery health from `GetTrailStatus` (`LatestDeliveryError`, `LatestDeliveryTime`, `OssBucketStatus`, `SlsLogStoreStatus`) |

For SDK-only operations, use the JIT Go SDK fallback as documented in
[integration.md](integration.md).

## Output Format

The `aliyun` CLI outputs JSON by default — `--output json` is **rejected**; the flag
only accepts a `cols=`/`rows=` projection:

```bash
aliyun actiontrail DescribeTrails \
  --output cols=Name,Status,TrailRegion rows=TrailList
```

Field names in `cols=` must match the **response** JSON (trail name is `Name`).