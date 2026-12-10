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
> **NEVER run a product action through native `aliyun ...`.** If the wrapper is
> missing, broken, or rejects the call, HALT and report the failing check; a
> direct product call is a policy-gate bypass and is not allowed, even for
> read-only actions. Native `aliyun` is permitted only for local, non-API
> commands that cannot mutate cloud state: `aliyun version` and `--help`.
> Tests may set `_SKILLOPT_SKIP_WRAPPER_CHECK=1`.

Wrapper contract (arguments pass through unchanged):

```bash
# Default product: config
./scripts/mlps-harness-wrapper.sh DescribeComplianceSummary
# Explicit product when the call is not Config
./scripts/mlps-harness-wrapper.sh sts GetCallerIdentity
# Deterministic engine (no cloud call, no credentials)
python3 scripts/mlps_assess.py judge --bundle <dir>
python3 scripts/mlps_assess.py validate --bundle <dir>
python3 scripts/mlps_assess.py bundle --from-bundle <dir>
```

The wrapper owns only `config` and `sts`. Any other product is rejected with
exit code 2 so the call is routed to the owning skill's wrapper instead.

Read-only policy is a fact source, not a suggestion:
`assets/read-only-policy.json` lists every permitted action with
`"default": "deny"`. Actions under `write_actions` require the explicit
confirmation gate before they may run.

## Boundaries

**This skill does:** read-only evidence collection (Config + peer products),
clause-level judgment, gap analysis, remediation advice, management-requirement
checklist, report rendering (md/csv/json, optional docx/xlsx/pdf).

**This skill does not:** create/update/delete any cloud resource, renew
Config rule evaluation without explicit per-action confirmation, produce an
official 测评报告, issue compliance certificates, or assess levels 1/4/5.

Delegate elsewhere: creating compliance packages or Config rules →
`alicloud-config-ops`; resource facts → the owning product skill; TLS/cert
issuance → `alicloud-kms-ops`/`alicloud-waf-ops`.

## Variables

| Variable | Meaning | Source |
|---|---|---|
| `{{user.system_name}}` | 定级对象正式名称 | Ask once (Q1) |
| `{{user.level}}` | Customer-declared level 2/3 | Ask once; never infer |
| `{{user.scope}}` | VPC / resource group / tags in boundary | Ask once (Q2) |
| `{{env.ALIBABA_CLOUD_REGION_ID}}` | Default region | Environment; HALT if missing |
| `{{env.ALIBABA_CLOUD_ACCESS_KEY_ID}}` | Credential id (read-only) | Environment; never print |
| `{{env.ALIBABA_CLOUD_ACCESS_KEY_SECRET}}` | Credential secret | Environment; never print |
| `{{env.ASSESSMENT_SESSION_ID}}` | Session id for `.runtime/sessions/` | Generate if unset |
| `{{output.coverage}}` | Coverage ratio from `score.json` | Parse from engine output |
| `{{output.conclusion}}` | Conclusion from `score.json` | Parse from engine output |

## Workflow (five stages)

| # | Stage | Gate | Reference |
|---|---|---|---|
| 1 | **Pre-flight** P1–P13: CLI version, credentials, Config enabled, MLPS pack present, region, permissions, read-only policy, output dir, disk, conversion tools | Any hard fail → HALT with actionable message | [assessment-workflow.md](references/assessment-workflow.md) |
| 2 | **Intake** Q1–Q12 with `example-config.yaml` as default; level is customer-declared | Boundary resolved; no missing required field | [assessment-workflow.md](references/assessment-workflow.md) |
| 3 | **Evidence** per-control read-only probes through owning wrappers, redaction, TTL, hashing, append-only bundle | Evidence index valid; no secret leaked | [evidence-mapping.md](references/evidence-mapping.md) |
| 4 | **Judgment** `mlps_assess.py judge` → verdict caps → `score`; INV-01…16 enforced | `validate --bundle` exits 0 | [coverage-scoring.md](references/coverage-scoring.md) |
| 5 | **Analysis + Report** GCL writes gaps/remediation/summary; `render` builds internal report; public only after redaction + confirmation | GCL rubric pass; report contains disclaimer + coverage + confidence | [report-templates.md](references/report-templates.md) · [rubric.md](references/rubric.md) · [prompt-templates.md](references/prompt-templates.md) |

**Level matrix**: L2 → §7.1.x requirement set; L3 → §8.1.x requirement set.
L4 is rejected with an explicit explanation (no official precheck package,
registry does not model it) — never silently downgrade to L3.

## Core standards (five)

| # | Standard | Contract |
|---|---|---|
| 1 | **Evidence first** | No `pass` without machine-checkable evidence; `unknown` is a first-class verdict |
| 2 | **Deterministic judgment** | `mlps_assess.py` is the only judge/score implementation; LLM never edits verdicts or scores |
| 3 | **Honest presentation** | Dual score (`official_style_score` + `technical_scope_score`), coverage, confidence band, uncovered list, fixed disclaimer tail |
| 4 | **Read-only + traceable** | Allowlisted reads only; `.runtime/` artifacts; `invocation.entrypoint=wrapper` in every trace |
| 5 | **Convergent analysis** | GCL max_iter=3; critic isolated from generator reasoning; rubric R1–R12 with machine gates |

## Outputs

`.runtime/sessions/<ASSESSMENT_SESSION_ID>/` — `intake.yaml`, `scope.json`,
`evidence/`, `controls.jsonl`, `score.json`, `matrix.{json,csv}`,
`assessment.json`, `report.md`, `report.public.md`, `manifest.public.json`,
`management-checklist.*`, optional `report.docx`/`matrix.xlsx`.

Internal by default. External sharing = redaction + explicit user
confirmation; `evidence/`, `intake.yaml`, `scope.json`, `redaction-map.json`,
and `run.log` are never shared.

## References

| Document | Purpose |
|---|---|
| [core-concepts.md](references/core-concepts.md) | Glossary and non-goals (N1–N7) |
| [mlps-control-model.md](references/mlps-control-model.md) | Requirement sets, domains, families, NA rules, owners |
| [evidence-mapping.md](references/evidence-mapping.md) | Evidence schema, TTL, mapping-strength caps, span provenance |
| [assessment-workflow.md](references/assessment-workflow.md) | P1–P13, Q1–Q12, boundary resolution, per-stage recovery |
| [coverage-scoring.md](references/coverage-scoring.md) | Formulas, conclusion order, confidence bands |
| [management-requirements-checklist.md](references/management-requirements-checklist.md) | Management-requirement checklist + doc generation |
| [report-templates.md](references/report-templates.md) | Sections 0–8, disclaimers D1–D5, matrix columns |
| [rubric.md](references/rubric.md) | GCL rubric R1–R12 with machine/semantic split |
| [prompt-templates.md](references/prompt-templates.md) | Generator/Critic/Orchestrator JSON templates + gates |
| [prompt-examples.md](references/prompt-examples.md) | Copy-paste user prompts |
| [cli-usage.md](references/cli-usage.md) | Wrapper + engine command map |
| [api-sdk-usage.md](references/api-sdk-usage.md) | Read-only operation map per product |
| [troubleshooting.md](references/troubleshooting.md) | ≥10 error codes, HALT vs DEGRADED |
| [integration.md](references/integration.md) | Env vars, `.runtime/` layout, trace fields |
| [well-architected-assessment.md](references/well-architected-assessment.md) | Six-pillar review of this skill |

## GCL

Classification: **recommended** (judgment includes semantic interpretation).
`max_iter=3`, rubric R1–R12. Generator writes gaps/remediation/summary only;
Critic runs in an isolated context and sees the evidence bundle, judgments, and
draft — never the user request or generator reasoning. Any BLOCKER, or a failed
R8/R12, forces RETRY. Machine-checkable rubric items are enforced by
`scripts/gcl_validate.py`.
