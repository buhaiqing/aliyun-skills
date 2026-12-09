# TODO for alicloud-mlps-assessment-ops

Product-local backlog for 等保 2.0 / MLPS (GB/T 22239-2019) pre-assessment.

## Initial delivery

- [x] Wrapper chain: `scripts/mlps-harness-wrapper.sh`, `scripts/mlps-skillopt-wrapper.sh`, `scripts/harness-lib.sh`
- [x] `assets/read-only-policy.json`: deny-by-default read-only fact source (`config`, `sts`, `sas`, `actiontrail`, `resourcemanager`) + explicit-confirmation write actions
- [x] `SKILL.md`: trigger/scope, Runtime Rules (`EXECUTION MANDATORY RULE`)
- [x] `scripts/mlps_assess.py`: deterministic `judge` / `score` / `validate` / `render` / `bundle` entrypoint
- [x] `references/data/`: seed clause registry (YAML patches + compiled `index.json`) and `scripts/build_registry.py` / `scripts/validate_registry.py`
- [x] Full L2/L3 clause content (347 controls: L2 136 + L3 211; 315 lettered + 32 single-sentence) and Config/SAS/ActionTrail/RAM evidence map — see “Registry content (Task 9)”
- [x] References: `core-concepts.md`, `api-sdk-usage.md`, `cli-usage.md`, `troubleshooting.md`, `integration.md`, `well-architected-assessment.md`, `mlps-control-model.md`, `evidence-mapping.md`, `assessment-workflow.md`, `coverage-scoring.md`, `management-requirements-checklist.md`, `report-templates.md`, `prompt-examples.md`, `rubric.md`, `prompt-templates.md`
- [x] Assets: `eval_queries.json` (10 positive / 10 negative), `example-config.yaml`, `templates/`
- [x] Tests: `tests/test_mlps_assess.py` with golden (G1-G7) and adversarial (A1-A15) fixtures; `tests/test_registry_content.py` (5 content invariants); `tests/test_gcl_validate.py` (24 cases). 91 tests green.

## Follow-ups

- [ ] Track 2 real-account read-only end-to-end run; record `[BLOCKED:no-credentials]` when credentials are unavailable — never claim verified.
- [ ] Probe names (Config rule names, `config:` / API action names) and the platform-attestation document types still need in-account verification (Track 2, blocked: no credentials). Clause numbers/letters are already cross-checked — see below.

## Registry content (Task 9)

Clause text and letter sets were transcribed from GB/T 22239-2019 and cross-checked clause-by-clause; no clause number or letter was invented.

Sources (independent copies of the same standard):
- Official-print PDF with text layer (`ic.tcu.edu.cn/611.pdf`, `info.ustb.edu.cn/docs//2021-04/549981c75976463f8aff45973a2daecf.pdf`).
- Separate scan+OCR copy (`hf.cas.cn` 2019 upload).
- `feei.cn` structured HTML mirror, used for section/letter structure; verified verbatim against the PDFs wherever those pages are readable.
- Method: per-clause letter-set comparison for 118 clause numbers (registry has 139 clause ids: 107 lettered clauses = 44 L2 + 63 L3, plus 32 single-sentence clauses modelled as `item_id == clause_id` per SPEC §6.2); 108 matched, 10 differed only through OCR label loss (scan renders `b)` as `6)` or drops the label: 7.1.4.2, 7.1.4.4, 7.1.9.5, 7.1.9.6, 7.1.10.10, 8.1.3.2, 8.1.4.1, 8.1.9.4, 8.1.9.7, 8.1.10.6), plus one layout-broken page (7.1.10.10, see G-3). Where a page was corrupt, the readable copy was used and the divergence is noted here instead of silently normalized. 8.1.3.2 c)–e) is unreadable in both PDF copies; it is taken from the feei copy and corroborated by the Config precheck page, which quotes 8.1.3.2 a) and c) verbatim.

Coverage: 347 controls (L2 136 / L3 211; 315 lettered + 32 single-sentence clauses), 71 families, 71 verdict rules, every control carries `domain`, `owner`, `risk_class`, `risk_basis`, `applicability`, non-empty `evidence_spec` (`judged_by` registered) and `extractor_version: manual@2019-clause-v1`. Single-sentence controls carry `required_sub_items: []` and a concrete claim predicate (`$.attested == true`, `$.complianceType == 'COMPLIANT'`, `$.compliant == true`), never `sub_items.all_satisfied`, so judging stays deterministic.
Evidence map: all 85 distinct rules in the Alibaba Cloud Config “等保二级/三级预检合规包” tables are mapped to ≥1 control (`mapping_strength: partial`), including the rules that target single-sentence clauses (they bind to the clause-level control), plus SAS / ActionTrail / RAM / 云防火墙 / SLB / VPC / RDS / SLS / OSS probes for clauses Config does not cover. `compilation-decisions.yml` records `compile` + `no_dense_retrieval` with Q / p_h and re-evaluation triggers.

Known gaps (deliberately not fabricated):
- G-1 — RESOLVED: 32 single-sentence clauses (24 L2 + 8 L3) are registered as clause-level controls with `control_id: GB/T 22239-2019:<clause>` (no invented letter; SPEC §6.2 `item_id == clause_id`), including 物理访问控制, 边界防护, 入侵防范, 恶意代码防范, 数据完整性, 剩余信息保护, 通信传输, 可信验证, 安全策略, 评审和修订, 人员配备, 审核和检查, 人员离岗, 安全意识教育和培训, 资产管理, 漏洞和风险管理, 配置管理, 温湿度控制, 防雷击, 防静电, 电磁防护. They carry `required_sub_items: []` and real claim predicates, so judgment stays deterministic.
- G-2 — RESOLVED: the Config precheck rules that target single-sentence clauses now bind to the clause-level control (`mapping_strength: partial`); no Config rule is left unmapped (0 skipped).
- G-3 — 7.1.10.10 变更管理: the official PDF page is layout-broken (text layer keeps only a stray `b)`); restored a)/b) from that remnant plus the verbatim wording of 8.1.10.10 a)/b), which the standard shares across levels. A human should confirm against a clean print.
- G-4 — Probe names/probe result shapes (Config rule names, API actions, platform attestation doc types) are transcribed from vendor docs and remain unverified until a credentialed read-only run.


## Knowledge compilation (decided, now in the SPEC)

Adopted: compiled read-only `index.json` (typed + versioned via `baseline_version = sha256(...)[:12]`), family+patch compile pipeline (`build_registry.py`), evidence-first serving with no dense/vector leg (queries are exact `control_id` lookups; a retrieval ranking would only compete with the harness), and evidence gate by construction (`INV-01/03/09`: no evidence ⇒ `unknown`, never `pass`).

Written into the design (do not re-derive):

- SPEC §7.1 / §7.3 INV-14 / §7.4 step 5b: document-class evidence carries `span_ref` (verbatim excerpt + offsets + `excerpt_sha256`); a claim that does not resolve to a live span is dropped and cannot support `pass`. Task 3 checks structure, Task 5 enforces content (INV-14).
- SPEC §6.9: `extractor_version` on every registry entry; `compilation-decisions.yml` records the compile decision, the deliberate absence of a dense leg, `Q`/`p_h`, and the re-evaluation triggers. Task 9 creates/enforces both.
- Re-evaluate only when the corpus becomes multi-standard or a measured lookup-miss baseline appears; the next cheap step would be a section-anchor index, not a vector DB.

## GCL analysis-stage contracts (machine-enforced)

- [x] `scripts/gcl_validate.py`: `CRIT-01..08` (Critic input isolation, rubric coverage, BLOCKER/abort consistency, frozen-input sha binding, fail-closed refs, round budget / no-progress, no deterministic fields) and `AN-01..07` (no fabricated controls/evidence, owner drift, verdict/score fields, negation-aware authority-phrase block)
- [x] `tests/test_gcl_validate.py`: 24 cases covering SPEC §12 A16–A27
- [x] `references/rubric.md` + `references/prompt-templates.md` embed the exact §11 schemas and the `gcl_validate.py` gate line (Task 11)
- [x] Renderer wiring: `render` consumes `analysis.json` for gap/remediation/summary wording only (verdict/score untouched; test enforces it). Orchestrator emits `critic-input.json`/`critic-report.json` per `prompt-templates.md`; both are audited by `gcl_validate.py`.
