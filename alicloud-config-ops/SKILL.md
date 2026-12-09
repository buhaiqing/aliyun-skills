---
name: alicloud-config-ops
description: >-
  Use when the user needs to audit or inventory Alibaba Cloud resources with
  Cloud Config (配置审计) — cross-region resource inventory, configuration change
  history, compliance rules (合规规则), compliance packs (合规包), compliance
  statistics, and one-shot rule evaluation. User mentions 配置审计, Cloud Config,
  资源清单, 配置变更历史, 配置时间线, 合规规则, 合规包, 合规统计, 不合规资源,
  or asks "what changed on this resource" or "which resources are non-compliant"
  — even without naming the product. Not for billing, RAM permission design,
  ActionTrail operation logs, Security Center (SAS), or single-resource ECS/RDS
  lifecycle troubleshooting.
license: MIT
compatibility: >-
  Official Alibaba Cloud CLI (`aliyun` >= 3.3.23, Go binary, no runtime), Go
  1.21+ runtime (for JIT SDK fallback), valid API credentials, network access to
  Alibaba Cloud endpoints. Optional plugin: `aliyun plugin install --names
  aliyun-cli-config`.
metadata:
  author: alicloud
  version: "1.0.0"
  last_updated: "2026-12-09"
  runtime: Harness AI Agent, Claude Code, Cursor, or compatible Agent runtimes
  go_version_minimum: "1.21"
  go_version_jit: "1.24+"
  api_profile: "Config 2019-01-08 (RPC, product code config)"
  cli_applicability: "dual-path"
  cli_support_evidence: >-
    Confirmed via `aliyun config --help` — Product Config (配置审计), Version
    2019-01-08, 25 APIs exposed (e.g. ListDiscoveredResources,
    DescribeDiscoveredResource, GetResourceConfigurationTimeline,
    ListConfigRules, DescribeConfigRule, DescribeComplianceSummary,
    StartConfigRuleEvaluation), optional plugin `aliyun-cli-config`.
    Features that exist only in API 2020-09-07 (account groups, compliance-pack
    CRUD, remediation) are SDK/OpenAPI only and are not exposed by this CLI
    product.
  environment:
    - ALIBABA_CLOUD_ACCESS_KEY_ID
    - ALIBABA_CLOUD_ACCESS_KEY_SECRET
    - ALIBABA_CLOUD_REGION_ID
---

> This skill follows the [Agent Skill OpenSpec](https://agentskills.io/specification).

# Alibaba Cloud Cloud Config (配置审计) Operations Skill

## Overview

Alibaba Cloud **Cloud Config** (配置审计, API product code **Config**) is a
**resource audit service**: it records resource configuration history across
regions and continuously evaluates that history against compliance rules. This
skill is an **operational runbook** for agents: explicit scope, credential
rules, pre-flight checks, **dual-path execution** (official `aliyun config` CLI
as the primary path, JIT Go SDK for API 2020-09-07 features), response
validation, and failure recovery.

**Primary resource model:** discovered **resources** identified by
`(AccountId, Region, ResourceType, ResourceId)`, with derived audit objects:
configuration timeline entries, compliance rules, evaluation results, and
compliance statistics.

Key product facts that shape every flow:

- **Monitoring scope is a resource-type allowlist.** Only resource types inside
  the recorder scope are tracked. A custom scope does **not** auto-include new
  services; the default all-type scope does.
- **10-minute recording window.** A change that is reverted inside the same
  window may be invisible; do not claim per-mutation forensics.
- **Configuration history is retained long-term (10 years per product docs).**
  Query windows are bounded by `StartTime` / `EndTime` (epoch milliseconds).
- **Resource existence** is `保有中` / `已删除` (API `ResourceDeleted` = 1 / 0).
- **Compliance results** are compliant / non-compliant / not applicable /
  insufficient data. Do not infer compliance from an empty result set.

### CLI applicability (repository policy)

- **`cli_applicability: dual-path`.** Official `aliyun` supports the `config`
  product at API **2019-01-08** (25 operations). CLI is the primary path; the
  JIT Go SDK is used only for API **2020-09-07** capabilities that the CLI does
  not expose.
- **CLI coverage gap (document, do not invent commands):** account groups,
  compliance-pack CRUD (`ListCompliancePacks`, `CreateCompliancePack`),
  remediation, advanced search, and aggregate delivery channels are
  **2020-09-07 SDK/OpenAPI only**. The 2019-01-08 CLI accepts
  `--CompliancePackId` only as a filter on `ListConfigRules` and
  `StartConfigRuleEvaluation`; it cannot list or create compliance packs.
- **Deprecated CLI operations** (still callable, avoid for new work):
  `ActiveConfigRules`, `PutConfigRule`, `PutConfigurationRecorder`,
  `PutDeliveryChannel`, `PutEvaluations`, `DescribeDeliveryChannels`,
  `ListAggregateDiscoveredResources`, `GetAggregateDiscoveredResource`.
- Full command map and coverage gaps:
  [references/cli-usage.md](references/cli-usage.md).

## Product Skill Mission

> Canonical spec: [`AGENTS.md` §0.5](../AGENTS.md#05-product-skill-mission).

Each `alicloud-*-ops` skill is a **domain colleague** that delivers through
**Harness Engineering** — not a self-contained memory or learning subsystem.

| Pillar | Mission | This skill |
|--------|---------|------------|
| **Domain colleague** | Product expertise + assembled context to help humans work smarter — partner, not black box | Cloud Config runbook: pre-flight, `{{user.*}}` / `{{env.*}}` / `{{output.*}}`, delegation rules, read-only worked examples, `assets/eval_queries.json` |
| **Harnessed delivery** | Complete tasks with explainable, observable outcomes | GCL rubric + prompt templates, wrapper-first CLI ([Runtime Rules](#runtime-rules-mandatory)), diagnostic logging, wrapper traces |

**Collaboration posture (bounded autonomy):**

| Role | Behavior |
|------|----------|
| **Colleague** | Ask once, reuse variables; state the audit window and scope explicitly; never print credentials |
| **Partner** | Delegate cross-product work via Delegation Rules; share `SKILLOPT_SESSION_ID`; no duplicated peer-skill logic |
| **Subordinate** | HALT when pre-flight fails, credentials are missing, or risk exceeds the rubric; every side-effect operation requires explicit user confirmation; never bypass the wrapper without confirmed absence |

**How this skill improves over time** (two sources — do not conflate):

| Source | Owner | This skill's duty |
|--------|-------|-------------------|
| **Artifact evolution** | Skill authors, generator, `AGENTS.md` §11 self-review | Improve runbooks, rubric, troubleshooting, eval queries |
| **Runtime signals** | `gcl-runner-ops`, `skillopt-ops`, repo batch tooling | **Consume** platform feedback when provided; **do not** add memory / Reflexion / LLM-evolution sections here |

**Non-goals** (platform-owned, `AGENTS.md` §16.8): Layer 1/2 memory indexing,
Reflexion report generation, trace-retention policy, offline LLM runbook
mining as skill-owned workflows.

## Runtime Rules (MANDATORY)

> **⛔ Required for `AGENTS.md` §15.8. Missing this table breaks the
> wrapper-first static gate.** All `aliyun config` calls MUST go through the
> canonical harness wrapper.

| Area | Rule | Reference |
| --- | --- | --- |
| **CLI path** | **MANDATORY**: all `config` operations run through `./scripts/config-harness-wrapper.sh`. `./scripts/config-skillopt-wrapper.sh` is a legacy shim that `exec`s the harness wrapper and MUST NOT be preferred. Fall back to native `aliyun config` only when both wrappers are missing/broken, and record the reason. | [wrapper](scripts/config-harness-wrapper.sh), [shim](scripts/config-skillopt-wrapper.sh) |
| **CLI verification** | Run `aliyun config --help` for the operation list, then run the chosen operation with `--help` before first use. Never guess parameters. | CLI |
| **Credentials** | Read `{{env.*}}` only from the environment; never ask the user to paste secrets. Mask `ALIBABA_CLOUD_ACCESS_KEY_SECRET` as `****`. | [integration](references/integration.md) |
| **Trace** | Every wrapper run writes a trace under `.runtime/traces/` whose top level contains `invocation.entrypoint = "wrapper"` and the wrapper version. Bypass traces use `entrypoint = "direct"` and are audit failures. | [Runtime Harness guide](../docs/harness-integration-guide.md) |
| **GCL** | All write operations MUST pass GCL adversarial review before execution; `Safety = 0` → ABORT. | [Quality Gate (GCL)](#quality-gate-gcl) |

> **EXECUTION MANDATORY RULE**: every CLI step in this skill **MUST** run
> through the canonical wrapper `./scripts/config-harness-wrapper.sh`.
> The commands shown in execution flows already invoke that wrapper — keep
> that form. For ad-hoc execution, pass the operation name and parameters to
> `./scripts/config-harness-wrapper.sh`.
> `./scripts/config-skillopt-wrapper.sh` is the legacy compatibility shim; it
> `exec`s the canonical harness wrapper and exists only so older callers keep
> working.
> Use native `aliyun config ...` **only** when both wrappers are missing or
> the wrapper is broken; state the fallback reason in the task output.
> Tests may set `_SKILLOPT_SKIP_WRAPPER_CHECK=1` to exercise the raw CLI path.
> See the CLI path row above for the normative rule.

Wrapper contract (arguments are passed through unchanged):

```bash
# Canonical form: wrapper <ApiName> [CLI params...]
./scripts/config-harness-wrapper.sh ListConfigRules --PageSize 100
```

## Five Core Standards (Quality Gates)

| # | Standard | How This Skill Fulfills It |
|---|----------|---------------------------|
| 1 | **Clear Boundaries** | SHOULD / SHOULD NOT triggers with delegation to billing, RAM, ActionTrail, SAS, ECS, RDS, WAF, KMS, CMS, Resource Manager |
| 2 | **Structured I/O** | `{{env.*}}`, `{{user.*}}`, `{{output.*}}` with documented epoch-millisecond time inputs and JSON paths |
| 3 | **Explicit Actionable Steps** | Every operation: Pre-flight → Execute → Validate → Recover |
| 4 | **Complete Failure Strategies** | 23 product-specific error codes with HALT vs retry decisions |
| 5 | **Absolute Single Responsibility** | One product (Cloud Config / Config); no duplicated ECS, RDS, RAM, or audit-log flows |

### Well-Architected Framework Integration (卓越架构)

| Pillar | Skill Integration | Reference |
|--------|-------------------|-----------|
| **安全 (Security)** | Least-privilege `config:*` RAM actions; read-only default; credential masking; explicit confirmation for scope/rule changes | [well-architected-assessment.md](references/well-architected-assessment.md) |
| **稳定 (Stability)** | Recorder-scope changes are treated as planned changes (no historical backfill); bounded pagination and polling; HALT on ambiguous results | same |
| **成本 (Cost)** | Monitored resource volume and rule evaluations drive metered usage; narrow resource types and rule counts deliberately, and confirm current pricing before broad expansion | same |
| **效率 (Efficiency)** | `PageSize=100`, sequential pagination, `NextToken` for timelines, `jq` projection before context injection | same |
| **性能 (Performance)** | Avoid parallel page storms (throttling); poll evaluation state at 5s intervals, bounded to 300s; do not re-fetch unchanged pages | same |

## Trigger & Scope (Agent-Readable)

### SHOULD Use This Skill When

- User mentions **配置审计**, **Cloud Config**, **云配置审计**, or **Config**
  in a resource-audit or compliance context
- Task involves **resource inventory** across regions or accounts
  (`ListDiscoveredResources`, `DescribeDiscoveredResource`,
  `GetDiscoveredResourceCounts`, `GetDiscoveredResourceSummary`,
  `GetSupportedResourceTypes`)
- Task involves **configuration change history** or **compliance timeline**
  (`GetResourceConfigurationTimeline`, `GetResourceComplianceTimeline`)
- Task involves **compliance rules** (`ListConfigRules`, `DescribeConfigRule`),
  **compliance packs** as a filter, or **compliance statistics**
  (`DescribeCompliance`, `DescribeComplianceSummary`,
  `DescribeEvaluationResults`)
- Task involves **one-shot rule evaluation** or **enabling/disabling rules**
- User asks "what changed on this resource", "which resources are
  non-compliant", "show me the config history", or "audit resource drift"
- Task keywords: 资源清单, 配置变更, 配置时间线, 合规规则, 合规包, 合规统计,
  不合规资源, 资源合规, 配置合规, 监控范围

### SHOULD NOT Use This Skill When

- Task is **billing, invoices, or cost analysis** → delegate to
  `alicloud-billing-ops` (cost optimization advice → `alicloud-advisor-ops`)
- Task is **RAM policy / permission design only** → delegate to
  `alicloud-ram-ops`
- Task is **API operation audit / who called what** → delegate to
  `alicloud-actiontrail-ops` (ActionTrail records API calls; Cloud Config
  records resource configuration state)
- Task is **Security Center alerts, vulnerabilities, baselines, or security
  score** → delegate to `alicloud-sas-ops`
- Task is **single-resource lifecycle troubleshooting** on ECS or RDS (create,
  stop, resize, connection failure) → delegate to `alicloud-ecs-ops` /
  `alicloud-rds-ops`
- Task is **WAF rules**, **KMS key lifecycle**, **CMS metrics/alarms**, or
  **resource folder/account hierarchy** → delegate to the owning skill
- User insists on **console-only** flows with no API → state the limitation;
  do not invent undocumented HTTP steps

### Delegation Rules

| Capability | Delegate to | Reason |
|------------|-------------|--------|
| Billing, invoices, cost breakdown | `alicloud-billing-ops` | Financial data, not resource configuration |
| Cost-saving recommendations | `alicloud-advisor-ops` | Advisor owns inspection and savings analysis |
| RAM users, policies, AccessKeys | `alicloud-ram-ops` | Identity and permission model |
| API call history / event lookup | `alicloud-actiontrail-ops` | ActionTrail answers "who did what, when" |
| Host/container security posture | `alicloud-sas-ops` | Security Center owns alerts and vulnerabilities |
| ECS instance lifecycle | `alicloud-ecs-ops` | Compute operations are out of scope here |
| RDS instance lifecycle / SQL | `alicloud-rds-ops` | Database operations are out of scope here |
| WAF, KMS, CMS, Resource Manager | their `alicloud-*-ops` skills | Single responsibility |
| Account groups, compliance-pack CRUD, remediation | Go SDK / OpenAPI **2020-09-07** | No CLI coverage; do not fabricate CLI commands |

## Variable Convention (Agent-Readable)

| Placeholder | Meaning | Agent Action |
|-------------|---------|--------------|
| `{{env.ALIBABA_CLOUD_ACCESS_KEY_ID}}` | Runtime AccessKey ID | NEVER ask the user; fail if unset |
| `{{env.ALIBABA_CLOUD_ACCESS_KEY_SECRET}}` | Runtime AccessKey secret | NEVER ask; mask as `****` in all output |
| `{{env.ALIBABA_CLOUD_REGION_ID}}` | Default region | Use only when the operation requires a region |
| `{{user.region_id}}` | Target region (e.g. `cn-hangzhou`) | Ask once; reuse |
| `{{user.regions}}` | Comma-separated region list for inventory | Ask once; reuse; do not assume "all regions" |
| `{{user.resource_type}}` | Config resource type (e.g. `ACS::ECS::Instance`) | Ask once; validate with `GetSupportedResourceTypes` |
| `{{user.resource_types}}` | Comma-separated resource types | Ask once; validate each |
| `{{user.resource_id}}` | Resource ID | Ask once; reuse |
| `{{user.config_rule_id}}` | Rule ID (`cr-...`) | Ask once; reuse |
| `{{user.config_rule_ids}}` | Comma-separated rule IDs, **≤ 20 per call** | Ask once; reject oversized batches |
| `{{user.compliance_pack_id}}` | Compliance pack ID | Ask once; listing/creating packs is SDK-only |
| `{{user.compliance_type}}` | `COMPLIANT` / `NON_COMPLIANT` / `NOT_APPLICABLE` / `INSUFFICIENT_DATA` | Ask once; verify the enum with `--help` |
| `{{user.page_size}}` | Page size, 1–100 | Default 100; clamp |
| `{{user.start_time}}` | Window start, **epoch milliseconds** | Ask once; convert ISO input explicitly |
| `{{user.end_time}}` | Window end, **epoch milliseconds** | Ask once; default now |
| `{{user.group_by_key}}` | Grouping dimension for counts (`ResourceType` or `Region`) | Ask once; reuse |
| `{{output.request_id}}` | Response `RequestId` | Parse `$.RequestId`; include in failure reports |
| `{{output.config_rule_id}}` | Rule ID from a list/detail response | Parse `$.ConfigRule.ConfigRuleId` or `$.ConfigRules.ConfigRuleList[].ConfigRuleId` |
| `{{output.total_count}}` | List total | Parse `$.DiscoveredResourceProfiles.TotalCount` or `$.ConfigRules.TotalCount` |
| `{{output.next_token}}` | Timeline continuation token | Parse `$.ResourceConfigurationTimeline.NextToken`; never reuse across resources |

> **Credential hygiene (MANDATORY):** see
> [credential-masking.md](../alicloud-skill-generator/references/credential-masking.md).
> Never echo `ALIBABA_CLOUD_ACCESS_KEY_SECRET`; verification checks existence
> only (`test -n "$ALIBABA_CLOUD_ACCESS_KEY_SECRET"`).

> **GCL orchestrator placeholders:** `{{user.request}}`, `{{output.rubric}}`,
> `{{output.skill_skill_md}}`, `{{output.critic_feedback}}`,
> `{{output.previous_trace}}`, `{{output.generator_output}}`, and
> `{{output.trace}}` are injected by the GCL orchestrator, not by the user or the
> API. Their contracts are declared in
> [prompt-templates.md](references/prompt-templates.md).

## API and Response Conventions (Agent-Readable)

- **Canonical API:** Config **2019-01-08**, RPC style. API **2020-09-07** is
  SDK/OpenAPI only for this skill.
- **RAM action prefix:** `config:*` (for example
  `config:ListDiscoveredResources`). Scope read-only actions for audit agents.
- **Pagination:** list operations use `PageNumber` + `PageSize` (1–100);
  timeline operations use `Limit` (1–100) + `NextToken`. `PageNumber` starts
  at 1.
- **Time inputs:** `StartTime` / `EndTime` are epoch-millisecond timestamps
  (`Long`). Convert ISO-8601 input before calling; do not pass date strings.
- **Resource deletion:** `ResourceDeleted=1` means retained (default),
  `0` means deleted. Query both when the question is "what existed".
- **Deprecated parameters:** `MemberId` and `MultiAccount` are scheduled to go
  offline; account-group APIs (2020-09-07, SDK-only) replace them. Do not use
  them in new flows.
- **Do not infer success from exit code alone.** Validate the stated invariant
  (count, state, absent ID) before reporting completion.
- **Container names:** the response containers below are verified against the
  2019-01-08 API reference. Confirm against a live `--output json` response
  before hard-coding a new path; do not guess beyond the documented ones.

### Centralized JSON Paths

Declared once here; every flow and reference reuses these paths.

```text
# List/inventory
$.RequestId                                          # every response
$.DiscoveredResourceProfiles.TotalCount             # total discovered resources
$.DiscoveredResourceProfiles.PageNumber             # pagination echo
$.DiscoveredResourceProfiles.PageSize
$.DiscoveredResourceProfiles.DiscoveredResourceProfileList[]  # resource entries
  .AccountId .Region .ResourceId .ResourceName
  .ResourceType .ResourceStatus .ResourceCreationTime
  .ResourceDeleted .Tags
$.ResourceTypes[]                                    # GetSupportedResourceTypes

# Single resource / timeline
$.DiscoveredResourceDetail.ResourceId .ResourceType .Region  # single resource
$.DiscoveredResourceDetail.Configuration .Tags .ResourceStatus .ResourceDeleted
$.ResourceConfigurationTimeline.ConfigurationList[]  # config timeline entries
  .CaptureTime .ConfigurationDiff .ResourceEventType
$.ResourceConfigurationTimeline.NextToken            # continuation token
$.ResourceConfigurationTimeline.TotalCount           # total changes in window

# Rules / compliance
$.ConfigRules.TotalCount
$.ConfigRules.ConfigRuleList[]                       # .ConfigRuleId .ConfigRuleState .RiskLevel
$.ConfigRule                                         # rule detail object
$.ComplianceSummary                                  # account compliance rollup
$.GroupedResourceCounts.GroupedResourceCountList[]   # counts by group
$.ComplianceResult.Compliances[]                     # DescribeCompliance counts
$.ComplianceResult.TotalCount
$.EvaluationResults.EvaluationResultList[]           # DescribeEvaluationResults entries
$.EvaluationResults.TotalCount
```

### Response Field Table

| Operation | JSON Path | Type | Description |
|-----------|-----------|------|-------------|
| `ListDiscoveredResources` | `$.DiscoveredResourceProfiles.DiscoveredResourceProfileList[]` | array | Resource entries |
| `ListDiscoveredResources` | `$.DiscoveredResourceProfiles.TotalCount` | integer | Total matching resources |
| `DescribeDiscoveredResource` | `$.DiscoveredResourceDetail.Configuration` | string | Captured configuration document |
| `DescribeDiscoveredResource` | `$.DiscoveredResourceDetail.ResourceDeleted` | integer | `1` retained, `0` deleted |
| `GetResourceConfigurationTimeline` | `$.ResourceConfigurationTimeline.ConfigurationList[]` | array | Configuration change entries |
| `GetResourceConfigurationTimeline` | `$.ResourceConfigurationTimeline.NextToken` | string | Continuation token |
| `DescribeConfigurationRecorder` | `$.ConfigurationRecorder.ConfigurationRecorderStatus` | string | Recorder status (e.g. `REGISTERED`) |
| `DescribeConfigurationRecorder` | `$.ConfigurationRecorder.ResourceTypes[]` | array | Monitored resource types |
| `GetSupportedResourceTypes` | `$.ResourceTypes[]` | array | Supported resource types |
| `GetDiscoveredResourceCounts` | `$.GroupedResourceCounts.GroupedResourceCountList[]` | array | Counts per group |
| `ListConfigRules` | `$.ConfigRules.ConfigRuleList[]` | array | Rule summaries |
| `ListConfigRules` | `$.ConfigRules.TotalCount` | integer | Total rules |
| `DescribeConfigRule` | `$.ConfigRule` | object | Rule detail |
| `DescribeComplianceSummary` | `$.ComplianceSummary` | object | Compliant / non-compliant rollup |
| `DescribeCompliance` | `$.ComplianceResult.Compliances[]` | array | Compliance counts per `ComplianceType` |
| `DescribeCompliance` | `$.ComplianceResult.TotalCount` | integer | Total evaluated resources |
| `DescribeEvaluationResults` | `$.EvaluationResults.EvaluationResultList[]` | array | Evaluation result entries |
| `DescribeEvaluationResults` | `$.EvaluationResults.TotalCount` | integer | Total evaluation results |

### Expected State Transitions

| Operation | Initial State | Target State | Poll Interval | Max Wait |
|-----------|---------------|--------------|---------------|----------|
| `StartConfigRuleEvaluation` | `ACTIVE` | evaluation result present; state returns to `ACTIVE` | 5s | 300s |
| `StopConfigRules` | `ACTIVE` | `INACTIVE` | 5s | 60s |
| `ActiveConfigRules` (deprecated) | `INACTIVE` | `ACTIVE` | 5s | 60s |
| `DeleteConfigRules` | any | `ConfigRuleNotExists` on describe | 5s | 60s |
| `StartConfigurationRecorder` | recorder not configured, or existing scope | requested resource types reflected | 5s | 120s |

## Quick Start

### What This Skill Does

Inventory Alibaba Cloud resources across regions, read their configuration
change history, inspect compliance rules and statistics, and — only with
explicit confirmation — trigger a rule evaluation or change rule state.

### Prerequisites

- [ ] `aliyun` CLI 3.x installed and `./scripts/config-harness-wrapper.sh` executable
- [ ] `ALIBABA_CLOUD_ACCESS_KEY_ID` and `ALIBABA_CLOUD_ACCESS_KEY_SECRET` set
- [ ] `ALIBABA_CLOUD_REGION_ID` set (or an explicit `{{user.region_id}}`)
- [ ] Cloud Config recorder enabled for the target account

### Verify Setup

```bash
# The wrapper passes the API name through to the CLI.
./scripts/config-harness-wrapper.sh GetSupportedResourceTypes \
  | jq '.ResourceTypes | length'

# Read-only: confirms recorder status and current monitoring scope.
./scripts/config-harness-wrapper.sh DescribeConfigurationRecorder
```

### Your First Command

```bash
# Read-only inventory, first page.
./scripts/config-harness-wrapper.sh ListDiscoveredResources \
  --PageNumber 1 \
  --PageSize 100 \
  --ResourceTypes "ACS::ECS::Instance" \
  --Regions "cn-hangzhou"
```

### Worked Examples (Read-Only)

```bash
# 1. Compliance rollup for the account.
./scripts/config-harness-wrapper.sh DescribeComplianceSummary

# 2. Non-compliant evaluation results for one rule, first page.
./scripts/config-harness-wrapper.sh DescribeEvaluationResults \
  --ConfigRuleId cr-xxxxxxxx \
  --ComplianceType NON_COMPLIANT \
  --PageNumber 1 \
  --PageSize 100

# 3. Last 30 days of configuration changes for one resource.
START_MS=$(( $(date -u +%s) * 1000 - 2592000000 ))
END_MS=$(( $(date -u +%s) * 1000 ))
./scripts/config-harness-wrapper.sh GetResourceConfigurationTimeline \
  --Region cn-hangzhou \
  --ResourceId i-bp1example \
  --ResourceType ACS::ECS::Instance \
  --StartTime "$START_MS" \
  --EndTime "$END_MS" \
  --Limit 100
```

> Worked examples are deliberately read-only. Side-effect operations are
> documented only in [Execution Flows](#execution-flows-agent-readable) with
> their confirmation gates.

## Capabilities at a Glance

| Operation | Description | Complexity | Risk Level |
|-----------|-------------|------------|------------|
| `GetSupportedResourceTypes` | List supported resource types | Low | None |
| `ListDiscoveredResources` | Paginated cross-region inventory | Low | None |
| `DescribeDiscoveredResource` | Single resource configuration detail | Low | None |
| `GetDiscoveredResourceCounts` | Counts grouped by dimension | Low | None |
| `GetDiscoveredResourceSummary` | Inventory overview | Low | None |
| `DescribeConfigurationRecorder` | Current monitoring scope | Low | None |
| `GetResourceConfigurationTimeline` | Configuration change history | Low | None |
| `GetResourceComplianceTimeline` | Compliance evaluation history | Low | None |
| `ListConfigRules` | Rule list, filterable by state/risk/pack | Low | None |
| `DescribeConfigRule` | Rule detail | Low | None |
| `DescribeEvaluationResults` | Evaluation result list | Low | None |
| `DescribeCompliance` | Compliance result statistics | Low | None |
| `DescribeComplianceSummary` | Account compliance rollup | Low | None |
| `StartConfigRuleEvaluation` | One-shot rule/pack evaluation | Medium | **Medium** — writes results |
| `StartConfigurationRecorder` | Set monitoring scope | Medium | **High** — changes what is audited |
| `StopConfigRules` | Disable rules | Low | **High** — compliance gap |
| `ActiveConfigRules` (deprecated) | Enable rules | Low | **High** — changes monitoring |
| `DeleteConfigRules` | Delete rules and their history | Low | **High** — irreversible |
| `PutConfigRule` / `PutConfigurationRecorder` / `PutDeliveryChannel` / `PutEvaluations` (deprecated) | Legacy write operations | Medium | **High** — configuration mutation |

### Safety Gate (MANDATORY)

Every side-effect operation must pass this gate **before** the CLI call. The
agent states the impact, obtains explicit confirmation in the current session,
and records the user's confirmation in the task trace.

| Operation | Impact | Confirmation requirement | Reversibility |
|-----------|--------|--------------------------|---------------|
| `StartConfigRuleEvaluation` | Invokes the rule (managed or FC custom); writes evaluation results. No resource mutation. | Show rule/pack ID, name, scope, risk level, and that an evaluation will run; require an explicit "yes". | Re-runnable; ignored results restorable with `--RevertEvaluation true`. |
| `StartConfigurationRecorder` | Replaces the monitored resource-type scope. Only future changes are recorded; no backfill. | Show current vs requested resource types and the historical gap; require explicit confirmation. | Re-run with the previous list restores scope; the historical gap is permanent. |
| `StopConfigRules` | Disables rules; no new compliance evaluation for those rules. | Enumerate rule IDs, names, and current states; require explicit confirmation. | Yes — `ActiveConfigRules` (deprecated). |
| `ActiveConfigRules` (deprecated) | Enables rules; evaluation resumes. | Enumerate rule IDs and states; require explicit confirmation. | Yes — `StopConfigRules`. |
| `DeleteConfigRules` | Deletes the rules; their evaluation history is no longer queryable. Compliance coverage is lost. | **Double confirmation**: (1) enumerate IDs/names and get "confirm"; (2) require the user to type `DELETE <rule-id>`. Run GCL; `Safety = 0` → ABORT. | **No** — irreversible. |
| `PutConfigRule` (deprecated) | Creates or modifies a rule definition; changes compliance posture. | Show the full rule diff; require explicit confirmation; run GCL. | Yes, if the previous definition was captured first. |
| `PutConfigurationRecorder` (deprecated) | Changes monitoring scope. | Show scope diff; require explicit confirmation. | Scope yes; historical gap permanent. |
| `PutDeliveryChannel` (deprecated) | Replaces the SLS/OSS/MNS delivery target; may interrupt audit export. | Show the old and new target ARNs; require explicit confirmation. | Yes, by restoring the previous channel configuration. |
| `PutEvaluations` (deprecated) | Submits custom-rule evaluation results; can corrupt compliance state. | Show the submitted results; require explicit confirmation; run GCL. | Re-submit correct results; the wrong snapshot remains in history. |

## Execution Flows (Agent-Readable)

Every operation follows **Pre-flight → Execute → Validate → Recover**. Never
skip validation. Commands are shown as CLI payloads; prefix each with
`./scripts/config-harness-wrapper.sh` per Runtime Rules.

### Operation 1: Paginated Resource Inventory

#### Pre-flight Checks

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Wrapper | `test -x ./scripts/config-harness-wrapper.sh` | Exit 0 | HALT; restore wrapper |
| Credentials | `test -n "$ALIBABA_CLOUD_ACCESS_KEY_ID"` and secret set | Non-empty | HALT; user configures env |
| Recorder enabled | `DescribeConfigurationRecorder` | `$.ConfigurationRecorder` is present | If empty, run Operation 5 (`StartConfigurationRecorder`) with confirmation |
| Resource type | `GetSupportedResourceTypes` | Requested type is present | Correct the spelling; do not guess |
| Page size | User input | 1–100 (default 100) | Clamp and notify |
| Region scope | User input | Explicit region list | Ask once; do not silently use "all" |

#### CLI Execution

```bash
page=1
fetched=0
total=0
while :; do
  page_json=$(./scripts/config-harness-wrapper.sh ListDiscoveredResources \
    --PageNumber "$page" \
    --PageSize 100 \
    --ResourceTypes "ACS::ECS::Instance" \
    --Regions "cn-hangzhou,cn-shanghai")
  echo "$page_json" | jq -c \
    '.DiscoveredResourceProfiles.DiscoveredResourceProfileList[] | {ResourceId, ResourceType, Region, ResourceStatus, ResourceDeleted}'
  count=$(echo "$page_json" | jq '.DiscoveredResourceProfiles.DiscoveredResourceProfileList | length')
  total=$(echo "$page_json" | jq '.DiscoveredResourceProfiles.TotalCount')
  fetched=$((fetched + count))
  [ "$count" -eq 0 ] && break
  [ "$fetched" -ge "$total" ] && break
  page=$((page + 1))
done
echo "fetched=$fetched total=$total" >&2
```

To include deleted resources, repeat with `--ResourceDeleted 0`; the default
(1) returns retained resources only.

#### Validation

- `TotalCount` is stable across pages; accumulated count reaches it.
- Stop on an empty page even if `fetched < total`; report the shortfall.
- Every row has `ResourceId`, `ResourceType`, `Region`; `ResourceDeleted` is
  `0` or `1`.
- The region list in the output is a subset of the requested regions.
- Do not claim "no resources" until at least one page returned successfully.

#### Failure Recovery

| Error | Action |
|-------|--------|
| `NoPermission` | HALT; grant `config:ListDiscoveredResources` and `config:GetSupportedResourceTypes` |
| `Invalid.ResourceTypes.Value` | HALT; verify the resource-type spelling and `PageSize` ≤ 100 |
| `Throttling` | Backoff 1s / 2s / 4s; reduce parallelism, not page size |
| `ServiceUnavailable` | Retry up to 3 times, then HALT with `RequestId` |
| Empty recorder | Do not silently start recording; run Operation 5 with confirmation |

### Operation 2: Resource Detail + Configuration Timeline

#### Pre-flight Checks

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Resource identity | From Operation 1 or user | `ResourceId` + `ResourceType` (+ `Region`) | Ask once; do not guess |
| Time window | User input converted to epoch ms | `StartTime < EndTime`; default last 30 days | HALT; fix conversion |
| Page size | User input | `Limit` 1–100 | Clamp |
| Region | User input | Required for timeline | Ask once |

#### CLI Execution

```bash
# Current (or last known) configuration detail.
./scripts/config-harness-wrapper.sh DescribeDiscoveredResource \
  --ResourceId i-bp1example \
  --ResourceType ACS::ECS::Instance \
  --Region cn-hangzhou

# Timeline, following NextToken until exhausted.
START_MS=$(( $(date -u +%s) * 1000 - 2592000000 ))
END_MS=$(( $(date -u +%s) * 1000 ))
token=""
while :; do
  if [ -z "$token" ]; then
    resp=$(./scripts/config-harness-wrapper.sh GetResourceConfigurationTimeline \
      --Region cn-hangzhou \
      --ResourceId i-bp1example \
      --ResourceType ACS::ECS::Instance \
      --StartTime "$START_MS" \
      --EndTime "$END_MS" \
      --Limit 100)
  else
    resp=$(./scripts/config-harness-wrapper.sh GetResourceConfigurationTimeline \
      --Region cn-hangzhou \
      --ResourceId i-bp1example \
      --ResourceType ACS::ECS::Instance \
      --StartTime "$START_MS" \
      --EndTime "$END_MS" \
      --Limit 100 \
      --NextToken "$token")
  fi
  echo "$resp" | jq -c \
    '.ResourceConfigurationTimeline.ConfigurationList[] | {CaptureTime, ConfigurationDiff, ResourceEventType}'
  token=$(echo "$resp" | jq -r '.ResourceConfigurationTimeline.NextToken // empty')
  [ -z "$token" ] && break
done
```

#### Validation

- `CaptureTime` is non-decreasing; entries fall inside the requested window.
- `NextToken` changes on every page and eventually becomes empty.
- A deleted resource (`ResourceDeleted=0`) may still return historical
  timeline entries; do not treat that as a live resource.
- An empty `Configuration` is not proof of "no change" — check `ConfigurationDiff`.
- The 10-minute recording window means rapid change/revert cycles may be absent;
  state this limitation when the user expects every mutation.

#### Failure Recovery

| Error | Action |
|-------|--------|
| `NoPermission` | HALT; grant `config:DescribeDiscoveredResource` / `config:GetResourceConfigurationTimeline` |
| `Invalid.region.Value` | HALT; confirm `--Region`, and that `StartTime`/`EndTime` are epoch milliseconds |
| `ServiceUnavailable` | Retry with backoff; preserve `NextToken` only for the same resource/window |
| Repeated `NextToken` | HALT; report possible pagination loop with `RequestId` |

### Operation 3: Rule List/Detail + Compliance Summary

#### Pre-flight Checks

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Rule ID (optional) | User input or `ListConfigRules` | `cr-...` | Ask once |
| Compliance filter (optional) | User input | Accepted `ComplianceType` value | Verify enum with `--help` |
| Page size | User input | 1–100 | Clamp |
| API version | Product context | Compliance-pack **listing** is 2020-09-07 SDK only | Do not call a non-existent CLI op |

#### CLI Execution

```bash
# Rule inventory (optionally filter by state, risk, or compliance pack).
./scripts/config-harness-wrapper.sh ListConfigRules \
  --PageSize 100 \
  --ConfigRuleState ACTIVE

# Rule detail.
./scripts/config-harness-wrapper.sh DescribeConfigRule \
  --ConfigRuleId cr-xxxxxxxx

# Compliance counts for the account, and for one resource.
./scripts/config-harness-wrapper.sh DescribeCompliance \
  --ComplianceType NON_COMPLIANT

./scripts/config-harness-wrapper.sh DescribeCompliance \
  --ResourceType ACS::ECS::Instance \
  --ResourceId i-bp1example \
  --ComplianceType NON_COMPLIANT

./scripts/config-harness-wrapper.sh DescribeComplianceSummary

# Evaluation results (paginated).
./scripts/config-harness-wrapper.sh DescribeEvaluationResults \
  --ConfigRuleId cr-xxxxxxxx \
  --ComplianceType NON_COMPLIANT \
  --PageNumber 1 \
  --PageSize 100
```

> **Compliance packs:** `ListCompliancePacks` and `CreateCompliancePack` are
> **2020-09-07 SDK/OpenAPI only** — there is no `aliyun config` command for
> them. The CLI accepts `--CompliancePackId` on `ListConfigRules` and
> `StartConfigRuleEvaluation` when the ID is already known.

#### Validation

- `ConfigRuleState` is one of `ACTIVE`, `EVALUATING`, `INACTIVE`.
- Rule IDs are unique; `TotalCount` matches the accumulated rows.
- `Compliances[]` buckets add up to at most `TotalCount`; an empty
  `Compliances` array means "no result", not "compliant".
- An `EVALUATING` rule means results are in flight; do not report a final
  verdict until it returns to `ACTIVE`.

#### Failure Recovery

| Error | Action |
|-------|--------|
| `ConfigRuleNotExists` | Refresh `ListConfigRules`; HALT if the ID is still absent |
| `NoPermission` | HALT; grant `config:ListConfigRules`, `config:DescribeConfigRule`, `config:DescribeCompliance*` |
| `Invalid.ConfigRuleId.Value` | HALT; re-check the rule ID, the `ComplianceType` enum, and page bounds |
| `Throttling` | Backoff; do not fan out rule-detail calls in parallel |

### Operation 4: One-Shot Rule Evaluation (Side Effect)

#### Pre-flight Checks

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Target | User input | Exactly one of `--ConfigRuleId` or `--CompliancePackId` | HALT; the API requires one, not both |
| Rule state | `DescribeConfigRule` | `ACTIVE` (not already `EVALUATING`) | Wait or HALT; never start a duplicate evaluation |
| Impact disclosure | Agent | Rule name, scope, risk, and "this writes evaluation results" stated | Do not proceed |
| Confirmation | User | Explicit "yes" in this session | ABORT |
| GCL | Rubric | Pass (Safety > 0) | ABORT |

#### CLI Execution

```bash
# Requires explicit user confirmation BEFORE this call.
./scripts/config-harness-wrapper.sh StartConfigRuleEvaluation \
  --ConfigRuleId cr-xxxxxxxx
```

#### Validation

```bash
# Bounded poll: 5s interval, 300s maximum.
for i in $(seq 1 60); do
  state=$(./scripts/config-harness-wrapper.sh DescribeConfigRule \
    --ConfigRuleId cr-xxxxxxxx | jq -r '.ConfigRule.ConfigRuleState')
  [ "$state" = "ACTIVE" ] && break
  sleep 5
done
```

- If the rule was already `ACTIVE` before the call, do not treat that as
  completion; confirm fresh results via `DescribeEvaluationResults` or the
  evaluation timestamp.
- Report "evaluation in progress" rather than "compliant/non-compliant" when
  no new result is observable.
- A write call that returns `ProcessIsRunning` is **not** a success.

#### Failure Recovery

| Error | Action |
|-------|--------|
| `ConfigRuleNotExists` | Rule ID not found; re-list before retrying |
| `ProcessIsRunning` | Wait for the current evaluation; do not retry in parallel |
| `ConfigRuleStatusNotActive` | Rule is not active; enable it via Operation 5 with confirmation, then retry |
| `ConfigRuleStatusNotInActive` | Wrong lifecycle state for this operation; HALT and re-read the rule |
| `NoPermission` | HALT; grant `config:StartConfigRuleEvaluation` |
| `ServiceUnavailable` | Retry once after backoff; if still failing, report in-progress |

### Operation 5: Enable / Disable Rules (Side Effect)

#### Pre-flight Checks

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Rule IDs | User input | ≤ 20 IDs, comma-separated | Split into batches; never invent IDs |
| Current states | `DescribeConfigRule` per ID | Known before change | HALT if any ID is unknown |
| Impact disclosure | Agent | Monitoring gap (stop) or resumed evaluation (enable) stated | Do not proceed |
| Confirmation | User | Explicit "yes" for the exact ID list | ABORT |
| GCL | Rubric | Pass (Safety > 0) | ABORT |

#### CLI Execution

```bash
# Disable rules. Requires confirmation.
./scripts/config-harness-wrapper.sh StopConfigRules \
  --ConfigRuleIds "cr-xxxx,cr-yyyy"

# Enable rules. Requires confirmation.
# NOTE: ActiveConfigRules is deprecated, but it is the only CLI operation
# that enables rules; prefer the 2019-01-08 SDK for new automation.
./scripts/config-harness-wrapper.sh ActiveConfigRules \
  --ConfigRuleIds "cr-xxxx,cr-yyyy"
```

#### Validation

- Re-read each ID with `DescribeConfigRule`; stop → `INACTIVE`, enable →
  `ACTIVE`.
- Batch calls may partially succeed; report per-ID state, never a single
  "done".
- The request accepts at most 20 IDs (`Invalid.ConfigRuleIds.SizeExceed`).

#### Failure Recovery

| Error | Action |
|-------|--------|
| `ConfigRuleStatusNotActive` | The stop target is not active; re-read state and report no-op |
| `ConfigRuleStatusNotInActive` | The enable target is not inactive; re-read state and report no-op |
| `Invalid.ConfigRuleIds.SizeExceed` | Split into batches of ≤ 20 |
| `NoPermission` | HALT; grant `config:StopConfigRules` / `config:ActiveConfigRules` |
| Partial batch failure | Re-list every ID; report changed / unchanged / missing explicitly |

### Operation 6: Delete Rules (Destructive)

#### Pre-flight Checks

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Rule IDs | User input + `DescribeConfigRule` | Exact, existing IDs; ≤ 20 | HALT; never infer IDs |
| Rule state | `DescribeConfigRule` | Prefer `INACTIVE`; active rules are high risk | Stop first (Operation 5) or require explicit risk acceptance |
| Compliance-pack membership | 2020-09-07 SDK/OpenAPI check | Rule is not required by a pack | HALT; removing a pack-managed rule is a governance change |
| History impact | Agent | "Evaluation history is deleted with the rule" stated | Do not proceed |
| First confirmation | User | Enumerated IDs/names acknowledged | ABORT |
| Second confirmation | User | User types `DELETE <rule-id>` for each batch | ABORT |
| GCL | Rubric | Pass; `Safety = 0` → ABORT | ABORT |

#### CLI Execution

```bash
# DESTRUCTIVE — double confirmation and GCL are mandatory before this line.
./scripts/config-harness-wrapper.sh DeleteConfigRules \
  --ConfigRuleIds "cr-xxxx,cr-yyyy"
```

#### Validation

- `DescribeConfigRule` for each ID returns `ConfigRuleNotExists`.
- `ListConfigRules` no longer contains any deleted ID.
- A batch may partially succeed; report each ID as deleted or still present.
- Never report completion from the delete response alone.

#### Failure Recovery

| Error | Action |
|-------|--------|
| `ConfigRuleNotExists` | Already absent; report idempotent success for that ID |
| `ConfigRuleCanNotDelete` | HALT; rule state or compliance-pack membership blocks deletion — do not force it |
| `Invalid.ConfigRuleIds.SizeExceed` | Split into batches of ≤ 20 |
| `NoPermission` | HALT; grant `config:DeleteConfigRules` |
| Partial batch | Re-list all IDs and report the exact remaining set; do not retry blindly |
| `ServiceUnavailable` | Re-list before retrying; the previous attempt may have applied |

## Failure Recovery Reference

All codes below are documented Config API error codes. `RequestId` is included
in every failure report; credentials never are.

| Error Code | Meaning | Retryable | Agent Action |
|------------|---------|-----------|--------------|
| `NoPermission` | RAM action denied | No | HALT; grant the minimal `config:*` action |
| `MemberNotBelongToMaster` | Member does not belong to your organization | No | HALT; verify account-group/RD membership (2020-09-07) |
| `AccountNotExisted` | Target account does not exist | No | HALT; verify account/member ID |
| `ServiceUnavailable` | Temporary service outage | Yes (3) | Backoff 1s / 2s / 4s, then HALT |
| `ConfigRuleNotExists` | Rule ID not found | No | Refresh `ListConfigRules`; HALT if absent |
| `ConfigRuleExists` | Rule name conflict | No | Reuse the existing rule or choose a new name |
| `ExceedMaxRuleCount` | Rule quota exceeded (200/account) | No | HALT; remove unused rules via Operation 6 or request quota |
| `DeliveryChannelNotExists` | No delivery channel configured | No | HALT; configure SLS/OSS/MNS target first (deprecated write ops) |
| `DeliveryChannelOssUnreachable` | OSS target unreachable | No | HALT; verify bucket, ARN, and role permissions |
| `DeliveryChannelSlsUnreachable` | SLS target unreachable | No | HALT; verify project/logstore and permissions |
| `DeliveryChannelMnsUnreachable` | MNS target unreachable | No | HALT; verify queue/topic and permissions |
| `Invalid.DeliveryChannelTargetArn.Format` | Malformed target ARN | No | HALT; fix the ARN format |
| `ProcessIsRunning` | An evaluation is already running | Yes (after completion) | Wait; never start a parallel evaluation |
| `RDMemberNoPermission` | Member account lacks permission | No | HALT; fix member-account RAM |
| `CloudConfigServiceRoleNotExisted` | Service-linked role missing | No | HALT; create the Cloud Config service role (console/SDK) |
| `ConfigRuleStatusNotActive` | Rule is not active | No | Re-read state; enable with confirmation if appropriate |
| `ConfigRuleStatusNotInActive` | Rule is not inactive | No | Re-read state; do not force the transition |
| `Invalid.ConfigRuleIds.SizeExceed` | More than 20 rule IDs | No | Split the batch to ≤ 20 |
| `DryRunOperation` | Request validated with `DryRun`; nothing executed. The 2019-01-08 CLI has no `--DryRun` flag | No | If an SDK call set `DryRun`, re-issue without it after confirmation; otherwise HALT and report `RequestId` |
| `IdempotentParameterMismatch` | Same token, different parameters | No | Reuse the original parameters or a new token |
| `IdempotentResultPending` | Idempotent result not ready | Yes | Poll; do not change parameters |
| `IdempotentRequestInProgress` | Duplicate request in flight | Yes | Wait for the original request |
| `CreateSLRFail` | Service-linked role creation failed | No | HALT; create the role manually, then retry |

### HALT vs Retry

| Condition | Decision |
|-----------|----------|
| Permission, parameter, quota, state, or governance errors | **HALT** |
| `Throttling` / 5xx / transient network | **Retry** with bounded exponential backoff |
| Ambiguous write outcome (timeout after a write) | **Re-read state first**; retry only if the state proves the write did not apply |
| GCL `Safety = 0` | **ABORT** visibly; never downgrade silently |

## Reference Directory

| File | Purpose |
|------|---------|
| [core-concepts.md](references/core-concepts.md) | Product model, monitoring scope, 10-minute window, retention, quotas, dependencies |
| [api-sdk-usage.md](references/api-sdk-usage.md) | Operation map, parameters, response fields, pagination, 2020-09-07 SDK-only features |
| [cli-usage.md](references/cli-usage.md) | `aliyun config` command map, parameter formats, deprecated ops, coverage gaps |
| [troubleshooting.md](references/troubleshooting.md) | Error-code diagnostics, RAM actions, HALT/retry matrix |
| [integration.md](references/integration.md) | Wrapper chain, credentials, JIT Go SDK, output capture |
| [monitoring.md](references/monitoring.md) | Delivery channels (SLS/OSS/MNS), non-compliance events, observability boundaries |
| [well-architected-assessment.md](references/well-architected-assessment.md) | Five-pillar assessment for Cloud Config |
| [prompt-examples.md](references/prompt-examples.md) | Copy-paste natural-language prompts (read-only first) |
| [rubric.md](references/rubric.md) | GCL Critic scoring dimensions (`rubric_version: 1.0.0`) |
| [prompt-templates.md](references/prompt-templates.md) | GCL Generator / Critic prompt templates |
| [eval_queries.json](assets/eval_queries.json) | Trigger-boundary evaluation queries |
| [example-config.yaml](assets/example-config.yaml) | Variable and delivery-channel examples with YAML anchors |

## Operational Best Practices

- **Read-only first.** Inventory, detail, timeline, and compliance reads carry
  no risk; exhaust them before proposing any write.
- **State the audit window.** "All time" is not a valid default; timelines
  default to 30 days and must be widened explicitly.
- **Treat monitoring scope as a change.** `StartConfigurationRecorder` is not
  a read; changes are not backfilled, so widening scope today does not explain
  last month.
- **Respect the 10-minute window.** Do not promise per-mutation forensics from
  Cloud Config; pair with ActionTrail when the question is "who changed this".
- **Paginate sequentially.** `PageSize=100`, one page at a time; parallel page
  storms trigger `Throttling`.
- **Use `NextToken` only within one resource/window.** Never reuse a token
  across resources or time ranges.
- **Keep rule batches ≤ 20.** This is an API limit, not a preference.
- **Least privilege.** Read-only audits need `config:List*` / `config:Describe*`
  / `config:Get*`; write actions are granted only for the confirmed operation.
- **Mask credentials everywhere.** Logs, errors, and traces must never contain
  the AccessKey secret.
- **Correlate, do not duplicate.** Delegate identity to RAM, API call history
  to ActionTrail, and host security to SAS.

## Token Efficiency Guidelines (P0 — 强制)

### TE-1: API Query > Static Tables

Do not hard-code a resource-type catalog. Query it:

```bash
./scripts/config-harness-wrapper.sh GetSupportedResourceTypes \
  | jq -r '[.ResourceTypes[] | (fromjson? // .)] | flatten[]' | sort
```

The list changes as new services onboard; a static table would drift.

### TE-2: No docstrings in code

Generated Go SDK helpers use inline comments only.

### TE-3: Compact error tables

One code per row, three columns hard limit; full diagnostics live in
[troubleshooting.md](references/troubleshooting.md).

### TE-4: Centralized JSON paths

All paths are declared once in
[Centralized JSON Paths](#centralized-json-paths); flows and references reuse
them instead of repeating containers.

### TE-5: YAML anchors in example-config.yaml

`dev` / `prod` anchors eliminate repeated region and delivery fields; see
[example-config.yaml](assets/example-config.yaml).

### TE-6: Eliminate cross-file duplicate flows

`SKILL.md` owns the end-to-end flow. Reference files add parameters, field
details, and recovery depth — they do not re-document the same flow.

## Quality Gate (GCL)

This skill participates in the Generator-Critic-Loop defined in
[`AGENTS.md` §12](../docs/gcl-spec.md#generator-critic-loop-gcl--implementation-spec).
Every **write** operation runs through GCL before its result is returned to the
user; read-only operations are exempt.

| Aspect | Setting |
|--------|---------|
| **Classification** | **`required`** (`Required? = Yes`) — the skill exposes `DeleteConfigRules`, `StopConfigRules`, and `StartConfigurationRecorder` |
| **`max_iter`** | 2 |
| **Most-scrutinized ops** | `DeleteConfigRules` (irreversible + history loss), `StopConfigRules` (compliance gap), `StartConfigurationRecorder` (audit-scope change, no backfill) |
| **Rubric** | [references/rubric.md](references/rubric.md) |
| **Prompt templates** | [references/prompt-templates.md](references/prompt-templates.md) |
| **`rubric_version`** | `1.0.0` |
| **Termination** | `max_iter` reached → return best-so-far plus unresolved rubric items |
| **Hard stop** | `Safety = 0` → ABORT visibly, full trace persisted |

GCL rules for this skill:

- The Critic is independent, read-only, and scores only against the rubric.
- `DeleteConfigRules` additionally requires the double confirmation from
  [Safety Gate](#safety-gate-mandatory); GCL never substitutes for user consent.
- The Critic must verify that no destructive operation appears in worked
  examples and that every write flow states its confirmation requirement.
- Traces are persisted under `.runtime/traces/` with credentials sanitized.

## Changelog

| Version | Date | Changes |
|---------|------|---------|
| 1.0.0 | 2026-12-09 | Initial release: Cloud Config 2019-01-08 CLI runbook, 25 exposed operations, six execution flows, wrapper-first rules, Safety Gate, GCL (`required`, `max_iter=2`), 2020-09-07 SDK-only coverage notes |

## See Also — Meta-Skill Rules

This skill is subject to cross-cutting rules defined by the
[alicloud-skill-generator](../alicloud-skill-generator/SKILL.md) meta-skill.

- **[Code Snippets Rule](../alicloud-skill-generator/templates/code-snippets.md)** —
  **DOES NOT APPLY**: this skill is `dual-path`; `aliyun config` covers the
  2019-01-08 operations, and SDK-only 2020-09-07 usage is documented in
  [api-sdk-usage.md](references/api-sdk-usage.md).
- **[User Experience Spec](../alicloud-skill-generator/references/user-experience-spec.md)** —
  standardized interaction patterns and error messages.
- **[Credential Masking](../alicloud-skill-generator/references/credential-masking.md)** —
  mandatory secret handling.
- **[Diagnostic Logging Standard](../docs/diagnostic-logging-standard.md)** —
  `[HH:MM:SS] [PHASE] key=value` log format.
- **[Runtime Harness Integration](../docs/harness-integration-guide.md)** —
  wrapper traces, `invocation` block, self-repair.
- **[GCL Spec](../docs/gcl-spec.md)** — roles, rubric, loop flow, trace schema.
