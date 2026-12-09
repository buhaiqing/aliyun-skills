<!-- markdownlint-disable MD003 MD013 MD022 MD024 MD034 MD041 MD060 -->

# API & SDK — Alibaba Cloud Cloud Config (Config)

## OpenAPI

| Property | Value |
|---|---|
| Product | Config (配置审计) |
| CLI version | `2019-01-08` — 25 operations (the API reference itself is labeled 不推荐; the CLI exposes no newer version, so this is the only callable surface) |
| Current version | `2020-09-07` — not reachable from `aliyun config` |
| Style | RPC |
| Endpoint (中国站 / 国际站) | `config.cn-shanghai.aliyuncs.com` / `config.ap-southeast-1.aliyuncs.com` |
| Endpoint is site-level, not region-level | follows the account's site, not the target region ([集成概览](https://help.aliyun.com/zh/document_detail/2402069.html)) |
| API Explorer | <https://api.alibabacloud.com/api/Config/2019-01-08> |
| RAM action prefix | `config:` (e.g. `config:ListDiscoveredResources`) |

Every response carries `RequestId` at the top level. Parameter and field names below are taken
from `aliyun config <Op> --help` and the per-operation docs under
`.../cloud-config/latest/api-config-2019-01-08-<op>`.

## JSON Path Reference (centralized)

```text
# Always present
$.RequestId

# ListDiscoveredResources
$.DiscoveredResourceProfiles.TotalCount
$.DiscoveredResourceProfiles.PageNumber
$.DiscoveredResourceProfiles.PageSize
$.DiscoveredResourceProfiles.DiscoveredResourceProfileList[]
$.DiscoveredResourceProfiles.DiscoveredResourceProfileList[].ResourceType

# DescribeDiscoveredResource
$.DiscoveredResourceDetail.Configuration        # JSON *string*
$.DiscoveredResourceDetail.ResourceType
$.DiscoveredResourceDetail.ResourceStatus

# GetResourceConfigurationTimeline
$.ResourceConfigurationTimeline.TotalCount
$.ResourceConfigurationTimeline.NextToken
$.ResourceConfigurationTimeline.ConfigurationList[].CaptureTime
$.ResourceConfigurationTimeline.ConfigurationList[].ConfigurationDiff   # JSON *string*

# GetResourceComplianceTimeline
$.ResourceComplianceTimeline.TotalCount
$.ResourceComplianceTimeline.NextToken
$.ResourceComplianceTimeline.ComplianceList[].CaptureTime
$.ResourceComplianceTimeline.ComplianceList[].Configuration   # JSON *string*; per-rule complianceType lives inside

# DescribeConfigurationRecorder
$.ConfigurationRecorder.ConfigurationRecorderStatus
$.ConfigurationRecorder.OrganizationEnableStatus
$.ConfigurationRecorder.ResourceTypes[]

# ListConfigRules
$.ConfigRules.TotalCount
$.ConfigRules.PageNumber
$.ConfigRules.PageSize
$.ConfigRules.ConfigRuleList[].ConfigRuleId
$.ConfigRules.ConfigRuleList[].Compliance.ComplianceType

# DescribeConfigRule
$.ConfigRule.ConfigRuleId
$.ConfigRule.ConfigRuleState
$.ConfigRule.ConfigRuleEvaluationStatus.LastErrorCode
$.ConfigRule.Scope.ComplianceResourceTypes[]

# DescribeCompliance
$.ComplianceResult.TotalCount
$.ComplianceResult.Compliances[].ComplianceType
$.ComplianceResult.Compliances[].Count

# DescribeComplianceSummary
$.ComplianceSummary.ComplianceSummaryByConfigRule.NonCompliantCount
$.ComplianceSummary.ComplianceSummaryByResource.TotalCount

# GetDiscoveredResourceCounts
$.GroupedResourceCounts.GroupByKey
$.GroupedResourceCounts.GroupedResourceCountList[].GroupName
$.GroupedResourceCounts.GroupedResourceCountList[].ResourceCount

# GetSupportedResourceTypes
$.ResourceTypes[]

# Write operations
$.Result                                   # StartConfigRuleEvaluation (boolean)
$.OperateRuleResult.OperateRuleItemList[].ConfigRuleId
$.OperateRuleResult.OperateRuleItemList[].Success
$.OperateRuleResult.OperateRuleItemList[].ErrorCode
```

## Operation Groups (2019-01-08, CLI-callable)

★ = marked `[Deprecated]` by `aliyun config --help`. Deprecated operations are documented so old
runbooks can be recognised; new work should not add them.

| Function | Operations |
|---|---|
| Inventory / detail | `ListDiscoveredResources`, `DescribeDiscoveredResource`, `GetDiscoveredResourceCounts`, `GetDiscoveredResourceSummary`, `GetSupportedResourceTypes` |
| Monitoring scope | `DescribeConfigurationRecorder`, `StartConfigurationRecorder`, `PutConfigurationRecorder`★ |
| Configuration / compliance timeline | `GetResourceConfigurationTimeline`, `GetResourceComplianceTimeline` |
| Rules | `ListConfigRules`, `DescribeConfigRule`, `ActiveConfigRules`★, `StopConfigRules`, `DeleteConfigRules` |
| Evaluation | `StartConfigRuleEvaluation`, `DescribeEvaluationResults`, `PutEvaluations`★ |
| Compliance statistics | `DescribeCompliance`, `DescribeComplianceSummary` |
| Delivery channel | `DescribeDeliveryChannels`★, `PutDeliveryChannel`★ |
| Legacy account-group params | `ListAggregateDiscoveredResources`★, `GetAggregateDiscoveredResource`★ |
| Legacy rule write | `PutConfigRule`★ |

The account-group operations above are the **2019-01-08** shapes. The current account-group and
compliance-pack surface is 2020-09-07 only (see the last section).

## Request Parameters

### Inventory

**ListDiscoveredResources** — resource list for the current account, cross-region.

| Parameter | Required | Type | Notes |
|---|---|---|---|
| `PageNumber` | **Yes** | integer | 1-based |
| `PageSize` | **Yes** | integer | 1–100 |
| `ResourceTypes` | No | string | comma-separated, e.g. `ACS::ECS::Instance,ACS::OSS::Bucket` |
| `Regions` | No | string | comma-separated region IDs |
| `ResourceId` | No | string | exact resource ID |
| `ResourceDeleted` | No | integer | `0` deleted, `1` existing (default `1`) |
| `MemberId` | No | integer | deprecated parameter — do not use |
| `MultiAccount` | No | boolean | deprecated parameter — do not use |

**DescribeDiscoveredResource** — one resource's configuration.

| Parameter | Required | Type | Notes |
|---|---|---|---|
| `ResourceId` | **Yes** | string | |
| `ResourceType` | **Yes** | string | from `GetSupportedResourceTypes` |
| `Region` | No | string | region of the resource |
| `MemberId` / `MultiAccount` | No | — | deprecated parameters — do not use |

**GetDiscoveredResourceCounts** — counts grouped by type or region.

| Parameter | Required | Type | Notes |
|---|---|---|---|
| `GroupByKey` | No | string | `ResourceType` or `Region` |

**GetSupportedResourceTypes** — no parameters.

**GetDiscoveredResourceSummary** — no parameters (monitored-resource overview; deprecated
`MemberId` / `MultiAccount` only).

### Monitoring Scope

| Operation | Parameters |
|---|---|
| `DescribeConfigurationRecorder` | none |
| `StartConfigurationRecorder` | `EnterpriseEdition` (boolean, optional; enterprise edition is being superseded by account groups) |
| `PutConfigurationRecorder`★ | `ResourceTypes` (comma-separated, **required**) |

`DescribeConfigurationRecorder` returns `ConfigurationRecorderStatus` (observed: `REGISTERED`,
`REGISTRABLE`) and `OrganizationEnableStatus` (observed: `REGISTRABLE`). Treat these as opaque
string enums and branch on "registered vs not", not on a guessed value list.

### Timeline

**GetResourceConfigurationTimeline** — configuration change history of one resource.

| Parameter | Required | Type | Notes |
|---|---|---|---|
| `Region` | **Yes** | string | |
| `ResourceId` | **Yes** | string | |
| `ResourceType` | **Yes** | string | |
| `StartTime` | No | long | epoch **milliseconds**; default now − 30 days |
| `EndTime` | No | long | epoch **milliseconds**; default now |
| `Limit` | No | integer | 1–100, default 10 |
| `NextToken` | No | string | continuation token |
| `MemberId` / `MultiAccount` | No | — | deprecated parameters |

**GetResourceComplianceTimeline** — same parameter shape as above, except `MemberId` is typed
`String` for this operation (CLI help). `StartTime`/`EndTime` semantics are identical.

### Rules

**ListConfigRules**

| Parameter | Required | Type | Notes |
|---|---|---|---|
| `CompliancePackId` | No | string | filter by pack |
| `ComplianceType` | No | string | `COMPLIANT` / `NON_COMPLIANT` / `NOT_APPLICABLE` / `INSUFFICIENT_DATA` |
| `ConfigRuleName` | No | string | |
| `ConfigRuleState` | No | string | `ACTIVE` / `EVALUATING` / `INACTIVE` |
| `RiskLevel` | No | integer | `1` high, `2` medium, `3` low |
| `PageNumber` | No | integer | 1-based |
| `PageSize` | No | integer | 1–100 |
| `MemberId` / `MultiAccount` | No | — | deprecated parameters |

**DescribeConfigRule** — `ConfigRuleId` (**required**), plus deprecated `MemberId` / `MultiAccount`.

**StartConfigRuleEvaluation** — one-shot re-evaluation. **Side effect**; requires user confirmation.

| Parameter | Required | Type | Notes |
|---|---|---|---|
| `ConfigRuleId` | One of | string | evaluate one rule |
| `CompliancePackId` | One of | string | evaluate every rule in a pack |
| `RevertEvaluation` | No | boolean | restore ignored evaluation results before evaluating |

`ConfigRuleId` and `CompliancePackId` are mutually exclusive — exactly one.

**StopConfigRules** — **side effect**; requires user confirmation.

| Parameter | Required | Type | Notes |
|---|---|---|---|
| `ConfigRuleIds` | **Yes** | string | comma-separated rule IDs, **≤ 20** |

**DeleteConfigRules** — **destructive and irreversible**; requires explicit confirmation. Same
`ConfigRuleIds` parameter (comma-separated, ≤ 20).

The write operations return per-rule outcomes rather than failing the whole batch:

```text
OperateRuleResult.OperateRuleItemList[] = { ConfigRuleId, Success, ErrorCode }
```

Always inspect every item; HTTP 200 does not mean every rule succeeded.

### Compliance Statistics

**DescribeCompliance** — evaluation results for one rule or one resource.

| Parameter | Required | Type | Notes |
|---|---|---|---|
| `ComplianceType` | No | string | same four-value enum |
| `ConfigRuleId` | Conditional | string | rule dimension: **must** be combined with `ResourceType` + `ResourceId`, otherwise ignored |
| `ResourceType` | Conditional | string | resource dimension: required with `ResourceId` |
| `ResourceId` | Conditional | string | resource dimension: required with `ResourceType` |
| `MemberId` / `MultiAccount` | No | — | deprecated parameters |

**DescribeComplianceSummary** — no parameters (deprecated `MemberId` / `MultiAccount` only).

**DescribeEvaluationResults** — per-resource evaluation list. `ConfigRuleId` **or**
`ResourceType`+`ResourceId`; optional `ComplianceType`, `PageNumber`, `PageSize` (1–100).

## Response Containers

| Operation | Container | Contents |
|---|---|---|
| `ListDiscoveredResources` | `DiscoveredResourceProfiles` | `DiscoveredResourceProfileList[]`, `PageNumber`, `PageSize`, `TotalCount` |
| `DescribeDiscoveredResource` | `DiscoveredResourceDetail` | single resource object |
| `GetResourceConfigurationTimeline` | `ResourceConfigurationTimeline` | `ConfigurationList[]`, `Limit`, `NextToken`, `TotalCount` |
| `GetResourceComplianceTimeline` | `ResourceComplianceTimeline` | `ComplianceList[]`, `Limit`, `NextToken`, `TotalCount` |
| `DescribeConfigurationRecorder` | `ConfigurationRecorder` | `AccountId`, `ConfigurationRecorderStatus`, `OrganizationEnableStatus`, `OrganizationMasterId`, `ResourceTypes[]` |
| `ListConfigRules` | `ConfigRules` | `ConfigRuleList[]`, `PageNumber`, `PageSize`, `TotalCount` |
| `DescribeConfigRule` | `ConfigRule` | single rule object |
| `DescribeCompliance` | `ComplianceResult` | `Compliances[{ComplianceType,Count}]`, `TotalCount` |
| `DescribeComplianceSummary` | `ComplianceSummary` | `ComplianceSummaryByConfigRule`, `ComplianceSummaryByResource` |
| `GetDiscoveredResourceCounts` | `GroupedResourceCounts` | `GroupByKey`, `GroupedResourceCountList[{GroupName,ResourceCount}]` |
| `GetSupportedResourceTypes` | — | `ResourceTypes[]` |
| `StartConfigRuleEvaluation` | — | `Result` (boolean) |
| `StopConfigRules` / `DeleteConfigRules` | `OperateRuleResult` | `OperateRuleItemList[{ConfigRuleId,ErrorCode,Success}]` |

### Inventory item fields (`DiscoveredResourceProfileList[]`)

| Field | Type | Notes |
|---|---|---|
| `AccountId` | integer | owning account |
| `Region` | string | region ID |
| `ResourceId` | string | |
| `ResourceName` | string | display name |
| `ResourceType` | string | e.g. `ACS::ECS::Instance` |
| `ResourceStatus` | string | free text from the cloud service; may be empty |
| `ResourceCreationTime` | integer | epoch **milliseconds** |
| `ResourceDeleted` | integer | `1` not deleted, `0` deleted |
| `Tags` | string | **JSON string**, e.g. `{"key1":["value2"]}` |

`DescribeDiscoveredResource` adds `AvailabilityZone` and `Configuration` — also a **JSON string**.

### Timeline item fields

| Container | Fields |
|---|---|
| `ConfigurationList[]` | `AccountId`, `AvailabilityZone`, `CaptureTime`, `ConfigurationDiff` (JSON string), `Region`, `ResourceCreateTime`, `ResourceEventType`, `ResourceId`, `ResourceName`, `ResourceType`, `Tags` (JSON string) |
| `ComplianceList[]` | `AccountId`, `AvailabilityZone`, `CaptureTime`, `Configuration` (JSON string), `ConfigurationDiff` (JSON string), `Region`, `ResourceCreateTime`, `ResourceId`, `ResourceName`, `ResourceStatus`, `ResourceType`, `Tags` (JSON string) |

In the official samples, `CaptureTime` / `ResourceCreateTime` appear **as strings** in one timeline
and as integers in another. Do not assume a type — probe before parsing:

```bash
aliyun config GetResourceConfigurationTimeline --Region cn-hangzhou \
  --ResourceId <id> --ResourceType ACS::ECS::Instance --Limit 1 \
  | jq '.ResourceConfigurationTimeline.ConfigurationList[0].CaptureTime | type'
```

### Rule fields

`ConfigRuleList[]` / `ConfigRule` core fields:

| Field | Notes |
|---|---|
| `ConfigRuleId`, `ConfigRuleArn`, `ConfigRuleName` | identity |
| `ConfigRuleState` | `ACTIVE` / `EVALUATING` / `INACTIVE` |
| `Compliance` | `{ComplianceType, Count}` (list only) |
| `CompliancePackId` | set when the rule belongs to a pack |
| `RiskLevel` | 1 / 2 / 3 |
| `SourceIdentifier`, `SourceOwner` | managed rule identifier, or custom function ARN; owner `ALIYUN` / `CUSTOM_FC` |
| `CreateBy` | `{CompliancePackId, CompliancePackName}` (list only) |
| `Description`, `Tags` | descriptive |
| `ConfigRuleEvaluationStatus` | detail only: `FirstActivatedTimestamp`, `FirstEvaluationStarted`, `LastErrorCode`, `LastErrorMessage`, `LastFailedEvaluationTimestamp`, `LastFailedInvocationTimestamp`, `LastSuccessfulEvaluationTimestamp`, `LastSuccessfulInvocationTimestamp` |
| `Scope` | detail only: `ComplianceResourceId`, `ComplianceResourceTypes[]` |
| `Source` | detail only: `Identifier`, `Owner`, `SourceConditions[]`, `SourceDetails[]` |
| `MaximumExecutionFrequency`, `InputParameters` | detail only |

### Compliance summary fields

```text
ComplianceSummary
├── ComplianceSummaryByConfigRule  { ComplianceSummaryTimestamp, CompliantCount, NonCompliantCount, TotalCount }
└── ComplianceSummaryByResource    { ComplianceSummaryTimestamp, CompliantCount, NonCompliantCount, TotalCount }
```

Two different denominators: **by rule** counts rules, **by resource** counts resources. Never mix
them in one ratio.

### `GetSupportedResourceTypes` shape

The documented response is `ResourceTypes` as an array of strings, but the official sample renders
it as a single element holding a JSON-array string:

```json
{ "ResourceTypes": ["[\"ACS::ECS::Instance\",\"ACS::ECS::NetworkInterface\"]"] }
```

Handle both. [INFERENCE] The sample is likely a documentation rendering artifact; normalize with
`jq '[.ResourceTypes[] | (fromjson? // .)] | flatten'` and verify against a live response.

## Response Fields

Two field semantics are load-bearing (full nested catalog: sections above):

- `ResourceDeleted`: `1` retained, `0` deleted.
- `ConfigurationRecorderStatus`: `REGISTERED` = recording; `REGISTRABLE` = not
  yet enabled; `BUILDING` = initializing.

## Expected State Transitions

| Operation | Initial State | Target State | Poll Interval | Max Wait |
|-----------|---------------|--------------|---------------|----------|
| `StartConfigRuleEvaluation` | `ACTIVE` | evaluation result present; state returns to `ACTIVE` | 5s | 300s |
| `StopConfigRules` | `ACTIVE` | `INACTIVE` | 5s | 60s |
| `ActiveConfigRules` (deprecated) | `INACTIVE` | `ACTIVE` | 5s | 60s |
| `DeleteConfigRules` | any | `ConfigRuleNotExists` on describe | 5s | 60s |
| `StartConfigurationRecorder` | not configured (`REGISTRABLE`) | `ConfigurationRecorderStatus` = `REGISTERED` (default all-type scope) | 5s | 120s |

## Pagination

Two distinct schemes — do not mix them.

| Scheme | Operations | Loop rule |
|---|---|---|
| `PageNumber` / `PageSize` | `ListDiscoveredResources`, `ListConfigRules`, `DescribeEvaluationResults` | increment `PageNumber` until accumulated rows ≥ `TotalCount` |
| `NextToken` + `Limit` | `GetResourceConfigurationTimeline`, `GetResourceComplianceTimeline` | loop until `NextToken` is empty/null |

`PageSize` and `Limit` both cap at **100**. `Limit` defaults to **10**, so an unpaginated timeline
read silently truncates at 10 entries — always compare returned rows against `TotalCount`.

```bash
# Page-number pattern
PAGE=1; TOTAL=0
while :; do
  OUT="$(aliyun config ListDiscoveredResources --PageNumber "$PAGE" --PageSize 100)"
  N="$(printf '%s' "$OUT" | jq '.DiscoveredResourceProfiles.DiscoveredResourceProfileList | length')"
  TOTAL=$((TOTAL + N))
  [ "$N" -eq 0 ] && break
  [ "$TOTAL" -ge "$(printf '%s' "$OUT" | jq '.DiscoveredResourceProfiles.TotalCount')" ] && break
  PAGE=$((PAGE + 1))
done
```

## Write-Operation Idempotency

| Operation | Repeat behaviour |
|---|---|
| `StartConfigRuleEvaluation` | Re-running simply triggers another evaluation; safe to retry on timeout, but confirm with the user first |
| `StopConfigRules` / `DeleteConfigRules` | Already-stopped / already-deleted rules surface as per-item `Success:false` with `ErrorCode`, not a request-level failure |
| `StartConfigurationRecorder` | Desired-state operation: it sets monitoring status/scope rather than appending; re-running does not create a second recorder, but still requires confirmation |

## 2020-09-07 Surface (SDK / OpenAPI only)

These capabilities exist **only** in API version `2020-09-07`. `aliyun config` targets
`2019-01-08`; calling such an operation prints `not a valid api` (verified on CLI 3.3.23). Do not
write CLI command lines for these — use the Go SDK (see [integration.md](integration.md)).

| Area | Representative operations (2020-09-07) |
|---|---|
| Account groups | `CreateAggregator`, `UpdateAggregator`, `DeleteAggregators`, `ListAggregators`, `GetAggregator` |
| Resource (v2 / advanced) | `GetDiscoveredResource`, `ListResourceRelations`, `ListResourcesByAdvancedSearch`, `GenerateResourceInventory`, `GetDiscoveredResourceCountsGroupByRegion`, `ListSupportedProducts` |
| Rules (v2) | `CreateConfigRule`, `UpdateConfigRule`, `GetConfigRule`, `ActiveConfigRules`, `DeactiveConfigRules`, `IgnoreEvaluationResults`, `RevertEvaluationResults`, `ListManagedRules`, `PutEvaluations` |
| Compliance packs | `CreateCompliancePack`, `UpdateCompliancePack`, `ListCompliancePacks`, `GetCompliancePack`, `DeleteCompliancePacks`, `GetConfigRuleComplianceByPack` |
| Remediation | `CreateRemediation`, `UpdateRemediation`, `ListRemediations`, `StartRemediation`, `ListRemediationExecutions` |
| Delivery channels (v2) | `CreateConfigDeliveryChannel`, `UpdateConfigDeliveryChannel`, `ListConfigDeliveryChannels`, `GetConfigDeliveryChannel` |
| Service settings | `GetConfigurationRecorder`, `StartConfigurationRecorder`, `UpdateConfigurationRecorder`, `StopConfigurationRecorder` |
| Advanced search / inventory files | `CreateAdvancedSearchFile`, `GetAdvancedSearchFile`, `CreateAggregateAdvancedSearchFile` |
| Report templates | `CreateReportTemplate`, `ListReportTemplates`, `GenerateReportFromTemplate` |
| Integration services | `GetIntegratedServiceStatus`, `UpdateIntegratedServiceStatus`, `ListIntegratedService` |

Naming traps:

| 2019-01-08 (CLI) | 2020-09-07 (SDK) | Difference |
|---|---|---|
| `DescribeDiscoveredResource` | `GetDiscoveredResource` | verb + **different response container** |
| `DescribeConfigurationRecorder` | `GetConfigurationRecorder` | verb; v2 also adds `StopConfigurationRecorder` |
| `StartConfigRuleEvaluation` | `StartConfigRuleEvaluation` | same name, different `CompliancePackId` semantics |
| `PutDeliveryChannel`★ | `CreateConfigDeliveryChannel` / `UpdateConfigDeliveryChannel` | v1 single upsert vs v2 split create/update |
| `ListConfigRules` (v1) | `ListConfigRules` (v2) | same name, richer response |

## JIT Go SDK

Only needed for 2020-09-07 features. Modules verified from their `go.mod` files:

```bash
# 2019-01-08 (matches the CLI surface)
go get github.com/alibabacloud-go/config-20190108/v2/client
# 2020-09-07 (account groups, compliance packs, remediation)
go get github.com/alibabacloud-go/config-20200907/v4/client
go get github.com/alibabacloud-go/darabonba-openapi/v2/client
```

```go
import (
    openapi "github.com/alibabacloud-go/darabonba-openapi/v2/client"
    config "github.com/alibabacloud-go/config-20200907/v4/client"
    "github.com/alibabacloud-go/tea/tea"
)

// Site-level endpoint, NOT per-resolution-region: pick the account's site.
siteEndpoint := "config.cn-shanghai.aliyuncs.com" // 国际站: config.ap-southeast-1.aliyuncs.com

cfg := &openapi.Config{
    AccessKeyId:     tea.String(os.Getenv("ALIBABA_CLOUD_ACCESS_KEY_ID")),
    AccessKeySecret: tea.String(os.Getenv("ALIBABA_CLOUD_ACCESS_KEY_SECRET")),
    RegionId:        tea.String(os.Getenv("ALIBABA_CLOUD_REGION_ID")),
    Endpoint:        tea.String(siteEndpoint),
}
client, err := config.NewClient(cfg)
```

Bootstrap, credential rules, and workspace layout: [integration.md](integration.md). Failure
classification per error code: [troubleshooting.md](troubleshooting.md).
