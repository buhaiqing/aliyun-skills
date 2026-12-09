# TODO for alicloud-mlps-assessment-ops

Product-local backlog for 等保 2.0 / MLPS (GB/T 22239-2019) pre-assessment.

## Initial delivery

- [x] Wrapper chain: `scripts/mlps-harness-wrapper.sh`, `scripts/mlps-skillopt-wrapper.sh`, `scripts/harness-lib.sh`
- [x] `assets/read-only-policy.json`: deny-by-default read-only fact source (`config`, `sts`, `sas`, `actiontrail`, `resourcemanager`) + explicit-confirmation write actions
- [x] `SKILL.md`: trigger/scope, Runtime Rules (`EXECUTION MANDATORY RULE`)
- [ ] `scripts/mlps_assess.py`: deterministic `judge` / `score` / `validate` / `render` / `bundle` entrypoint
- [x] `references/data/`: seed clause registry (YAML patches + compiled `index.json`) and `scripts/build_registry.py` / `scripts/validate_registry.py`
- [ ] Full L2/L3 clause content (≥168 controls) and complete Config/SAS/ActionTrail evidence map
- [ ] References: `core-concepts.md`, `api-sdk-usage.md`, `cli-usage.md`, `troubleshooting.md`, `integration.md`, `well-architected-assessment.md`, `mlps-control-model.md`, `evidence-mapping.md`, `assessment-workflow.md`, `coverage-scoring.md`, `management-requirements-checklist.md`, `report-templates.md`, `prompt-examples.md`, `rubric.md`, `prompt-templates.md`
- [ ] Assets: `eval_queries.json` (10 positive / 10 negative), `example-config.yaml`, `templates/`
- [ ] Tests: `tests/test_mlps_assess.py` with golden (G1-G7) and adversarial (A1-A15) fixtures

## Follow-ups

- [ ] Track 2 real-account read-only end-to-end run; record `[BLOCKED:no-credentials]` when credentials are unavailable — never claim verified.
- [ ] Registry entries remain UNVERIFIED until checked against the official 2019-01-08 API reference and the GB/T 22239-2019 clause text.

## Knowledge compilation (decided, now in the SPEC)

Adopted: compiled read-only `index.json` (typed + versioned via `baseline_version = sha256(...)[:12]`), family+patch compile pipeline (`build_registry.py`), evidence-first serving with no dense/vector leg (queries are exact `control_id` lookups; a retrieval ranking would only compete with the harness), and evidence gate by construction (`INV-01/03/09`: no evidence ⇒ `unknown`, never `pass`).

Written into the design (do not re-derive):

- SPEC §7.1 / §7.3 INV-14 / §7.4 step 5b: document-class evidence carries `span_ref` (verbatim excerpt + offsets + `excerpt_sha256`); a claim that does not resolve to a live span is dropped and cannot support `pass`. Task 3 checks structure, Task 5 enforces content (INV-14).
- SPEC §6.9: `extractor_version` on every registry entry; `compilation-decisions.yml` records the compile decision, the deliberate absence of a dense leg, `Q`/`p_h`, and the re-evaluation triggers. Task 9 creates/enforces both.
- Re-evaluate only when the corpus becomes multi-standard or a measured lookup-miss baseline appears; the next cheap step would be a section-anchor index, not a vector DB.

## GCL analysis-stage contracts (machine-enforced)

- [x] `scripts/gcl_validate.py`: `CRIT-01..08` (Critic input isolation, rubric coverage, BLOCKER/abort consistency, frozen-input sha binding, fail-closed refs, round budget / no-progress, no deterministic fields) and `AN-01..07` (no fabricated controls/evidence, owner drift, verdict/score fields, negation-aware authority-phrase block)
- [x] `tests/test_gcl_validate.py`: 24 cases covering SPEC §12 A16–A27
- [ ] `references/rubric.md` + `references/prompt-templates.md` must embed the exact §11 schemas and the `gcl_validate.py` gate line (Task 11)
- [ ] Renderer/orchestrator wiring: emit `analysis.json`, `critic-input.json`, `critic-report.json` into the session bundle before `render`
