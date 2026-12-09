# TODO for alicloud-config-ops

Product-local backlog for 配置审计 Cloud Config (CLI product `config`, API 2019-01-08).

## Initial delivery (T1–T6)

- [x] Wrapper chain: `scripts/config-harness-wrapper.sh`, `scripts/config-skillopt-wrapper.sh`, `scripts/harness-lib.sh`
- [x] `SKILL.md`: trigger/scope, Runtime Rules (`EXECUTION MANDATORY RULE`), execution flows, Safety Gate
- [x] Core references: `core-concepts.md`, `api-sdk-usage.md`, `cli-usage.md`
- [x] Ops references: `troubleshooting.md`, `integration.md`, `monitoring.md`, `well-architected-assessment.md`, `prompt-examples.md`
- [x] Assets: `assets/eval_queries.json` (20 queries, 10 true / 10 false), `assets/example-config.yaml`
- [x] GCL: `references/rubric.md` + `references/prompt-templates.md` (classification `required`, `max_iter=2`, `rubric_version 1.0.0`)

## Follow-ups

- [ ] **Account groups on 2020-09-07 (SDK/OpenAPI only)** — document the Go SDK path for aggregator lifecycle (`CreateAggregator` is the only name confirmed by the SPEC; confirm the remainder from the 2020-09-07 reference before writing them) and aggregate resource/rule/compliance queries. Every op name is UNVERIFIED until checked against the SDK package; no CLI command until the core CLI exposes them.
- [ ] **Advanced SQL search (2020-09-07)** — document the advanced resource query API family with pagination and result-size guardrails; op names UNVERIFIED, confirm before documenting.
- [ ] **Remediation (2020-09-07)** — document the `CreateRemediation` flow (confirmed by the SPEC) and its template/query companions (names UNVERIFIED), covering OOS template vs Function Compute, plus the explicit-confirmation gate; never auto-remediate.
- [ ] **Compliance pack lifecycle (2020-09-07)** — document the compliance-pack CRUD family (`ListCompliancePacks` is the only name confirmed by the SPEC; the rest are UNVERIFIED) including the destructive delete and the 200-rule-per-account limit.
- [ ] Migrate Worked Examples fully to the read-only + safe-write pair once more 2019-01-08 safe-write ops are field-verified.
- [ ] Re-verify the deprecated `MemberId` / `MultiAccount` parameters against the current CLI, and drop them from docs once retired.
- [ ] Add a real-account Track 2 run (resource inventory + timeline + compliance summary) and record `[BLOCKED:no-credentials]` if credentials are unavailable.
  - 2026-12-09 smoke: `config-harness-wrapper.sh ListDiscoveredResources --PageNumber 1 --PageSize 1` exited `3` with `InvalidAccessKeyId.Inactive` (AK disabled) and `[BLOCKED:no-credentials]`. Endpoint-resolution guidance added to `references/troubleshooting.md`; re-run once an active AK is configured.
- [x] Register the skill in `SKILL-MATRIX.md` and add the CLI-version decision (`2019-01-08` CLI-first, `2020-09-07` documented only) to the `docs/ARCHITECTURE.md` decision table.
