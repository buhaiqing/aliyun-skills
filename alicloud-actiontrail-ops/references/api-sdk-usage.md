# API & SDK — Alibaba Cloud ActionTrail (操作审计)

## OpenAPI

- **Product**: Actiontrail
- **Version**: 2020-07-06 (48 operations)
- **Style**: RPC
- **Endpoint**: `actiontrail.[region_id].aliyuncs.com` (e.g., `actiontrail.cn-hangzhou.aliyuncs.com`)
- **Global Endpoint**: `actiontrail.aliyuncs.com`
- **VPC Endpoint**: `actiontrail-vpc.[region_id].aliyuncs.com`
- **Docs**: <https://help.aliyun.com/zh/actiontrail/developer-reference/api-actiontrail-2020-07-06-overview>
- **API Explorer**: <https://api.aliyun.com/api/Actiontrail/2020-07-06>

Every operation below is exposed by the CLI (`aliyun actiontrail <OperationId>`),
except where the CLI Command column says `—` (SDK-only).

## SDK Operations Map

### Region Operations

| Goal | API OperationId | SDK Method | CLI Command |
|------|-----------------|------------|-------------|
| List regions | DescribeRegions | `DescribeRegions` | `aliyun actiontrail DescribeRegions` |

### Trail Operations

| Goal | API OperationId | SDK Method | CLI Command |
|------|-----------------|------------|-------------|
| Create trail | CreateTrail | `CreateTrail` | `aliyun actiontrail CreateTrail` |
| Describe trails | DescribeTrails | `DescribeTrails` | `aliyun actiontrail DescribeTrails` |
| Get trail status | GetTrailStatus | `GetTrailStatus` | `aliyun actiontrail GetTrailStatus` |
| Update trail | UpdateTrail | `UpdateTrail` | `aliyun actiontrail UpdateTrail` |
| Delete trail | DeleteTrail | `DeleteTrail` | `aliyun actiontrail DeleteTrail` |
| Start logging | StartLogging | `StartLogging` | `aliyun actiontrail StartLogging` |
| Stop logging | StopLogging | `StopLogging` | `aliyun actiontrail StopLogging` |
| Get trail count | DescribeUserTrailCount | `DescribeUserTrailCount` | **SDK-only** — use `DescribeTrails \| jq '.TrailList \| length'` |
| Get delivery metrics | DescribeTrailDeliveryMetricData | `DescribeTrailDeliveryMetricData` | **SDK-only** — use `GetTrailStatus` for delivery health |

### Event Operations

| Goal | API OperationId | SDK Method | CLI Command |
|------|-----------------|------------|-------------|
| Lookup events | LookupEvents | `LookupEvents` | `aliyun actiontrail LookupEvents` |

### Data Replenishment Operations

| Goal | API OperationId | SDK Method | CLI Command |
|------|-----------------|------------|-------------|
| Create delivery job | CreateDeliveryHistoryJob | `CreateDeliveryHistoryJob` | `aliyun actiontrail CreateDeliveryHistoryJob` |
| Delete delivery job | DeleteDeliveryHistoryJob | `DeleteDeliveryHistoryJob` | `aliyun actiontrail DeleteDeliveryHistoryJob` |
| List delivery jobs | ListDeliveryHistoryJobs | `ListDeliveryHistoryJobs` | `aliyun actiontrail ListDeliveryHistoryJobs` |
| Get delivery job | GetDeliveryHistoryJob | `GetDeliveryHistoryJob` | `aliyun actiontrail GetDeliveryHistoryJob` |

### AccessKey Audit Operations

| Goal | API OperationId | SDK Method | CLI Command |
|------|-----------------|------------|-------------|
| Get last used info | GetAccessKeyLastUsedInfo | `GetAccessKeyLastUsedInfo` | `aliyun actiontrail GetAccessKeyLastUsedInfo --AccessKey <ak>` |
| Get last used events | GetAccessKeyLastUsedEvents | `GetAccessKeyLastUsedEvents` | `aliyun actiontrail GetAccessKeyLastUsedEvents --AccessKey <ak> --ServiceName <svc>` |
| Get last used IPs | GetAccessKeyLastUsedIps | `GetAccessKeyLastUsedIps` | `aliyun actiontrail GetAccessKeyLastUsedIps --AccessKey <ak> --ServiceName <svc>` |
| Get last used products | GetAccessKeyLastUsedProducts | `GetAccessKeyLastUsedProducts` | `aliyun actiontrail GetAccessKeyLastUsedProducts --AccessKey <ak>` |
| Get last used resources | GetAccessKeyLastUsedResources | `GetAccessKeyLastUsedResources` | `aliyun actiontrail GetAccessKeyLastUsedResources --AccessKey <ak> --ServiceName <svc>` |

### Data Event Selector Operations

| Goal | API OperationId | SDK Method | CLI Command |
|------|-----------------|------------|-------------|
| List selectors | ListDataEventSelectors | `ListDataEventSelectors` | `aliyun actiontrail ListDataEventSelectors` |
| Get selector | GetDataEventSelector | `GetDataEventSelector` | `aliyun actiontrail GetDataEventSelector --TrailName <name>` |
| Put selector | PutDataEventSelector | `PutDataEventSelector` | `aliyun actiontrail PutDataEventSelector --TrailName <name> --EventSelectors <json>` |
| Delete selector | DeleteDataEventSelector | `DeleteDataEventSelector` | `aliyun actiontrail DeleteDataEventSelector --TrailName <name>` |

### Insight Operations

| Goal | API OperationId | SDK Method | CLI Command |
|------|-----------------|------------|-------------|
| Enable insight | EnableInsight | `EnableInsight` | `aliyun actiontrail EnableInsight --InsightType <type>` |
| Disable insight | DisableInsight | `DisableInsight` | `aliyun actiontrail DisableInsight --InsightType <type>` |
| Get insight types | GetInsightTypes | `GetInsightTypes` | `aliyun actiontrail GetInsightTypes` |
| Get insight selectors | GetInsightSelectors | `GetInsightSelectors` | `aliyun actiontrail GetInsightSelectors --TrailName <name>` |
| Put insight selectors | PutInsightSelectors | `PutInsightSelectors` | `aliyun actiontrail PutInsightSelectors --TrailName <name> --InsightSelectors <json>` |
| Get insight events count | GetInsightsEventsCount | `GetInsightsEventsCount` | `aliyun actiontrail GetInsightsEventsCount --Date <yyyy-MM-dd>` |
| Lookup insight events | LookupInsightEvents | `LookupInsightEvents` | `aliyun actiontrail LookupInsightEvents --LookupAttribute.1.Key InsightType --LookupAttribute.1.Value <type>` |

### Advanced Query Operations

| Goal | API OperationId | SDK Method | CLI Command |
|------|-----------------|------------|-------------|
| Describe scenes | DescribeScenes | `DescribeScenes` | `aliyun actiontrail DescribeScenes` |
| Describe search templates | DescribeSearchTemplates | `DescribeSearchTemplates` | `aliyun actiontrail DescribeSearchTemplates` |
| Create advanced query template | CreateAdvancedQueryTemplate | `CreateAdvancedQueryTemplate` | `aliyun actiontrail CreateAdvancedQueryTemplate` |
| Delete advanced query template | DeleteAdvancedQueryTemplate | `DeleteAdvancedQueryTemplate` | `aliyun actiontrail DeleteAdvancedQueryTemplate` |
| Describe advanced query template | DescribeAdvancedQueryTemplate | `DescribeAdvancedQueryTemplate` | `aliyun actiontrail DescribeAdvancedQueryTemplate` |
| Update advanced query template | UpdateAdvancedQueryTemplate | `UpdateAdvancedQueryTemplate` | `aliyun actiontrail UpdateAdvancedQueryTemplate` |
| Get advanced query template | GetAdvancedQueryTemplate | `GetAdvancedQueryTemplate` | `aliyun actiontrail GetAdvancedQueryTemplate` |
| Run/save a query | CreateAdvancedQueryHistory | `CreateAdvancedQueryHistory` | `aliyun actiontrail CreateAdvancedQueryHistory` |
| List query history | DescribeAdvancedQueryHistory | `DescribeAdvancedQueryHistory` | `aliyun actiontrail DescribeAdvancedQueryHistory` |
| Delete query history | DeleteAdvancedQueryHistory | `DeleteAdvancedQueryHistory` | `aliyun actiontrail DeleteAdvancedQueryHistory` |

### Global Events Storage Operations

| Goal | API OperationId | SDK Method | CLI Command |
|------|-----------------|------------|-------------|
| Get storage region | GetGlobalEventsStorageRegion | `GetGlobalEventsStorageRegion` | `aliyun actiontrail GetGlobalEventsStorageRegion` |
| Update storage region | UpdateGlobalEventsStorageRegion | `UpdateGlobalEventsStorageRegion` | `aliyun actiontrail UpdateGlobalEventsStorageRegion --StorageRegion <region>` |

### Other Operations

| Goal | API OperationId | SDK Method | CLI Command |
|------|-----------------|------------|-------------|
| Get governance metrics | GetGovernanceMetrics | `GetGovernanceMetrics` | `aliyun actiontrail GetGovernanceMetrics` |
| Describe user alert count | DescribeUserAlertCount | `DescribeUserAlertCount` | `aliyun actiontrail DescribeUserAlertCount` |
| Describe user log count | DescribeUserLogCount | `DescribeUserLogCount` | `aliyun actiontrail DescribeUserLogCount` |
| List data event services | ListDataEventServices | `ListDataEventServices` | `aliyun actiontrail ListDataEventServices` |
| Describe resource lifecycle events | DescribeResourceLifeCycleEvents | `DescribeResourceLifeCycleEvents` | `aliyun actiontrail DescribeResourceLifeCycleEvents` |

## Key Request Parameters

### CreateTrail

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| Name | string | Yes | Trail name (6-36 chars, lowercase start) |
| OssBucketName | string | No | OSS bucket for delivery |
| OssKeyPrefix | string | No | OSS key prefix (6-32 chars, letter start) |
| OssWriteRoleArn | string | No | OSS write role ARN |
| SlsProjectArn | string | No | SLS project ARN |
| SlsWriteRoleArn | string | No | SLS write role ARN |
| MaxComputeProjectArn | string | No | MaxCompute project ARN (`actiontrail_` prefix required) |
| MaxComputeWriteRoleArn | string | No | MaxCompute write role ARN |
| EventRW | string | No | Event type: Read, Write, All (default: All) |
| TrailRegion | string | No | Trail region (default: All regions) |
| IsOrganizationTrail | bool | No | Whether it's an organization trail |

> At least one of `OssBucketName`, `SlsProjectArn`, `MaxComputeProjectArn` is required.

### LookupEvents

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| StartTime | string | No | Start time (ISO 8601 UTC); must be paired with EndTime |
| EndTime | string | No | End time (ISO 8601 UTC); default now |
| Direction | string | No | `FORWARD` or `BACKWARD` (default) |
| LookupAttribute | array | No | One or two `{Key,Value}` filters (see cli-usage.md table) |
| MaxResults | string | No | Max results (1-50) |
| NextToken | string | No | Pagination token; request params must repeat |

> There are **no** `EventType` / `ServiceName` / `EventName` / `EventAccessKeyId`
> top-level parameters — filter through `LookupAttribute`.

### DescribeTrails

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| NameList | string | No | Comma-separated trail names |
| IncludeOrganizationTrail | bool | No | Include multi-account trails |
| IncludeShadowTrails | bool | No | Include shadow trails |

### DescribeUserTrailCount

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| — | — | — | No parameters; returns `$.Data.Counts[]` + `$.Data.Dates[]` |

### DescribeTrailDeliveryMetricData

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| MetricName | string | Yes | `delivery_sls_success_count`, `delivery_sls_fail_count`, `delivery_oss_success_count`, `delivery_oss_fail_count` |
| TrailName | string | Yes | Trail name |
| StartTime | string | Yes | Start time, e.g. `2026-04-09T01:00:00Z` |
| EndTime | string | Yes | End time (same format) |
| Period | int | Yes | Statistic period in seconds; min 60, multiple of 60; recommended 60/900/3600 |

> Returns `$.MetricList[]` with `{Count, Timestamp}`; `Timestamp` is Unix ms.

### GetAccessKeyLastUsed*

| Operation | Required parameters |
|-----------|--------------------|
| GetAccessKeyLastUsedInfo | `AccessKey` |
| GetAccessKeyLastUsedEvents | `AccessKey`, `ServiceName` (+ `PageSize`, `NextToken`) |
| GetAccessKeyLastUsedIps | `AccessKey`, `ServiceName` (+ `PageSize`, `NextToken`) |
| GetAccessKeyLastUsedProducts | `AccessKey` |
| GetAccessKeyLastUsedResources | `AccessKey`, `ServiceName` (+ `PageSize`, `NextToken`) |

### PutDataEventSelector

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| TrailName | string | Yes | Trail name (trail must exist) |
| EventSelectors | string | Yes | JSON **array** (max 20) of `{ServiceName, ReadWriteType, EventName:{Equals\|NotEquals}, ResourceArn:{Equals\|NotEquals}}` |
| IsTrailAllRegion | bool | No | Scope selector to all regions |
| TrailRegionIds | string | No | Comma-separated region list |

## Key Response Fields

### CreateTrail Response

```json
{
  "Name": "trail-test",
  "OssBucketName": "audit-log",
  "OssKeyPrefix": "at-product-account-audit-B",
  "EventRW": "All",
  "HomeRegion": "cn-hangzhou",
  "TrailRegion": "All",
  "RequestId": "ACA7C814-12BC-4D81-A0D2-72071C9D6D2C"
}
```

### DescribeTrails Response

```json
{
  "TrailList": [
    {
      "Name": "trail-test",
      "OssBucketName": "audit-log",
      "Status": "Enable",
      "TrailRegion": "All",
      "Region": "cn-hangzhou",
      "HomeRegion": "cn-hangzhou",
      "EventRW": "All",
      "CreateTime": "2026-01-15T10:00:00Z",
      "UpdateTime": "2026-01-15T10:00:00Z"
    }
  ],
  "RequestId": "ACA7C814-12BC-4D81-A0D2-72071C9D6D2C"
}
```

> `Status` is one of `Enable` / `Disable` / `Fresh` (created but never started).

### GetTrailStatus Response

```json
{
  "IsLogging": true,
  "LatestDeliveryTime": "2026-05-15T10:00:00Z",
  "LatestDeliveryError": "",
  "LatestDeliveryLogServiceTime": "2026-05-15T10:00:00Z",
  "LatestDeliveryLogServiceError": "",
  "OssBucketStatus": true,
  "SlsLogStoreStatus": true,
  "StartLoggingTime": "2026-01-15T10:00:00Z",
  "StopLoggingTime": "",
  "RequestId": "ACA7C814-12BC-4D81-A0D2-72071C9D6D2C"
}
```

### LookupEvents Response

```json
{
  "Events": [
    {
      "eventId": "96.227_1606286128938_****",
      "eventVersion": 1,
      "eventSource": "ecs.aliyuncs.com",
      "sourceIpAddress": "192.168.1.1",
      "userIdentity": {
        "accountId": "1234567890",
        "arn": "acs:ram::1234567890:user/admin",
        "principalId": "1234567890",
        "type": "ram-user",
        "userName": "admin"
      },
      "eventType": "ApiCall",
      "eventName": "CreateInstance",
      "acsRegion": "cn-hangzhou",
      "requestId": "C8A8B0B0-0B0A-4B0A-8B0A-0B0A8B0A8B0A",
      "eventTime": "2026-05-15T10:00:00Z",
      "errorMessage": "success"
    }
  ],
  "NextToken": "20",
  "StartTime": "2026-05-01T00:00:00Z",
  "EndTime": "2026-05-15T23:59:59Z",
  "RequestId": "FD79665A-CE8B-49D4-82E6-5EE2E0E791DD"
}
```

> `Events[]` items are free-form maps; the fields above are the documented event
> structure subset. Always guard with `.Events[]?` in jq.

### DescribeUserTrailCount Response

```json
{ "Data": { "Counts": [4], "Dates": ["2025-05-10"] }, "RequestId": "EDDEBA6B-..." }
```

### DescribeTrailDeliveryMetricData Response

```json
{ "MetricList": [{ "Count": 21, "Timestamp": 1775721600000 }], "RequestId": "851038F3-..." }
```

### ListDataEventSelectors Response

```json
{
  "Data": {
    "DataEventSelectorInfos": [
      {
        "TrailName": "trail-test",
        "TrailArn": "acs:actiontrail:cn-shanghai:1234567890****:trail/trail-test",
        "EventSelectors": "[{\"ServiceName\":\"Oss\",\"ReadWriteType\":\"All\",\"EventName\":{\"Equals\":[\"GetObject\"]}}]",
        "IsTrailAllRegion": true,
        "SlsDeliveryConfigs": []
      }
    ],
    "MaxResults": 20,
    "NextToken": ""
  },
  "RequestId": "243E1250-..."
}
```

> The selector list is **not** keyed by trail; filter `DataEventSelectorInfos[]` on
> `TrailName` client-side (`jq '.Data.DataEventSelectorInfos[]? | select(.TrailName=="...")'`).

### GetInsightTypes Response

```json
{
  "InsightTypes": { "IpInsight": "Enable", "AkInsight": "Disable" },
  "RequestId": "D0227506-..."
}
```

> `InsightTypes` is a **map** (`type -> Enable|Disable`), not an array.

## Pagination

Token-based pagination for `LookupEvents` / `LookupInsightEvents` /
`ListDataEventSelectors` / `ListDataEventServices`:

1. First call: omit `NextToken`
2. Response includes `NextToken` if more results exist
3. Subsequent calls: include `NextToken` from previous response, plus identical filters
4. Repeat until `NextToken` is absent/empty

`ListDataEventSelectors` additionally nests the cursor at `$.Data.NextToken`.

## SDK Package

- **Go SDK** (verified v3.5.0): `github.com/alibabacloud-go/actiontrail-20200706/v3/client`
- **Import path**: `actiontrail "github.com/alibabacloud-go/actiontrail-20200706/v3/client"`
- **Endpoint**: `actiontrail.aliyuncs.com` (global) or `actiontrail.[region].aliyuncs.com`

> `v4` does **not** exist for this module (`go get .../v4` fails). Pin `v3`.