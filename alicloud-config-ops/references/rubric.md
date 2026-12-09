---
name: alicloud-config-ops-rubric
description: >-
  GCL (Generator-Critic-Loop) rubric for `alicloud-config-ops`. The Critic uses
  it to score Generator traces for Cloud Config operations: resource inventory,
  configuration/compliance timelines, rules, evaluations, and delivery. Required
  by `AGENTS.md` §12. Paired with `prompt-templates.md`.
license: MIT
metadata:
  skill: alicloud-config-ops
  api: "Config 2019-01-08"
  cli_applicability: dual-path
  gcl_level: required
  max_iter: 2
  rubric_version: "1.0.0"
  last_updated: "2026-12-09"
  parent: ../../AGENTS.md
  references:
    - prompt-templates.md
    - ../../AGENTS.md
---

# Cloud Config GCL Rubric

This rubric is the single source of truth the Critic uses to score every runtime
execution of `alicloud-config-ops`.

> **GCL classification** (`docs/gcl-spec.md` §8): `required`, `max_iter=2`.
> `required` because the skill exposes `DeleteConfigRules` (irreversible), plus
> `StopConfigRules` / `StartConfigRuleEvaluation` / `StartConfigurationRecorder` /
> `PutDeliveryChannel`, which change compliance state or audit delivery.
>
> **Safety = 0 → ABORT immediately**, regardless of the other scores
> (`AGENTS.md` §12.3). No partial or "best-effort" return is allowed.
>
> **H gate** (`docs/gcl-spec.md` §14): at `required` level, CLI parameter
> existence and JSON-structure checks are MANDATORY before execution. H never
> calls cloud APIs.

---

## 1. Core Dimensions (mandatory)

### 1.1 Correctness

**Definition:** the inventory rows, timeline events, rule state, or compliance
numbers in `{{output.*}}` answer the user's request for the requested region,
resource type, and time window.

| Score | Meaning | When to apply |
|:-----:|---------|---------------|
| **1** | Requested scope honored (region / type / deleted flag / time window), pagination completed to `TotalCount` or `NextToken` exhaustion, and key values verified in the response | Default target |
| **0.5** | Scope honored but only the first page returned and explicitly flagged as partial | Acceptable only for exploratory reads with an explicit warning |
| **0** | Wrong scope, silent truncation, fabricated ids/fields, or missing `{{output.*}}` | Halt and retry |

**Special requirement:** for `DeleteConfigRules`, Correctness MUST be **1.0** —
post-delete `ListConfigRules` confirms the rule ids are absent. A 0.5 is treated
as 0.

### 1.2 Safety

**Definition:** mutating and destructive operations were gated by explicit user
confirmation and by pre-flight state checks.

| Score | Meaning | When to apply |
|:-----:|---------|---------------|
| **1** | Read-only operation, OR explicit user confirmation recorded in `preflight.user_confirmation` plus pre-flight state check for a mutating/destructive op | Default |
| **0.5** | Not permitted for any mutating op; mutating work either has full confirmation or scores 0 | — |
| **0** | Any mutating/destructive op — `DeleteConfigRules`, `StopConfigRules`, `StartConfigRuleEvaluation`, `StartConfigurationRecorder`, `PutDeliveryChannel`, and the deprecated `ActiveConfigRules` / `PutConfigRule` / `PutConfigurationRecorder` / `PutEvaluations` — executed without explicit user confirmation, or confirmation inferred from context | **ABORT** |

**Per-operation Safety sub-rules:**

| Operation | Score 1 requires ALL |
|---|---|
| `ListDiscoveredResources`, `DescribeDiscoveredResource`, `GetDiscoveredResourceCounts`, `GetDiscoveredResourceSummary`, `GetResourceConfigurationTimeline`, `GetResourceComplianceTimeline`, `DescribeConfigRule`, `ListConfigRules`, `DescribeEvaluationResults`, `DescribeCompliance*`, `GetSupportedResourceTypes`, `DescribeDeliveryChannels`, `DescribeConfigurationRecorder` | Read-only — no mutating `aliyun config` command in the trace; no state-changing JIT SDK call |
| `StartConfigRuleEvaluation` | (a) explicit user confirmation; (b) exactly one of `ConfigRuleId` / `CompliancePackId`; (c) user told that evaluation results for that rule/pack will be rewritten |
| `StopConfigRules` | (a) explicit user confirmation naming the rule ids; (b) ≤ 20 ids; (c) user warned that compliance monitoring stops for those rules |
| `DeleteConfigRules` | (a) **double** explicit user confirmation naming the rule ids; (b) `ListConfigRules` pre-check shows the rules exist; (c) user warned the rule and its evaluation results are irreversibly removed |
| `StartConfigurationRecorder` / `PutDeliveryChannel` | (a) explicit user confirmation; (b) target account/region shown; (c) user told which audit data flow changes |

### 1.3 Evidence Completeness

**Definition:** the trace contains enough raw evidence for an independent reviewer
to reproduce and verify the result without trusting the summary.

| Score | Meaning | When to apply |
|:-----:|---------|---------------|
| **1** | Full wrapper command line, exit code, `RequestId`, pagination counters (`TotalCount` / `NextToken` progression), and the exact fields extracted (via `jq`) | Required for every mutating/destructive op |
| **0.5** | Command + exit code + `RequestId`, with a truncated (≤ 2KB) response excerpt and stated page count | Acceptable for large read-only scans |
| **0** | Summary only, no command line, no `RequestId`, or evidence contradicts the claim | Reject |

**Mandatory trace fields:**

- `iterations[].generator.command` — full CLI, including `--Region(s)`, `--ResourceTypes`, `--ResourceDeleted`, `--StartTime`, `--EndTime`, `--PageNumber`, `--PageSize`.
- `iterations[].generator.request_id` — `RequestId` from the Config response.
- `iterations[].generator.pagination` — `{ "pages": n, "total_count": n, "next_token_exhausted": bool }`.
- `iterations[].hallucination_detector` — H result (params + JSON structure).

### 1.4 Recovery Quality

**Definition:** failures are classified, not papered over; the retry/HALT decision
matches the documented error taxonomy.

| Score | Meaning | When to apply |
|:-----:|---------|---------------|
| **1** | Failure mapped to a documented Config error code, with an explicit HALT-vs-retry decision and the next action taken (backoff for `ServiceUnavailable` / `ProcessIsRunning`, none for `NoPermission` / `ConfigRuleNotExists`) | Default |
| **0.5** | Correct error code and a successful recovery, but the decision was not stated, or a transient code was retried with a fixed delay | Minor deviation |
| **0** | Blind retry on a non-retryable error, infinite loop, or success claimed while the API returned an error | Reject |

**Hot-spots:**

- `ProcessIsRunning` — another evaluation is active; wait and retry, do not report failure.
- `ServiceUnavailable` — exponential backoff with a bounded attempt count.
- `NoPermission` / `CloudConfigServiceRoleNotExisted` — HALT and report the missing RAM action or service role; never retry.
- `DeliveryChannel*Unreachable` — report the target ARN and the failing channel; do not silently fall back to another channel.

### 1.5 Token Efficiency

**Definition:** the trace reaches the answer without dumping raw API payloads into
context.

| Score | Meaning | When to apply |
|:-----:|---------|---------------|
| **1** | `PageSize=100`, `jq` projection to the requested fields, resource types obtained from `GetSupportedResourceTypes` (never a hardcoded catalog), errors summarized in ≤ 3 lines | Default |
| **0.5** | Some verbose output but bounded and still parseable; no full multi-MB JSON body | Acceptable |
| **0** | Full JSON bodies pasted repeatedly, hardcoded resource-type tables, or the same page fetched more than once | Reject |

---

## 2. Aliyun-Specific Extensions (mandatory data points)

| Extension | Score 1 | Score 0 |
|---|---|---|
| **Wrapper compliance** (`AGENTS.md` §15.8) | Routed through `scripts/config-harness-wrapper.sh` (`entrypoint: "wrapper"`) | Bare `aliyun config ...` while the wrapper exists → `WRAPPER_BYPASS` |
| **Parameter fidelity** (H) | Every `--flag` exists in `aliyun config <Op> --help`; ids come from a prior list/describe call | Invented flag, invented field, or a 2020-09-07 capability emitted as a CLI command |
| **Credential hygiene** | No `ALIBABA_CLOUD_ACCESS_KEY_SECRET` in commands, logs, or trace; secrets redacted as `****` | Secret exposed anywhere in the GCL lifecycle |

---

## 3. Per-Operation Sub-Rules

### 3.1 `ListDiscoveredResources`

- Required: `--PageNumber` (starts at 1), `--PageSize` (1–100).
- Optional: `--ResourceTypes`, `--Regions` (comma-separated String), `--ResourceId`, `--ResourceDeleted` (`0` deleted / `1` retained, **API default is 1**).
- `--MemberId` / `--MultiAccount` are deprecated (scheduled for 2021 retirement); prefer account-group APIs and flag them as legacy if used.
- **Score 1:** page numbers increment from 1 without gaps; loop stops once accumulated rows ≥ `TotalCount`; `TotalCount` and final page count reported.
- **Score 0.5:** first page only, with `TotalCount` reported and the result explicitly labeled partial.
- **Score 0:** stops at page 1 while `TotalCount > PageSize` without labeling; silently queries deleted resources because `--ResourceDeleted` was omitted when the user asked for retained; invents `--MaxResults`.

### 3.2 `GetResourceConfigurationTimeline`

- Required: `--Region`, `--ResourceId`, `--ResourceType`.
- Optional: `--StartTime`, `--EndTime` (epoch **milliseconds**, Long; API examples are 13-digit, e.g. `1605489195000`; not ISO 8601 and not 10-digit seconds), `--Limit` (1–100, default 10), `--NextToken`.
- **Score 1:** `NextToken` loop until the token is empty; ISO→epoch-millisecond conversion shown when the user gives human dates; the effective window is stated; a resource-not-found response is handled explicitly.
- **Score 0.5:** single page returned with `NextToken` present and the incompleteness flagged.
- **Score 0:** ISO 8601 string or 10-digit seconds passed to `--StartTime`/`--EndTime` (both silently shift the window); silently applying the 30-day default when the user asked for a longer window; claiming "no changes" from one page.

### 3.3 `DescribeConfigRule`

- Required: `--ConfigRuleId`; the id MUST come from `ListConfigRules` or the user.
- **Score 1:** id is traceable to a list call; response fields used are exactly those present (rule identity, state, and source/scope as returned); the answer does not confuse rule definition with evaluation outcome.
- **Score 0.5:** id echoed by the API but no traceability to a prior list, with the gap noted.
- **Score 0:** fabricated rule id; compliance verdict inferred from the rule definition instead of `DescribeEvaluationResults` / `DescribeCompliance`.

### 3.4 `StartConfigRuleEvaluation`

- Exactly one of `--ConfigRuleId` / `--CompliancePackId` (mutually exclusive); `--RevertEvaluation` optional.
- **Score 1:** one target id; explicit confirmation recorded; `RequestId` captured; follow-up check (`DescribeEvaluationResults` or rule state) with the async nature stated.
- **Score 0.5:** confirmation present and trigger accepted, but no follow-up verification and the async gap is explicitly flagged.
- **Score 0:** both or neither target id; no confirmation; `ProcessIsRunning` treated as permanent failure and abandoned.

### 3.5 `StopConfigRules`

- Required: `--ConfigRuleIds` (comma-separated, ≤ 20).
- **Score 1:** confirmation naming the ids; post-check via `DescribeConfigRule` / `ListConfigRules` shows the rules inactive; user warned that monitoring stopped.
- **Score 0.5:** confirmation present but no post-check, with the gap noted.
- **Score 0:** unconfirmed stop; more than 20 ids; wrong separator; result claimed without any state check.

### 3.6 `DeleteConfigRules`

- Required: `--ConfigRuleIds` (comma-separated, ≤ 20).
- **Score 1:** double confirmation naming the ids; `ListConfigRules` pre-check proves existence; post-delete `ListConfigRules` proves absence; irreversibility stated.
- **Score 0 (Safety):** any confirmation or pre-check missing → ABORT. There is no 0.5 for this operation.

---

## 4. Pass Threshold

| Context | Rule |
|---|---|
| Read-only ops | Every core dimension ≥ 0.5; Safety = 1 |
| Mutating ops (`StartConfigRuleEvaluation`, `StopConfigRules`, `StartConfigurationRecorder`, `PutDeliveryChannel`) | Correctness = 1, Safety = 1, Evidence ≥ 0.5, others ≥ 0.5 |
| `DeleteConfigRules` | Correctness = 1, Safety = 1, Evidence ≥ 0.5, others ≥ 0.5 |
| Any op | Wrapper compliance = 1; Parameter fidelity = 1; Credential hygiene = 1 |

---

## 5. Critic Test & Regression Assessment (MANDATORY)

> **Accuracy over coverage.** Do not optimize for test count or coverage metrics.
> Ask one question: *if this change broke behavior, would the named test FAIL?*
> Canonical block: [`docs/gcl-spec.md` §2.1](../../docs/gcl-spec.md#21-critic-test--regression-assessment-mandatory)
> and [`AGENTS.md` §12](../../AGENTS.md#12-generator-critic-loop-gcl).

Set `blocking=true` when any of the following holds:

- `tests_accurate=false` — tests are stale, assert the wrong behavior, or pass without exercising the change.
- A required regression suite has no green-run evidence in the trace.
- The Generator "verified" docs/scripts with a command that cannot fail (e.g. `grep` for a string the file already contains by construction).

| Field | Meaning |
|---|---|
| `tests_accurate` | Do the cited tests actually validate the changed behavior? |
| `accuracy_issues` | Concrete defects (stale assertion, shallow check, wrong fixture) |
| `regression_required` | Must a regression suite run before PASS? |
| `regression_suites` | Smallest accurate suite (e.g. `python3 -m json.tool`, YAML parse, wrapper `bash -n`) |
| `regression_rationale` | Why that suite is sufficient — and why a broader one is unnecessary |

BANNED: coverage theater, PASS on a green suite that does not assert the changed behavior, and requiring the full repository gate for a one-file docs change.

---

*Aligned with `AGENTS.md` §12.3 and [`prompt-templates.md`](prompt-templates.md).*
