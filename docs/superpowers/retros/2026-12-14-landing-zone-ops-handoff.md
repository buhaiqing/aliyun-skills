# Handoff — alicloud-landing-zone-ops（v7，GCL r3 收口）

- 时间：2026-12-14T21:14:39
- spec / plan / retro：`docs/superpowers/{specs,plans,retros}/2026-12-14-landing-zone-ops*`（retro §1–§15）

| 门禁 | exit | 输出 |
|---|---|---|
| A1–A23 验收 | 0 | SUMMARY pass=23 fail=0 |
| 门禁有牙 | 0 | TEETH killed=8/8 survived=0 harness_error=0 |
| 文档命令全量 dry-run | 0 | DOC_COMMANDS=99 SKIPPED=0 FAILURES=0 |
| API/参数/必填/枚举 | 0 | FILES=29 VIOLATIONS=0 CHECKED_CALLS=243 META_GENERATED=2026-12-14 META_AGE_DAYS=0 META |
| CLI 命令面 | 0 | FILES=25 BAD_COMMANDS=0 |
| token 预算 | 0 | CLAIM=13000 ACTUAL=13215 SOURCE=tiktoken DEV=1.7% TOL=10% LINES=548 MAX_LINES=600 verd |
| 护栏/基线 | 0 | RULES=116 TIERS=7/13/96 CHECKS=31 GROUPS=6 HEADER=ok BAD_CMD=0 BAD_EXPECT=0 BAD_STATUS |
| 契约 first+last | 0 | SUMMARY checks=140 pass=140 fail=0 SUMMARY checks=140 pass=140 fail=0 |
| 文档一致性 | 0 | ANCHORS_BAD=0 LOCAL_REFS_BAD=0 VARIABLES_BAD=0 RUBRIC_BAD=0 |
| 全仓结构/wrapper | 0 | Passed: 49 Summary: 47 PASS / 0 FAIL (of 47 product skills) |
| fence/lint | 0 | 0/20 file(s) with findings; findings: none Summary: 0 error(s) |

## r3 三类硬缺陷 + Critic 5 MAJOR（全部复算成立、全部已修）

1. **token 声称值无人看守**：9000 vs 实测 13049（45%）⇒ `check-doc-budget.py`
2. **一次全局改名让三道门禁静默失效**（CALL 只认 Pascal、基线表只验前缀、R7 比原名）⇒ 归一化 + 单一实现 + `verify-gate-teeth.py`
3. **必填参数漏采**：15 处缺 `--biz-region-id`；新增必填参数门禁 + required 双源（help + `--cli-dry-run` 运行时强制）
4. **嵌套参数写法错**：`.N.` 下标在治理插件被拒（`unknown flag`）；正确形态是重复 flag + 子项内 `key=value`；已在 SKILL/cli-usage/account-factory/api-sdk/sdk-integration/core-concepts/模板 7 个文件改正
5. **门禁结构性失明**（Critic M5）：`check-cli-dryrun` 从「6 条硬编码样本」改为「从文档全量抽取 99 条逐条 dry-run」；`check-cli-surface.FLAG` 取完整子路径 + 下标即违规 + 续行先合并

## 已知限制（UNVERIFIED，不伪装）

- 无有效凭证 ⇒ 真实 API 响应未验证；`resourcemanager`/`config` **不支持** `--cli-dry-run`（请求真实发出），只能核参数名。
- `config` 账号组/合规包命令 CLI 不存在（走 SDK `config-20200907`），已显式标注。
- `references/monitoring.md` 有意不补（无可观测面）。
