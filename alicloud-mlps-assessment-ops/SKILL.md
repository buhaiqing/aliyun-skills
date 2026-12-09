---
name: alicloud-mlps-assessment-ops
description: >-
  Use when the user needs a 等保 2.0 / MLPS (GB/T 22239-2019) pre-assessment,
  self-assessment, gap analysis, or evidence pack for a customer-declared
  定级对象 hosted on Alibaba Cloud. Triggers include 等保, 等保2.0, 等级保护,
  MLPS, 等级保护测评, 等保测评, 合规预检, 等保三级预检, 等保二级预检, 差距分析,
  整改建议, 条款覆盖, 证据包. Read-only by default; management requirements are
  a checklist the customer may fill. Output is a self-assessment, NOT an
  official 测评报告. Not for compliance certificates, cloud configuration
  changes, billing, or generic security-product operations.
license: MIT
compatibility: >-
  Official Alibaba Cloud CLI (aliyun >= 3.3.23), valid read-only credentials,
  network access to Alibaba Cloud endpoints.
metadata:
  author: alicloud
  version: "1.0.0"
  last_updated: "2026-12-10"
  runtime: Harness AI Agent, Claude Code, Cursor, or compatible Agent runtimes
  api_profile: "Config 2019-01-08 (RPC) + peer product read-only APIs"
  cli_applicability: "cli-only"
  standard: "GB/T 22239-2019"
  assessment_levels: ["2", "3"]
  disclosure: "self-assessment only; not an official 测评报告"
  environment:
    - ALIBABA_CLOUD_ACCESS_KEY_ID
    - ALIBABA_CLOUD_ACCESS_KEY_SECRET
    - ALIBABA_CLOUD_REGION_ID
---

# Alibaba Cloud MLPS 2.0 (等保 2.0) Pre-Assessment Skill

## Overview

This skill runs a **read-only, evidence-backed pre-assessment** of a
customer-declared 定级对象 against GB/T 22239-2019 (等保 2.0) at levels 2 and 3.
It collects evidence through product wrappers, judges each clause against a
versioned control registry, and emits a **self-assessment** report with a
coverage ledger and a gap/remediation plan. The output is never an official
测评报告, never a compliance certificate, and never substitutes for a licensed
测评机构. Levels are customer-declared only — the skill never infers or
downgrades a level.

## Runtime Rules

> **EXECUTION MANDATORY RULE**: every CLI step in this skill **MUST** run
> through the canonical wrapper `./scripts/mlps-harness-wrapper.sh`.
> `./scripts/mlps-skillopt-wrapper.sh` is the legacy compatibility shim; it
> `exec`s the canonical harness wrapper.
> Cross-product reads MUST use the owning product's
> `alicloud-<product>-ops/scripts/<product>-harness-wrapper.sh`.
> Use native `aliyun ...` **only** when the wrapper is missing or broken;
> state the fallback reason in the task output.
> Tests may set `_SKILLOPT_SKIP_WRAPPER_CHECK=1`.

Wrapper contract (arguments pass through unchanged):

```bash
# Default product: config
./scripts/mlps-harness-wrapper.sh DescribeComplianceSummary
# Explicit product when the call is not Config
./scripts/mlps-harness-wrapper.sh sts GetCallerIdentity
```

The wrapper owns only `config` and `sts`. Any other product is rejected with
exit code 2 so the call is routed to the owning skill's wrapper instead.

Read-only policy is a fact source, not a suggestion:
`assets/read-only-policy.json` lists every permitted action with
`"default": "deny"`. Actions under `write_actions` require the explicit
confirmation gate before they may run.
