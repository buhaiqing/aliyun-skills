# TODO for alicloud-actiontrail-ops

## Completed

- ✅ **GCL artifacts (Phase 2)** (2026-06-21): `references/rubric.md` + `references/prompt-templates.md`; SKILL.md `## Quality Gate (GCL)`; `validate_all_skills.py` GCL warnings cleared
- ✅ **eval_queries.json schema migration** (2026-12-09): flat `[{query,should_trigger}]` → canonical `{queries:[…], negative_queries:[…]}` (20 positive + 10 negative, `expected_skill` on every entry). Verified: `build_dataset.py --skill alicloud-actiontrail-ops` exit 0 → 30 rows (18 train / 2 heldout / 10 heldout_trigger); benchmark `dataloader.load_dataset` loads all three splits.

## Pending

- [x] **Advanced Query SDK runbook** (2026-12-09): [references/advanced-query-sdk.md](references/advanced-query-sdk.md) ships a compile-verified Go program (`go build` + `go vet` against actiontrail v3.5.0) covering all 15 operations with pre-flight, request-field matrix, response validation, and error recovery. Integration examples retargeted from the non-existent `v4` module to `v3`; CLI availability confirmed on `aliyun` 3.3.23.

## Post-Update Self-Review Checks

1. [ ] Structural checks passed
2. [ ] Content checks passed
3. [ ] Token efficiency optimized
4. [x] TODO.md synced
5. [ ] Langfuse integration validated
