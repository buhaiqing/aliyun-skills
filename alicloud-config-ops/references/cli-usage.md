<!-- markdownlint-disable MD003 MD013 MD022 MD024 MD034 MD041 MD060 -->

# CLI Usage — Alibaba Cloud Cloud Config (`aliyun config`)

## Overview

| Property | Value |
|---|---|
| CLI product | `config` |
| API version | `2019-01-08` |
| Operations | 25 (8 marked `[Deprecated]`) |
| Output | JSON by default (no `--output json` needed) |
| Optional plugin | `aliyun-cli-config` |

`aliyun config --help` prints the authoritative operation list and flags the deprecated ones. The
2019-01-08 API is a **legacy surface**: Alibaba Cloud labels it "not recommended" and pushes new
capabilities to 2020-09-07, which the CLI does not expose.

## Install and Verify

```bash
aliyun version                  # verified with 3.3.23
aliyun config --help            # must list Product: Config / Version: 2019-01-08
aliyun plugin install --names aliyun-cli-config   # optional enhanced plugin
```

If `aliyun config --help` reports an unknown product, the CLI build predates Config support or the
product name was mistyped. Do not substitute `cloudconfig`.

## Command Structure

```bash
aliyun config <OperationName> --Param1 value1 --Param2 value2
```

Wrapper-first rule (repo §15.8): all calls must go through
`alicloud-config-ops/scripts/config-harness-wrapper.sh`. Calls routed through the harness guard are
refused with exit 64 when the wrapper exists; a bare shell `aliyun config` bypasses the guard but is
a policy violation and produces no wrapper trace. See [integration.md](integration.md).

```bash
cd alicloud-config-ops
./scripts/config-harness-wrapper.sh ListDiscoveredResources --PageNumber 1 --PageSize 100
./scripts/config-harness-wrapper.sh DescribeComplianceSummary
```

## Parameter Conventions

| Kind | Form | Config-specific note |
|---|---|---|
| Scalars | `--PageSize 100` | |
| Booleans | `--EnterpriseEdition false` | lowercase `true` / `false` |
| Timestamps | `--StartTime 1716163200000` | epoch **milliseconds**, not seconds |
| Multi-value IDs | `--ConfigRuleIds cr-a,cr-b` | **comma-separated**, ≤ 20 |
| Multi-value types | `--ResourceTypes ACS::ECS::Instance,ACS::OSS::Bucket` | comma-separated |
| Multi-value regions | `--Regions cn-hangzhou,cn-shanghai` | comma-separated |
| JSON values | `--DeliveryChannelCondition '[{"filterType":"ResourceType","values":["ACS::OSS::Bucket"],"multiple":true}]'` | only on deprecated delivery ops |

Two CLI conventions that **do not** apply here:

| Convention | Status for `config` |
|---|---|
| RepeatList `--X.1 v1 --X.2 v2` | Not declared by any `aliyun config <Op> --help`; list-like parameters are comma-separated strings |
| JSON array for list parameters `--X '["a","b"]'` | Not used for `ConfigRuleIds` / `ResourceTypes` / `Regions`; JSON arrays appear only inside string values (e.g. `DeliveryChannelCondition`) |

Passing `'["cr-a","cr-b"]'` to `--ConfigRuleIds` sends one literal bracket string; the parameter is
not a JSON array and will not be split into IDs. Always confirm with
`aliyun config <Op> --help` before composing a new command.

## Command Map

### Inventory and detail (read-only)

| Goal | Command |
|---|---|
| List resources | `aliyun config ListDiscoveredResources --PageNumber 1 --PageSize 100` |
| Filter by type/region | `aliyun config ListDiscoveredResources --PageNumber 1 --PageSize 100 --ResourceTypes ACS::ECS::Instance --Regions cn-hangzhou` |
| Find one resource by ID | `aliyun config ListDiscoveredResources --PageNumber 1 --PageSize 100 --ResourceId i-xxx` |
| Include deleted resources | `aliyun config ListDiscoveredResources --PageNumber 1 --PageSize 100 --ResourceDeleted 0` |
| Resource detail + configuration | `aliyun config DescribeDiscoveredResource --ResourceId i-xxx --ResourceType ACS::ECS::Instance --Region cn-hangzhou` |
| Count by type | `aliyun config GetDiscoveredResourceCounts --GroupByKey ResourceType` |
| Count by region | `aliyun config GetDiscoveredResourceCounts --GroupByKey Region` |
| Supported resource types | `aliyun config GetSupportedResourceTypes` |
| Monitored-resource overview | `aliyun config GetDiscoveredResourceSummary` |

### Monitoring scope (read-only first)

| Goal | Command |
|---|---|
| Show current scope and status | `aliyun config DescribeConfigurationRecorder` |
| Enable / set scope (**side effect**) | `aliyun config StartConfigurationRecorder` — requires confirmation |
| Change monitored types (**side effect**) | `aliyun config PutConfigurationRecorder --ResourceTypes ACS::ECS::Instance,ACS::OSS::Bucket`★ |

### Timeline (read-only)

| Goal | Command |
|---|---|
| Configuration history | `aliyun config GetResourceConfigurationTimeline --Region cn-hangzhou --ResourceId i-xxx --ResourceType ACS::ECS::Instance --Limit 100` |
| Configuration history in a window | add `--StartTime <ms> --EndTime <ms>` |
| Continue a timeline page | add `--NextToken <token>` |
| Compliance history | `aliyun config GetResourceComplianceTimeline --Region cn-hangzhou --ResourceId i-xxx --ResourceType ACS::ECS::Instance --Limit 100` |

### Rules (read + gated writes)

| Goal | Command |
|---|---|
| List rules | `aliyun config ListConfigRules --PageNumber 1 --PageSize 100` |
| Filter by state | `aliyun config ListConfigRules --ConfigRuleState ACTIVE` |
| Filter by compliance | `aliyun config ListConfigRules --ComplianceType NON_COMPLIANT` |
| Filter by risk | `aliyun config ListConfigRules --RiskLevel 1` |
| Rule detail | `aliyun config DescribeConfigRule --ConfigRuleId cr-xxx` |
| Trigger one evaluation (**side effect**) | `aliyun config StartConfigRuleEvaluation --ConfigRuleId cr-xxx` — requires confirmation |
| Trigger a whole pack (**side effect**) | `aliyun config StartConfigRuleEvaluation --CompliancePackId cp-xxx` — requires confirmation |
| Enable rules (**side effect**, deprecated op) | `aliyun config ActiveConfigRules --ConfigRuleIds cr-a,cr-b`★ |
| Stop rules (**side effect**) | `aliyun config StopConfigRules --ConfigRuleIds cr-a,cr-b` — requires confirmation |
| Delete rules (**destructive**) | `aliyun config DeleteConfigRules --ConfigRuleIds cr-a,cr-b` — explicit confirmation, irreversible |

### Evaluation and compliance (read-only)

| Goal | Command |
|---|---|
| Rule results | `aliyun config DescribeEvaluationResults --ConfigRuleId cr-xxx --PageNumber 1 --PageSize 100` |
| Resource results | `aliyun config DescribeEvaluationResults --ResourceType ACS::ECS::Instance --ResourceId i-xxx --PageNumber 1 --PageSize 100` |
| Compliance for a resource | `aliyun config DescribeCompliance --ResourceType ACS::ECS::Instance --ResourceId i-xxx` |
| Compliance for a rule | `aliyun config DescribeCompliance --ConfigRuleId cr-xxx --ResourceType ACS::ECS::Instance --ResourceId i-xxx` |
| Account compliance summary | `aliyun config DescribeComplianceSummary` |

### Delivery channel (deprecated)

| Goal | Command |
|---|---|
| Show channels | `aliyun config DescribeDeliveryChannels --DeliveryChannelIds dc-xxx`★ |
| Create / update channel | `aliyun config PutDeliveryChannel --DeliveryChannelType SLS --DeliveryChannelTargetArn acs:log:... --DeliveryChannelAssumeRoleArn acs:ram::...`★ |

`PutDeliveryChannel` is deprecated and its role/target ARNs must already exist. Prefer the
2020-09-07 delivery APIs when the caller can use an SDK.

### Legacy account-group parameters (deprecated)

| Goal | Command |
|---|---|
| Aggregate resource list | `aliyun config ListAggregateDiscoveredResources --AggregatorId ag-xxx --PageNumber 1 --PageSize 100`★ |
| Aggregate resource detail | `aliyun config GetAggregateDiscoveredResource --AggregatorId ag-xxx --Region cn-hangzhou --ResourceId i-xxx --ResourceType ACS::ECS::Instance`★ |

Both are deprecated in favour of 2020-09-07 aggregate operations and require an `AggregatorId` that
the 2019-01-08 API cannot create — the CLI cannot manage account groups at all.

## Deprecated Operations

`aliyun config --help` marks these `[Deprecated]`:

| Operation | Why it matters |
|---|---|
| `ActiveConfigRules` | Rule enablement moved to 2020-09-07 `ActiveConfigRules` |
| `DescribeDeliveryChannels` | Use `ListConfigDeliveryChannels` (2020-09-07) |
| `PutDeliveryChannel` | Use `CreateConfigDeliveryChannel` / `UpdateConfigDeliveryChannel` (2020-09-07) |
| `PutConfigurationRecorder` | Use `UpdateConfigurationRecorder` (2020-09-07) |
| `PutConfigRule` | Use `CreateConfigRule` / `UpdateConfigRule` (2020-09-07) |
| `PutEvaluations` | Callback for custom FC rules; 2020-09-07 version is the supported one |
| `ListAggregateDiscoveredResources` | Use `ListAggregateDiscoveredResources` (2020-09-07) |
| `GetAggregateDiscoveredResource` | Use `GetAggregateDiscoveredResource` (2020-09-07) |

Deprecated does not mean disabled — the CLI still executes them. It means the parameter shape is
frozen and will not gain features.

## CLI Coverage Gap

| Capability | CLI (`2019-01-08`) | Where it lives |
|---|---|---|
| Inventory, detail, timeline | Yes | CLI |
| Rule list/detail, evaluation, stop/delete | Yes | CLI |
| Compliance counts and summary | Yes | CLI |
| Account groups (create/update/delete/list) | **No** | 2020-09-07 SDK/OpenAPI |
| Compliance packs (create/update/delete, per-pack results) | **No** | 2020-09-07 SDK/OpenAPI |
| Remediation settings and execution | **No** | 2020-09-07 SDK/OpenAPI |
| Advanced search (SQL), inventory export files | **No** | 2020-09-07 SDK/OpenAPI |
| Delivery channel v2 CRUD | **No** (deprecated v1 upsert only) | 2020-09-07 SDK/OpenAPI |
| Ignore / revert evaluation results | **No** | 2020-09-07 SDK/OpenAPI |
| Report templates | **No** | 2020-09-07 SDK/OpenAPI |

Calling a 2020-09-07 operation through the CLI fails with `not a valid api` (verified on 3.3.23).
Route those requests through the Go SDK instead of inventing CLI flags.

## JSON Handling

`Configuration`, `ConfigurationDiff`, and `Tags` are **JSON strings**, not objects. Parse before
projecting:

```bash
aliyun config DescribeDiscoveredResource \
  --ResourceId i-xxx --ResourceType ACS::ECS::Instance --Region cn-hangzhou \
  | jq '.DiscoveredResourceDetail | {id: .ResourceId, status: .ResourceStatus, config: (.Configuration | fromjson)}'
```

```bash
aliyun config ListDiscoveredResources --PageNumber 1 --PageSize 100 \
  | jq '{total: .DiscoveredResourceProfiles.TotalCount,
         byType: [.DiscoveredResourceProfiles.DiscoveredResourceProfileList[]
                  | {type: .ResourceType, id: .ResourceId, status: .ResourceStatus}]}'
```

Keep output narrow: a full `ListDiscoveredResources` page of 100 resources can exceed any useful
context budget. Always `jq`-project before printing.

## Verification Commands

```bash
aliyun config --help | head -5
aliyun config DescribeConfigurationRecorder
aliyun config ListDiscoveredResources --PageNumber 1 --PageSize 1 \
  | jq '.DiscoveredResourceProfiles | {TotalCount, PageSize}'
aliyun config GetSupportedResourceTypes | jq '.ResourceTypes | length'
```

If `DescribeConfigurationRecorder` shows the service is not registered, inventory APIs return
empty results — that is a pre-flight failure, not a CLI problem.
