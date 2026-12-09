# TODO for alicloud-actiontrail-ops

## Completed

- ✅ **CLI/文档真值校准** (2026-12-09): 以 `aliyun` 3.3.23 + OpenAPI 2020-07-06 为准重写 `references/cli-usage.md`（46 CLI 操作 + 2 行真实 SDK-only 缺口）、`api-sdk-usage.md`、`failure-recovery.md`（OpenAPI 的 47 个权威错误码 + 传输层错误单列）；修正 `LookupAttribute`、`--AccessKey`、`--EventSelectors`、`--StorageRegion`、`--NameList` 等参数，移除 `DescribeInstances` 跨产品误用。
- ✅ **Runtime Harness 自修复对齐** (2026-12-09): `scripts/harness-lib.sh` 增加产品 overlay —— `Lookup*` 纳入只读判定、`ErrorCode:` 提取；移除会触发 exit 2 的 `--Period`/`--Timeout`/`--RegionId` 注入；时间窗口按错误码（7/30/90 天）以 `--EndTime` 为锚收缩；`TrailNotFoundException` 先 `DescribeTrails` 核验再重试一次。已用 stub `aliyun` 验证 6 条路径。
- ✅ **GCL artifacts (Phase 2)** (2026-06-21): `references/rubric.md` + `references/prompt-templates.md`; SKILL.md `## Quality Gate (GCL)`; `validate_all_skills.py` GCL warnings cleared
- ✅ **eval_queries.json schema migration** (2026-12-09): flat `[{query,should_trigger}]` → canonical `{queries:[…], negative_queries:[…]}` (20 positive + 10 negative, `expected_skill` on every entry). Verified: `build_dataset.py --skill alicloud-actiontrail-ops` exit 0 → 30 rows (18 train / 2 heldout / 10 heldout_trigger); benchmark `dataloader.load_dataset` loads all three splits.

## Pending

- [x] **Advanced Query SDK runbook** (2026-12-09): [references/advanced-query-sdk.md](references/advanced-query-sdk.md) ships a compile-verified Go program (`go build` + `go vet` against actiontrail v3.5.0) covering all 15 operations with pre-flight, request-field matrix, response validation, and error recovery. Integration examples retargeted from the non-existent `v4` module to `v3`; CLI availability confirmed on `aliyun` 3.3.23.

## Post-Update Self-Review Checks

1. [x] Structural checks passed
2. [x] Content checks passed
3. [x] Token efficiency optimized
4. [x] TODO.md synced
5. [ ] Langfuse integration validated (requires live Langfuse host)
