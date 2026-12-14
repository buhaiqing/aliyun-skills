---
name: alicloud-actiontrail-ops
description: >-
  Investigate Alibaba Cloud account activity — find who deleted or modified a
  resource, when an API was called, what changed, and from where. Use for
  security incident response, compliance auditing, troubleshooting unexpected
  changes, and keeping operation logs beyond the default 90-day retention. User
  mentions ActionTrail, 操作审计, audit trail, 审计日志, 操作日志, 事件查询,
  审计, 合规, 安全, or asks to trace API calls, check AccessKey usage, export
  operation logs, investigate failed access, or set up long-term log storage —
  even without naming the product. Not for billing, RAM permissions, or managing
  OSS/SLS/MaxCompute directly.
license: MIT
compatibility: >-
  Official Alibaba Cloud CLI (`aliyun` >= 3.3.23, Go binary, no runtime), Go 1.21+ runtime
  (for JIT SDK fallback), valid API credentials, network access to Alibaba Cloud
  endpoints.
metadata:
  author: alicloud
  version: "1.3.0"
  last_updated: "2026-12-09"
  runtime: Harness AI Agent, Claude Code, Cursor, or compatible Agent runtimes
  go_version_minimum: "1.21"
  go_version_jit: "1.24+"
  api_profile: "Actiontrail 2020-07-06 / https://help.aliyun.com/zh/actiontrail/developer-reference/api-actiontrail-2020-07-06-overview"
  cli_applicability: dual-path
  cli_support_evidence: >-
    Verified on `aliyun` 3.3.23: `aliyun actiontrail --help` lists 46 of the 48
    OpenAPI operations; only DescribeUserTrailCount and
    DescribeTrailDeliveryMetricData are SDK-only (see
    references/cli-usage.md#cli-coverage-gaps).
  environment:
    - ALIBABA_CLOUD_ACCESS_KEY_ID
    - ALIBABA_CLOUD_ACCESS_KEY_SECRET
    - ALIBABA_CLOUD_REGION_ID
---

> This skill follows the [Agent Skill OpenSpec](https://agentskills.io/specification).

# Alibaba Cloud ActionTrail Operations Skill

## Overview

Alibaba Cloud ActionTrail (操作审计) monitors and records API calls and user activities
across Alibaba Cloud services, including operations performed via the console, OpenAPI,
and developer tools. This skill is an **operational runbook** for agents: explicit scope,
credential rules, pre-flight checks, **dual-path execution** (official **`aliyun` CLI**
as primary path, **JIT Go SDK** as fallback), response validation, and failure recovery.

## Runtime Rules

| Area | Rule | Reference |
| --- | --- | --- |
| CLI path | **MANDATORY**: Prefer `./scripts/actiontrail-harness-wrapper.sh` for all ActionTrail CLI operations; the legacy `./scripts/actiontrail-skillopt-wrapper.sh` is a delegate that forwards to the harness wrapper. Fallback to native `aliyun actiontrail` only when the wrapper is missing. | [CLI](references/cli-usage.md), [SkillOpt](references/skillopt-integration.md) |

### CLI applicability (repository policy)

- **`cli_applicability: dual-path`:** Official `aliyun` supports ActionTrail. You
**MUST** use **`references/cli-usage.md`** and, in **each** execution flow below,
document **both** the SDK step **and** the `aliyun` step for every operation the CLI
exposes. If the CLI covers **only part** of the API, add a **coverage gap** table
(SDK-only operations) in `references/cli-usage.md`.

## Five Core Standards (Quality Gates)

| # | Standard | How This Skill Fulfills It |
|---|----------|---------------------------|
| 1 | **Clear Boundaries** | SHOULD/SHOULD NOT Use conditions with precise triggers and delegation rules |
| 2 | **Structured I/O** | Placeholder conventions (`{{env.*}}`, `{{user.*}}`, `{{output.*}}`) with type and source documented |
| 3 | **Explicit Actionable Steps** | Every operation: Pre-flight → Execute → Validate → Recover, with numbered imperative steps |
| 4 | **Complete Failure Strategies** | Error taxonomy table with 10+ product-specific codes; HALT vs retry per error type |
| 5 | **Absolute Single Responsibility** | One product (ActionTrail), one primary resource model (Trail); cross-product delegation to other skills |

## Trigger & Scope (Agent-Readable)

### SHOULD Use This Skill When

- User mentions "ActionTrail" OR "操作审计" OR "actiontrail" OR "trail" OR "跟踪"
- User mentions "审计日志" OR "操作日志" OR "事件查询" OR "审计事件"
- Task involves **trail lifecycle** (create, describe, update, delete, enable/disable logging)
- Task involves **event lookup/query** (search historical events, filter by time/user/resource)
- Task involves **delivery configuration** (OSS/SLS/MaxCompute delivery setup)
- Task involves **multi-account delivery** (org trail / `IsOrganizationTrail=true`): 全目录成员的操作事件投递到日志账号 → [references/multi-account-delivery.md](references/multi-account-delivery.md)
- Task involves **AccessKey audit** (last used info, events, IPs, products, resources)
- Task involves **data event selectors** (configure data-level event collection)
- Task involves **insight events** (enable/disable/query insight analysis)
- Task involves **advanced query** (scenes, templates, SQL-based event search)
- Task involves **data replenishment** (backfill historical events to delivery destinations)
- Task keywords: 操作审计, actiontrail, trail, 跟踪, 审计, audit, 事件, event, 日志, log,
  LookupEvents, CreateTrail, StartLogging, StopLogging, AccessKey审计
- User asks to audit, trace, or investigate API calls, resource changes, or user activities
  **via API, SDK, CLI, or automation**

### SHOULD NOT Use This Skill When

- Task is purely billing / account management → delegate to: `alicloud-billing-ops` (when present)
- Task is RAM / permission model only → delegate to: `alicloud-ram-ops` (when present)
- Task is about **SLS (Log Service)** log analysis or dashboard creation → delegate to:
  `alicloud-sls-ops` (when present)
- Task is about **OSS** bucket configuration or data management → delegate to:
  `alicloud-oss-ops` (when present)
- Task is about **MaxCompute** project management → delegate to:
  `alicloud-maxcompute-ops` (when present)
- User insists on **console-only** flows with no API → state limitation; do not invent
  undocumented HTTP steps

## Delegation Rules

| 能力 | 委托目标 | 说明 |
|------|----------|------|
| GCL 质量门禁 | `alicloud-gcl-runner-ops` | Optional GCL (`max_iter=5`); cross-checker role via `gcl_actiontrail_crosscheck.py`; rubric at [references/rubric.md](references/rubric.md) |

## Variable Convention (Agent-Readable)

| Placeholder | Meaning | Agent Action |
|-------------|---------|--------------|
| `{{env.ALIBABA_CLOUD_ACCESS_KEY_ID}}` | From runtime environment | NEVER ask the user; fail if unset |
| `{{env.ALIBABA_CLOUD_ACCESS_KEY_SECRET}}` | From runtime environment | NEVER ask the user; fail if unset |
| `{{env.ALIBABA_CLOUD_REGION_ID}}` | From runtime environment | Use documented default only if skill explicitly allows |
| `{{user.region}}` | User-supplied region | Ask once; reuse |
| `{{user.trail_name}}` | User-supplied trail name | Ask once; reuse |
| `{{user.oss_bucket_name}}` | User-supplied OSS bucket name | Ask once; reuse |
| `{{user.sls_project_arn}}` | User-supplied SLS project ARN | Ask once; reuse |
| `{{user.access_key_id}}` | User-supplied AccessKey ID to audit | Ask once; reuse |
| `{{user.start_time}}` | Event lookup start time (ISO 8601 UTC) | Ask once; reuse |
| `{{user.end_time}}` | Event lookup end time (ISO 8601 UTC) | Ask once; reuse |
| `{{user.event_type}}` | Event type filter | Ask once; reuse |
| `{{user.service_name}}` | Cloud service name filter | Ask once; reuse |
| `{{user.event_name}}` | Event name filter | Ask once; reuse |
| `{{user.oss_key_prefix}}` | OSS key prefix for trail delivery (letter start, 6-32) | Ask once; reuse |
| `{{user.event_selectors_json}}` | JSON array string for PutDataEventSelector `--EventSelectors` | Ask once; reuse |
| `{{output.trail_name}}` | From last API or CLI JSON response | Parse per OpenAPI or verified CLI path |
| `{{output.trail_status}}` | Trail logging status (Enable/Disable) | Parse per OpenAPI or verified CLI path |
| `{{output.next_token}}` | Pagination cursor from `$.NextToken` / `$.Data.NextToken` | Parse per OpenAPI or verified CLI path |
| `{{output.request_id}}` | API request ID for tracking | Parse per OpenAPI or verified CLI path |

> **`{{env.*}}` MUST NOT** be collected from the user. **`{{user.*}}`** MUST be collected
> interactively when missing.

> **凭据安全（强制）：** 参考 [Credential Masking 规则](../alicloud-skill-generator/references/credential-masking.md)

## API and Response Conventions (Agent-Readable)

- **OpenAPI is canonical** for path, query, body fields, enums, and response shapes.
- **Errors:** Map SDK/HTTP errors to `code` / `status` / message fields per spec.
- **Timestamps:** ISO 8601 with timezone when the API returns strings (e.g.
  `2026-04-28T10:00:00+08:00`).
- **Pagination:** `LookupEvents` / `LookupInsightEvents` use `NextToken`; `MaxResults` range 1-50. `ListDataEventSelectors` nests the cursor at `$.Data.NextToken`.

### Example Response Field Table

| Operation | JSON Path | Type | Description |
|-----------|-----------|------|-------------|
| CreateTrail | `$.Name` | string | Created trail name |
| DescribeTrails | `$.TrailList[].Name` | array | Trail names |
| DescribeTrails | `$.TrailList[].Status` | string | `Enable` / `Disable` / `Fresh` |
| GetTrailStatus | `$.IsLogging` | boolean | Whether logging is enabled |
| GetTrailStatus | `$.LatestDeliveryError` | string | Last delivery failure reason (empty = healthy) |
| LookupEvents | `$.Events[]` | array | Event records (free-form maps) |
| LookupEvents | `$.NextToken` | string | Pagination token |
| GetAccessKeyLastUsedInfo | `$.AccessKeyId` | string | Audited AccessKey |
| GetAccessKeyLastUsedEvents | `$.Events[]` | array | AK event records (`EventName`, `Source`, `UsedTimestamp`) |
| GetAccessKeyLastUsedIps | `$.Ips[]` | array | IP records (`Ip`, `Source`, `UsedTimestamp`) |
| GetAccessKeyLastUsedProducts | `$.Products[]` | array | Products accessed by AK |
| GetAccessKeyLastUsedResources | `$.Resources[]` | array | Resources accessed by AK |
| ListDataEventSelectors | `$.Data.DataEventSelectorInfos[]` | array | Selector list (filter on `TrailName`) |
| PutDataEventSelector | `$.RequestId` | string | Confirmation of selector configuration |

### Expected State Transitions

| Operation | Initial State | Target State | Poll Interval | Max Wait |
|-----------|---------------|--------------|---------------|----------|
| CreateTrail | — | created (`Fresh`, logging off) | 5s | 60s |
| StartLogging | disabled | enabled | 5s | 60s |
| StopLogging | enabled | disabled | 5s | 60s |
| DeleteTrail | any | deleted | 5s | 60s |

## Quick Start

### What This Skill Does

This skill enables you to configure, query, and manage ActionTrail audit logging on
Alibaba Cloud using the `aliyun` CLI (primary) or JIT Go SDK (fallback).

## Prerequisites

见 [执行环境配置](../alicloud-skill-generator/references/execution-environment.md)

### Verify Setup

```bash
# Check CLI and credentials
aliyun actiontrail DescribeRegions
```

### Your First Command

```bash
# List all trails
aliyun actiontrail DescribeTrails
```

### Next Steps

- [Core Concepts](references/core-concepts.md) — Understand ActionTrail architecture
- [Common Operations](#execution-flows-agent-readable) — Create, manage, and query trails and events
- [Troubleshooting](references/troubleshooting.md) — Fix common issues

## Capabilities at a Glance

| Operation | Description | Complexity | Risk Level |
|-----------|-------------|------------|------------|
| CreateTrail | Create a new trail for event delivery | Medium | Low |
| DescribeTrails | List all trails | Low | None |
| GetTrailStatus | Query trail logging status | Low | None |
| StartLogging | Enable trail logging | Low | Low |
| StopLogging | Disable trail logging | Low | Low |
| UpdateTrail | Modify trail configuration | Medium | Medium |
| DeleteTrail | Remove a trail | Low | **High** — irreversible |
| LookupEvents | Search historical events | Medium | None |
| GetAccessKeyLastUsedInfo | Query AccessKey last usage summary | Low | None |
| GetAccessKeyLastUsedEvents | Query specific events called by an AccessKey | Low | None |
| GetAccessKeyLastUsedIps | Query source IPs used by an AccessKey | Low | None |
| GetAccessKeyLastUsedProducts | Query products accessed by an AccessKey | Low | None |
| GetAccessKeyLastUsedResources | Query resources accessed by an AccessKey | Low | None |
| EnableInsight | Enable insight analysis | Low | Low |
| DisableInsight | Disable insight analysis | Low | Low |
| LookupInsightEvents | Query insight events | Medium | None |
| ListDataEventSelectors | List all data event selectors (filter by `TrailName` client-side) | Low | None |
| GetDataEventSelector | Get data event selector config for a trail | Low | None |
| PutDataEventSelector | Configure data event selectors (OSS data-plane events) | Medium | Low |
| DeleteDataEventSelector | Remove a data event selector | Low | Low |
| CreateDeliveryHistoryJob | Backfill historical events | Medium | Low |
| CreateComplianceTrail | Documented best-practice recipe (not an API): CreateTrail + StartLogging | Medium | Low |

> **EXECUTION MANDATORY RULE**: 所有 CLI 执行步骤 **必须** 通过 wrapper `./scripts/actiontrail-harness-wrapper.sh` 运行。
> 以下所有代码块中的 `aliyun actiontrail ...` 命令在执行时应替换为 `./scripts/actiontrail-harness-wrapper.sh <subcommand> ...`。
> 仅在 wrapper 脚本不可用时，才退回到原生 `aliyun actiontrail` CLI 调用。
> 参考 `## Runtime Rules` 中的 CLI path 规则。

## Execution Flows (Agent-Readable)

Every operation: **Pre-flight → Execute (SDK/API and `aliyun`) → Validate → Recover**.
Do not skip phases.

**Preference hint:** CLI is preferred for coverage and simplicity; Go SDK is used for
operations CLI does not expose.

### Operation: Create Trail

#### Pre-flight Checks (Create Trail)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| SDK / deps | Import client; version matches `metadata.api_profile` | No import error | Document install pin |
| CLI / deps | `aliyun version` | >= 3.3.23 | Install/upgrade CLI (§14.0) or fall back to JIT Go SDK |
| Credentials | Construct credential from env | Non-empty keys | HALT; user configures env |
| Region | `aliyun actiontrail DescribeRegions` | Region supported | Suggest valid region |
| Trail name | Validate name: 6-36 chars, lowercase start, alphanumeric/hyphen/underscore | Valid name | Ask user for valid name |
| Delivery target | At least one of OssBucketName, SlsProjectArn, MaxComputeProjectArn specified | At least one set | Ask user for delivery target |

#### CLI Execution (Create Trail)

```bash
aliyun actiontrail CreateTrail \
  --Name {{user.trail_name}} \
  --OssBucketName {{user.oss_bucket_name}} \
  --OssKeyPrefix {{user.oss_key_prefix}} \
  --EventRW All \
  --IsOrganizationTrail false
```

**Note:** By default, the created trail is in **`Fresh`** state (logging off). You must call
`StartLogging` to enable delivery.

#### SDK Execution (JIT Go Fallback)

```go
resp, err := client.CreateTrail(&actiontrail.CreateTrailRequest{
    Name:          dara.String("{{user.trail_name}}"),
    OssBucketName: dara.String("{{user.oss_bucket_name}}"),
    EventRW:       dara.String("All"),
})
// Enable delivery afterwards
_, err = client.StartLogging(&actiontrail.StartLoggingRequest{
    Name: dara.String("{{user.trail_name}}"),
})
```

See [API & SDK Usage](references/api-sdk-usage.md) for the full client setup.

#### Validation (Create Trail)

| Check | Method | Expected |
|-------|--------|----------|
| Trail created | `aliyun actiontrail DescribeTrails` | Trail appears in list |
| Trail name matches | `$.TrailList[0].Name` | Matches `{{user.trail_name}}` |
| Delivery target set | `$.TrailList[0].OssBucketName` | Matches `{{user.oss_bucket_name}}` |

#### Recovery (Create Trail)

| Error | Pattern | Action |
|-------|---------|--------|
| Trail name exists | `TrailAlreadyExistsException` | HALT; suggest different name |
| Invalid delivery config | `InvalidDeliveryConfigurationException` | HALT; set at least one of `OssBucketName` / `SlsProjectArn` / `MaxComputeProjectArn` |
| Invalid name / prefix | `InvalidTrailNameException` / `InvalidPrefixException` | HALT; 6-36 chars, lowercase letter start |
| Throttling / network | `Throttling` / `RequestError` | Retry with exponential backoff (3 attempts) |

### Operation: Describe Trails

#### Pre-flight Checks (Describe Trails)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |

#### CLI Execution (Describe Trails)

```bash
# List all trails
aliyun actiontrail DescribeTrails

# List trails with name filter
aliyun actiontrail DescribeTrails --NameList {{user.trail_name}}

# Include organization trails
aliyun actiontrail DescribeTrails --IncludeOrganizationTrail true
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Describe Trails)

| Check | Method | Expected |
|-------|--------|----------|
| Response received | `$.RequestId` | Non-empty |
| Trail list | `$.TrailList` | Array (may be empty) |

#### Recovery (Describe Trails)

| Error | Pattern | Action |
|-------|---------|--------|
| Throttling / network | `Throttling` / `RequestError` | Retry with backoff |

### Operation: Get Trail Status

#### Pre-flight Checks (Get Trail Status)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Trail exists | `aliyun actiontrail DescribeTrails` | Trail in list | HALT; trail not found |

#### CLI Execution (Get Trail Status)

```bash
aliyun actiontrail GetTrailStatus --Name {{user.trail_name}}
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Get Trail Status)

| Check | Method | Expected |
|-------|--------|----------|
| Status received | `$.IsLogging` | Boolean value |
| Latest delivery time | `$.LatestDeliveryTime` | ISO 8601 timestamp |

#### Recovery (Get Trail Status)

| Error | Pattern | Action |
|-------|---------|--------|
| Trail not found | `TrailNotFoundException` | HALT; suggest listing trails first |

### Operation: Start Logging

#### Pre-flight Checks (Start Logging)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Trail exists | `DescribeTrails` | Trail in list | HALT |
| Trail is disabled | `GetTrailStatus` | `IsLogging: false` | Already enabled; no action needed |

#### CLI Execution (Start Logging)

```bash
aliyun actiontrail StartLogging --Name {{user.trail_name}}
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Start Logging)

| Check | Method | Expected |
|-------|--------|----------|
| Logging enabled | `aliyun actiontrail GetTrailStatus --Name {{user.trail_name}}` | `IsLogging: true` |

#### Recovery (Start Logging)

| Error | Pattern | Action |
|-------|---------|--------|
| Trail not found | `TrailNotFoundException` | HALT |
| Already logging | `IsLogging: true` | Inform user; no action needed |

### Operation: Stop Logging

#### Pre-flight Checks (Stop Logging)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Trail exists | `DescribeTrails` | Trail in list | HALT |
| Trail is enabled | `GetTrailStatus` | `IsLogging: true` | Already disabled; no action needed |

#### CLI Execution (Stop Logging)

```bash
aliyun actiontrail StopLogging --Name {{user.trail_name}}
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Stop Logging)

| Check | Method | Expected |
|-------|--------|----------|
| Logging disabled | `aliyun actiontrail GetTrailStatus --Name {{user.trail_name}}` | `IsLogging: false` |

#### Recovery (Stop Logging)

| Error | Pattern | Action |
|-------|---------|--------|
| Trail not found | `TrailNotFoundException` | HALT |

### Operation: Update Trail

#### Pre-flight Checks (Update Trail)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Trail exists | `DescribeTrails` | Trail in list | HALT |

#### CLI Execution (Update Trail)

```bash
aliyun actiontrail UpdateTrail \
  --Name {{user.trail_name}} \
  --OssBucketName {{user.oss_bucket_name}} \
  --EventRW All
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Update Trail)

| Check | Method | Expected |
|-------|--------|----------|
| Trail updated | `aliyun actiontrail DescribeTrails` | Updated configuration reflected |

#### Recovery (Update Trail)

| Error | Pattern | Action |
|-------|---------|--------|
| Trail not found | `TrailNotFoundException` | HALT |
| Invalid delivery config / prefix | `InvalidDeliveryConfigurationException` / `InvalidPrefixException` | HALT; check delivery target and key prefix |

### Operation: Delete Trail

> **⚠️ DESTRUCTIVE — Requires explicit user confirmation before execution.**

#### Pre-flight Checks (Delete Trail)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Trail exists | `DescribeTrails` | Trail in list | HALT; trail not found |
| User confirmation | Ask user: "Are you sure you want to delete trail `{{user.trail_name}}`?" | Explicit "yes" | HALT |

#### CLI Execution (Delete Trail)

```bash
aliyun actiontrail DeleteTrail --Name {{user.trail_name}}
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Delete Trail)

| Check | Method | Expected |
|-------|--------|----------|
| Trail deleted | `aliyun actiontrail DescribeTrails` | Trail no longer in list |

#### Recovery (Delete Trail)

| Error | Pattern | Action |
|-------|---------|--------|
| Trail not found | `TrailNotFoundException` | Already deleted; inform user |
| — | *(none)* — `DeleteTrail` documents only `TrailNotFoundException` | Not-found means already deleted; treat as success |

### Operation: Lookup Events

#### Pre-flight Checks (Lookup Events)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |

#### CLI Execution (Lookup Events)

```bash
# Basic event lookup (no filter = last 7 days, backward order)
aliyun actiontrail LookupEvents

# Lookup within a time range
aliyun actiontrail LookupEvents \
  --StartTime {{user.start_time}} \
  --EndTime {{user.end_time}} \
  --MaxResults 50

# Filter by service + event name (max 2 LookupAttribute items per call)
aliyun actiontrail LookupEvents \
  --LookupAttribute.1.Key ServiceName --LookupAttribute.1.Value {{user.service_name}} \
  --LookupAttribute.2.Key EventName --LookupAttribute.2.Value {{user.event_name}}

# Filter by event type (e.g. ConsoleSignin)
aliyun actiontrail LookupEvents \
  --LookupAttribute.1.Key EventType --LookupAttribute.1.Value {{user.event_type}}

# Filter by AccessKey ID
aliyun actiontrail LookupEvents \
  --LookupAttribute.1.Key EventAccessKeyId --LookupAttribute.1.Value {{user.access_key_id}}

# Paginated lookup (repeat every request param + NextToken)
aliyun actiontrail LookupEvents \
  --MaxResults 50 \
  --NextToken {{output.next_token}}
```

**LookupAttribute keys:** `ServiceName`, `EventName`, `User`, `EventId`,
`ResourceType`, `ResourceName`, `EventRW`, `EventAccessKeyId`, `SensitiveAction`,
`SourceIpAddress`, `EventType`, `RoleName`. Full key-pair matrix:
[CLI Usage](references/cli-usage.md).

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Lookup Events)

| Check | Method | Expected |
|-------|--------|----------|
| Events received | `$.Events` | Array of event records |
| Pagination | `$.NextToken` | Present if more results |

#### Recovery (Lookup Events)

| Error | Pattern | Action |
|-------|---------|--------|
| Throttling | `Throttling` / `Throttling.User` | Retry with exponential backoff (max 3 attempts); limit is 10 calls/s |
| Invalid time range | `InvalidParameterCombination` / `InvalidParameterStartTime` / `InvalidParameterEndTime` | HALT; EndTime must be later than StartTime (ISO 8601 UTC) |
| Network error | `RequestError` / `ConnectionTimeout` | Retry with backoff |

### Operation: Get AccessKey Last Used Info

#### Pre-flight Checks (Get AccessKey Last Used Info)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |

#### CLI Execution (Get AccessKey Last Used Info)

```bash
aliyun actiontrail GetAccessKeyLastUsedInfo --AccessKey {{user.access_key_id}}
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Get AccessKey Last Used Info)

| Check | Method | Expected |
|-------|--------|----------|
| Info received | `$.AccountId` | Non-empty |

#### Recovery (Get AccessKey Last Used Info)

| Error | Pattern | Action |
|-------|---------|--------|
| AccessKey not found | `InvalidQueryParameter` | HALT; verify `--AccessKey`, and `--ServiceName` for Events/Ips/Resources |
| Throttling | `Throttling` | Retry with backoff (limit 50 calls/s for these APIs) |

### Operation: Get AccessKey Last Used Events

Queries the specific events invoked by an AccessKey, providing detailed audit context such as event names, target resources, and timestamps.

#### Pre-flight Checks (Get AccessKey Last Used Events)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |

#### CLI Execution (Get AccessKey Last Used Events)

```bash
aliyun actiontrail GetAccessKeyLastUsedEvents --AccessKey {{user.access_key_id}} --ServiceName {{user.service_name}}
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Get AccessKey Last Used Events)

| Check | Method | Expected |
|-------|--------|----------|
| Events received | `$.Events` | Array of event records |

#### Recovery (Get AccessKey Last Used Events)

| Error | Pattern | Action |
|-------|---------|--------|
| AccessKey not found | `InvalidQueryParameter` | HALT; verify `--AccessKey`, and `--ServiceName` for Events/Ips/Resources |
| Throttling | `Throttling` | Retry with backoff (limit 50 calls/s for these APIs) |

### Operation: Get AccessKey Last Used IPs

Queries the source IP addresses from which an AccessKey has made API calls, enabling geographic and network-based anomaly detection.

#### Pre-flight Checks (Get AccessKey Last Used IPs)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |

#### CLI Execution (Get AccessKey Last Used IPs)

```bash
aliyun actiontrail GetAccessKeyLastUsedIps --AccessKey {{user.access_key_id}} --ServiceName {{user.service_name}}
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Get AccessKey Last Used IPs)

| Check | Method | Expected |
|-------|--------|----------|
| IPs received | `$.Ips` | Array of IP address strings |

#### Recovery (Get AccessKey Last Used IPs)

| Error | Pattern | Action |
|-------|---------|--------|
| AccessKey not found | `InvalidQueryParameter` | HALT; verify `--AccessKey`, and `--ServiceName` for Events/Ips/Resources |
| Throttling | `Throttling` | Retry with backoff (limit 50 calls/s for these APIs) |

### Operation: Get AccessKey Last Used Products

Queries the Alibaba Cloud products (services) that an AccessKey has accessed, providing visibility into which services the key has permissions for and is actively using.

#### Pre-flight Checks (Get AccessKey Last Used Products)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |

#### CLI Execution (Get AccessKey Last Used Products)

```bash
aliyun actiontrail GetAccessKeyLastUsedProducts --AccessKey {{user.access_key_id}}
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Get AccessKey Last Used Products)

| Check | Method | Expected |
|-------|--------|----------|
| Products received | `$.Products` | Array of product code strings |

#### Recovery (Get AccessKey Last Used Products)

| Error | Pattern | Action |
|-------|---------|--------|
| AccessKey not found | `InvalidQueryParameter` | HALT; verify `--AccessKey`, and `--ServiceName` for Events/Ips/Resources |
| Throttling | `Throttling` | Retry with backoff (limit 50 calls/s for these APIs) |

### Operation: Get AccessKey Last Used Resources

Queries the specific resources that an AccessKey has accessed, providing the most granular view of AK activity for forensic investigation and resource-level audit.

#### Pre-flight Checks (Get AccessKey Last Used Resources)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |

#### CLI Execution (Get AccessKey Last Used Resources)

```bash
aliyun actiontrail GetAccessKeyLastUsedResources --AccessKey {{user.access_key_id}} --ServiceName {{user.service_name}}
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Get AccessKey Last Used Resources)

| Check | Method | Expected |
|-------|--------|----------|
| Resources received | `$.Resources` | Array of resource ARN strings |

#### Recovery (Get AccessKey Last Used Resources)

| Error | Pattern | Action |
|-------|---------|--------|
| AccessKey not found | `InvalidQueryParameter` | HALT; verify `--AccessKey`, and `--ServiceName` for Events/Ips/Resources |
| Throttling | `Throttling` | Retry with backoff (limit 50 calls/s for these APIs) |

### Operation: Enable Insight

#### Pre-flight Checks (Enable Insight)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |

#### CLI Execution (Enable Insight)

```bash
# Enable IP insight — detect operations from unfamiliar IP addresses
aliyun actiontrail EnableInsight --InsightType IpInsight

# Enable API call rate insight — detect unusual API call volume
aliyun actiontrail EnableInsight --InsightType ApiCallRateInsight

# Enable API error rate insight — detect unusual API error spikes
aliyun actiontrail EnableInsight --InsightType ApiErrorRateInsight

# Enable AccessKey insight — detect unusual AccessKey call patterns
aliyun actiontrail EnableInsight --InsightType AkInsight

# Enable policy change insight — detect permission changes
aliyun actiontrail EnableInsight --InsightType PolicyChangeInsight

# Enable password change insight — detect password changes
aliyun actiontrail EnableInsight --InsightType PasswordChangeInsight

# Enable trail concealment insight — detect trail disable/deletion attempts
aliyun actiontrail EnableInsight --InsightType TrailConcealmentInsight
```

**Supported InsightType values (7 types):**

| InsightType | Detection Scenario | Best Practice Use Case |
|-------------|-------------------|----------------------|
| `IpInsight` | Operations from unfamiliar IP addresses | Detect AccessKey theft — hacker uses stolen AK from new region |
| `ApiCallRateInsight` | Unusual API call volume changes | Detect employee offboarding — bulk resource deletion spikes |
| `ApiErrorRateInsight` | Unusual API error rate spikes | Detect resource dependency breakage — deleted resource causes cascading failures |
| `AkInsight` | Unusual AccessKey call patterns | Detect AK misuse — abnormal call frequency or time pattern |
| `PolicyChangeInsight` | Permission/ policy changes | Detect unauthorized privilege escalation |
| `PasswordChangeInsight` | Password change events | Detect account compromise — unexpected password reset |
| `TrailConcealmentInsight` | Trail disable/deletion attempts | Detect audit evasion — attacker tries to cover tracks by disabling trails |

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Enable Insight)

| Check | Method | Expected |
|-------|--------|----------|
| Insight enabled | `aliyun actiontrail GetInsightTypes` | `InsightTypes.<type>` == `Enable` |

#### Recovery (Enable Insight)

| Error | Pattern | Action |
|-------|---------|--------|
| Invalid type | `InsightTypeNotAvailable` | HALT; use one of: IpInsight, ApiCallRateInsight, ApiErrorRateInsight, AkInsight, PolicyChangeInsight, PasswordChangeInsight, TrailConcealmentInsight |

### Operation: Lookup Insight Events

#### Pre-flight Checks (Lookup Insight Events)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |
| Insight enabled | `aliyun actiontrail GetInsightTypes` | At least one InsightType enabled | HALT; enable insight first |

#### CLI Execution (Lookup Insight Events)

```bash
# Query insight events of one type (LookupAttribute, not --InsightType)
aliyun actiontrail LookupInsightEvents \
  --LookupAttribute.1.Key InsightType --LookupAttribute.1.Value IpInsight

# Query with time range (span <= 93 days, within 90 days)
aliyun actiontrail LookupInsightEvents \
  --LookupAttribute.1.Key InsightType --LookupAttribute.1.Value ApiCallRateInsight \
  --StartTime "2026-05-01T00:00:00Z" \
  --EndTime "2026-05-15T23:59:59Z" \
  --MaxResults 50
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Lookup Insight Events)

| Check | Method | Expected |
|-------|--------|----------|
| Events received | `$.Events` | Array of insight event records |

#### Recovery (Lookup Insight Events)

| Error | Pattern | Action |
|-------|---------|--------|
| No insight enabled | `InsightTypeNotAvailable` | HALT; enable the InsightType first |
| No events found | Empty array | Inform user: insight events may take up to 24 hours to generate after enabling |

### Operation: Disable Insight

#### Pre-flight Checks (Disable Insight)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |
| Insight enabled | `aliyun actiontrail GetInsightTypes` | `InsightTypes.<type>` == `Enable` | HALT — disable Insight before retrying |

#### CLI Execution (Disable Insight)

```bash
aliyun actiontrail DisableInsight --InsightType IpInsight
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Disable Insight)

| Check | Method | Expected |
|-------|--------|----------|
| Insight disabled | `aliyun actiontrail GetInsightTypes` | `InsightTypes.<type>` no longer `Enable` |

#### Recovery (Disable Insight)

| Error | Pattern | Action |
|-------|---------|--------|
| Insight not enabled | `InsightTypeNotAvailable` | HALT; insight type was not enabled |
| Invalid type | `InsightTypeNotAvailable` | HALT; use one of the valid types |

### Operation: Get Insight Types

#### Pre-flight Checks (Get Insight Types)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |

#### CLI Execution (Get Insight Types)

```bash
aliyun actiontrail GetInsightTypes
```

#### CLI Response Shape (Get Insight Types)

`InsightTypes` is a **map** from type to state, not an array:

```json
{ "InsightTypes": { "IpInsight": "Enable", "AkInsight": "Disable" }, "RequestId": "..." }
```

#### SDK Execution (JIT Go Fallback)

```go
response, err := client.GetInsightTypes()
```

#### Validation (Get Insight Types)

| Check | Method | Expected |
|-------|--------|----------|
| Response received | `$.RequestId` | Non-empty |
| Insight types map | `$.InsightTypes` | Object mapping each insight type to `Enable`/`Disable` |

#### Recovery (Get Insight Types)

| Error | Pattern | Action |
|-------|---------|--------|
| Network error | `RequestError` / `ConnectionTimeout` | Retry with backoff |

### Operation: List Data Event Selectors

Lists all data event selectors configured for the account. Data event selectors control which **data-plane** events (e.g., OSS object read/write) are collected by ActionTrail. `ListDataEventSelectors` takes **no** trail filter — filter the returned `TrailName` client-side.

#### Pre-flight Checks (List Data Event Selectors)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |
| Trail exists | `aliyun actiontrail DescribeTrails --NameList {{user.trail_name}}` | Trail in list | HALT; trail not found |

#### CLI Execution (List Data Event Selectors)

```bash
# List every selector in the account, then filter by trail
aliyun actiontrail ListDataEventSelectors --MaxResults 20
aliyun actiontrail ListDataEventSelectors --MaxResults 20 \
  | jq --arg t {{user.trail_name}} '.Data.DataEventSelectorInfos[]? | select(.TrailName == $t)'
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (List Data Event Selectors)

| Check | Method | Expected |
|-------|--------|----------|
| Selectors received | `$.Data.DataEventSelectorInfos[]` | Array of selector objects (may be empty) |

#### Recovery (List Data Event Selectors)

| Error | Pattern | Action |
|-------|---------|--------|
| Trail not found | `TrailNotFoundException` | HALT; verify trail name |
| Network error | `RequestError` / `ConnectionTimeout` | Retry with backoff |

### Operation: Get Data Event Selector

Gets the details of a specific data event selector configuration, including which data event types, resources, and regions are being monitored.

#### Pre-flight Checks (Get Data Event Selector)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |
| Trail exists | `aliyun actiontrail DescribeTrails` | Trail in list | HALT; trail not found |

#### CLI Execution (Get Data Event Selector)

```bash
aliyun actiontrail GetDataEventSelector --TrailName {{user.trail_name}}
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Get Data Event Selector)

| Check | Method | Expected |
|-------|--------|----------|
| Selector details received | `$.DataEventSelectors` / `$.TrailArn` | Selector JSON array string plus the trail ARN |

#### Recovery (Get Data Event Selector)

| Error | Pattern | Action |
|-------|---------|--------|
| Trail not found | `TrailNotFoundException` | HALT; verify trail name |
| No selector configured | Empty response | Inform user; no data event selector exists for this trail |

### Operation: Put Data Event Selector

Configures or updates a data event selector for a trail. This operation enables ActionTrail to capture **data-plane events** (e.g., OSS `GetObject`, `PutObject`) in addition to management-plane events.

> **Typical use case:** Enable OSS data event auditing to track who accessed, uploaded, or deleted objects in sensitive buckets.

#### Pre-flight Checks (Put Data Event Selector)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |
| Trail exists | `aliyun actiontrail DescribeTrails` | Trail in list | HALT; trail not found |
| EventSelectors JSON | Validate structure | JSON **array** of objects | HALT; fix JSON syntax |

#### CLI Execution (Put Data Event Selector)

```bash
# Enable OSS data-plane events for all buckets of the trail
aliyun actiontrail PutDataEventSelector \
  --TrailName {{user.trail_name}} \
  --EventSelectors '[{"ServiceName":"Oss","ReadWriteType":"All"}]'

# Enable OSS data-plane events for specific object actions
aliyun actiontrail PutDataEventSelector \
  --TrailName {{user.trail_name}} \
  --EventSelectors '[{"ServiceName":"Oss","ReadWriteType":"All","EventName":{"Equals":["GetObject","PutObject","DeleteObject"]}}]'

# Restrict a non-all-region trail to specific regions
aliyun actiontrail PutDataEventSelector \
  --TrailName {{user.trail_name}} \
  --EventSelectors '[{"ServiceName":"Oss","ReadWriteType":"Write"}]' \
  --IsTrailAllRegion false \
  --TrailRegionIds cn-hangzhou,cn-shanghai
```

**EventSelectors JSON structure** (an array, max 20 elements):

| Field | Type | Description |
|-------|------|-------------|
| `ServiceName` | string | Capitalized product name: `Oss`, `Rds`, `Ecs` |
| `ReadWriteType` | string | `Read`, `Write`, `All` |
| `EventName` | object | `{"Equals":[...]}` or `{"NotEquals":[...]}` |
| `ResourceArn` | object | `{"Equals":[...arn]}` or `{"NotEquals":[...arn]}` |

> There is no `EventType`, `ResourceName`, or `Region` field in `EventSelectors`.
> Region scope comes from the request params `--IsTrailAllRegion` / `--TrailRegionIds`.
> OSS is the most common data service; availability varies by region — check
> `aliyun actiontrail ListDataEventServices`.

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Put Data Event Selector)

| Check | Method | Expected |
|-------|--------|----------|
| Selector configured | `aliyun actiontrail GetDataEventSelector --TrailName {{user.trail_name}}` | Updated selector JSON returned |

#### Recovery (Put Data Event Selector)

| Error | Pattern | Action |
|-------|---------|--------|
| Trail not found | `TrailNotFoundException` | HALT; verify trail name |
| Invalid JSON | `InvalidQueryParameter` | HALT; fix the EventSelectors JSON array syntax |
| Unsupported service | `InvalidQueryParameter` | HALT; verify ServiceName via ListDataEventServices |

### Operation: Delete Data Event Selector

Removes a data event selector from a trail, stopping collection of data-plane events for the configured service.

> **⚠️ WARNING:** Deleting a data event selector permanently stops data-plane event collection. Historical data in OSS/SLS delivery is preserved.

#### Pre-flight Checks (Delete Data Event Selector)

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |
| Trail exists | `aliyun actiontrail DescribeTrails` | Trail in list | HALT; trail not found |
| User confirmation | Ask user: "This will stop data-plane event collection for trail `{{user.trail_name}}`. Continue?" | Explicit "yes" | HALT |

#### CLI Execution (Delete Data Event Selector)

```bash
aliyun actiontrail DeleteDataEventSelector --TrailName {{user.trail_name}}
```

**JIT Go SDK fallback:** 参见 [API & SDK Usage](references/api-sdk-usage.md)

#### Validation (Delete Data Event Selector)

| Check | Method | Expected |
|-------|--------|----------|
| Selector removed | `aliyun actiontrail GetDataEventSelector --TrailName {{user.trail_name}}` | Empty `EventSelectors` (config cleared) |

#### Recovery (Delete Data Event Selector)

| Error | Pattern | Action |
|-------|---------|--------|
| Trail not found | `TrailNotFoundException` | HALT; verify trail name |
| No selector exists | Empty response | Inform user; no selector to delete |

### Operation: Create Compliance Trail (Best Practice)

Creates a trail that meets compliance requirements: all regions, all event types,
OSS delivery with encryption, and immediate logging activation.

#### Pre-flight Checks (Create Compliance Trail (Best Practice))

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Credentials | Env vars set | Non-empty | HALT |
| OSS bucket | Verify bucket exists and supports SSE-KMS | Bucket accessible | HALT; create or configure OSS bucket first |
| Trail name | Validate: 6-36 chars, lowercase start | Valid name | Ask user for valid name |

#### CLI Execution (Create Compliance Trail (Best Practice))

```bash
# Step 1: Create trail with all-region, all-event coverage
aliyun actiontrail CreateTrail \
  --Name {{user.trail_name}} \
  --OssBucketName {{user.oss_bucket_name}} \
  --OssKeyPrefix compliance-audit \
  --EventRW All \
  --TrailRegion All \
  --IsOrganizationTrail false

# Step 2: Enable logging immediately
aliyun actiontrail StartLogging --Name {{user.trail_name}}

# Step 3: Verify trail status
aliyun actiontrail GetTrailStatus --Name {{user.trail_name}}
```

**Compliance checklist:**

- [ ] Trail covers **all regions** (`--TrailRegion All`)
- [ ] Trail captures **all event types** (`--EventRW All`)
- [ ] Logging is **enabled** (`StartLogging`)
- [ ] OSS bucket uses **SSE-KMS** or **SSE-OSS** encryption (configure on OSS side)
- [ ] OSS bucket has **WORM policy** for data immutability (configure on OSS side)
- [ ] RAM permissions follow **least-privilege** principle

#### SDK Execution (JIT Go Fallback)

```go
// Step 1: Create compliance trail
createResp, err := client.CreateTrail(&actiontrail.CreateTrailRequest{
    Name:          dara.String("{{user.trail_name}}"),
    OssBucketName: dara.String("{{user.oss_bucket_name}}"),
    EventRW:       dara.String("All"),
    TrailRegion:   dara.String("All"),
})

// Step 2: Enable logging
_, err = client.StartLogging(&actiontrail.StartLoggingRequest{
    Name: dara.String("{{user.trail_name}}"),
})
```

#### Validation (Create Compliance Trail (Best Practice))

| Check | Method | Expected |
|-------|--------|----------|
| Trail created | `aliyun actiontrail DescribeTrails` | Trail in list with `TrailRegion: All` |
| All events | `$.TrailList[0].EventRW` | `All` |
| Logging enabled | `aliyun actiontrail GetTrailStatus --Name {{user.trail_name}}` | `IsLogging: true` |

#### Recovery (Create Compliance Trail (Best Practice))

| Error | Pattern | Action |
|-------|---------|--------|
| Trail exists | `TrailAlreadyExistsException` | HALT; use different name or update existing trail |
| Quota exceeded | `MaximumNumberOfTrailsExceededException` | HALT; max 5 trails per region, delete unused ones first |

> **Failure Recovery Reference:** See [failure-recovery.md](references/failure-recovery.md)
> (19 error codes + HALT/Retry matrix).
> **Well-Architected Assessment:** See [well-architected.md](references/well-architected.md).
> **GCL Cross-Checker:** See [gcl-crosscheck.md](references/gcl-crosscheck.md).

## Quality Gate (GCL)

Participates in GCL per
[`AGENTS.md` §12](../docs/gcl-spec.md#generator-critic-loop-gcl--implementation-spec).

- **GCL level:** optional (`max_iter=5`, `docs/gcl-spec.md` §8)
- **Primary role:** Audit / event lookup (read-heavy)
- **Cross-checker:** `gcl_actiontrail_crosscheck.py` vs cloud-side events
- **Safety-critical:** `DeleteTrail`, `DeleteDataEventSelector`, `StopLogging`

**GCL artifacts:**

- [`references/rubric.md`](references/rubric.md) — Critic scoring dimensions
- [`references/prompt-templates.md`](references/prompt-templates.md) — Generator / Critic
- [`references/gcl-crosscheck.md`](references/gcl-crosscheck.md) — `PHANTOM_PASS`, etc.

Destructive trail operations SHOULD run through GCL before returning results.

## Reference Directory

- [Core Concepts](references/core-concepts.md)
- [API & SDK Usage](references/api-sdk-usage.md)
- [CLI Usage](references/cli-usage.md)
- [Troubleshooting Guide](references/troubleshooting.md)
- [Failure Recovery](references/failure-recovery.md) — Error taxonomy (19 codes) + HALT/Retry matrix
- [Well-Architected Assessment](references/well-architected.md) — WAF security/stability/cost/efficiency/performance
- [GCL Cross-Checker](references/gcl-crosscheck.md) — Quality Gate cross-check with companion script
- [GCL Rubric](references/rubric.md) — Critic scoring dimensions
- [GCL Prompt Templates](references/prompt-templates.md) — Generator / Critic prompts
- [Knowledge Base](references/knowledge-base.md) — Fault patterns (5 AT patterns + 2 cross-product scenarios)
- [Integration](references/integration.md) — JIT Go SDK integration
- [Multi-Account Delivery](references/multi-account-delivery.md) — 多账号跟踪（`IsOrganizationTrail=true`）执行细节：固定命名 / 关键参数 / 幂等探测 / 校验命令 / 回滚 / 成本 / 常见失败
- [Advanced Query SDK Runbook](references/advanced-query-sdk.md) — Executable Go client for Advanced Query templates/history, lifecycle events, data event services, governance metrics
- [Monitoring](references/monitoring.md) — Monitoring and observability
- [Prompts](references/prompt-examples.md) — 14 categories of copy-paste prompt templates (event lookup, AK audit, Insight triage, trail lifecycle, delivery, data events, org trail, compliance, troubleshooting, reporting, SQL, cross-skill, cost, automation) + capability-boundary table

## See Also — Meta-Skill Rules

This skill is subject to cross-cutting rules defined by the
[alicloud-skill-generator](../alicloud-skill-generator/SKILL.md) meta-skill.

- **[Code Snippets Rule](../alicloud-skill-generator/templates/code-snippets.md)** —
  When `cli_applicability: sdk-only` (CLI 不足以覆盖完整功能，必须依赖 SDK/API 方式),
  the skill MUST provide `assets/code-snippets/` with runnable Go SDK code.
  **DOES NOT APPLY** — 本 skill 为 `dual-path`，CLI/SDK 已覆盖，无需 code snippets.
