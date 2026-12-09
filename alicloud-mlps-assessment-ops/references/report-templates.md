---
name: alicloud-mlps-assessment-ops-report-templates
description: >-
  预评估报告的章节 0–8、免责声明 D1–D5 逐字文本、执行摘要句模板、
  条款矩阵列与展示映射、产物分享分级与脱敏规则。
license: MIT
metadata:
  skill: alicloud-mlps-assessment-ops
  standard: GB/T 22239-2019
  renderer: scripts/mlps_assess.py render
  last_updated: "2026-12-10"
  parent: ../SKILL.md
---

# 报告模板（Report Templates）

渲染事实源：`scripts/mlps_assess.py` 的 `render_report` / `write_public_artifacts`。
本文件描述它的输出契约；渲染层只读 `controls.jsonl`、`score.json`、`matrix.json`、
`baseline.json`、`assessment.json`，**不再询问模型**。

## 1. 章节 0–8

| # | 章节 | 必含内容 | 对外可发 |
|---|---|---|---|
| 0 | 封面与身份声明 | 标题、`as_of`、定级、`baseline_version`、**免责 D1 首行** | 是 |
| 1 | 执行摘要 | 一句话结论句、覆盖数字、置信度 + 3 条依据、Top gaps、行动项 | 是 |
| 2 | 范围与方法 | 边界、数据源、条款表版本、已知限制（含 DEGRADED 横幅） | 脱敏后 |
| 3 | 覆盖总览 | 判定 × 数量（由 `matrix.json` 全量聚合，禁止手写） | 是 |
| 4 | 条款级矩阵 | 见 §4 列定义；含证据 ID，属内部件 | 内部（含证据 ID） |
| 5 | 差距与整改建议 | 按 影响 × 可整改性 排序；正文 Top 20，全量 `matrix.csv` | 脱敏后 |
| 6 | 责任划分 | `customer` / `alibaba-cloud` / `shared` 条款数汇总 | 是 |
| 7 | 管理要求清单 | 引用 `management-checklist.*`；用词见 [management-requirements-checklist.md](management-requirements-checklist.md) | 视材料 |
| 8 | 附录 A–F | A 证据清单 · B NA 清单 · C 未覆盖清单 · D 后续步骤 · E 运行元数据（含 `baseline_version`、`compilation-decisions.decision_id`）· F 术语表 + 免责 D1–D5 | 部分 |

骨架（渲染器实际输出的顺序）：

```text
# <system_name> 等保（MLPS 2.0）预评估报告
> 生成时间 as_of: <as_of> · 定级: 第<level>级 · 基线: <baseline_version>
<D1>
## 1. 执行摘要
## 2. 范围与方法
## 3. 覆盖总览
## 4. 条款级矩阵
## 5. 差距与整改建议
## 6. 责任划分
## 7. 管理要求清单
## 8. 附录（### 免责声明 + 尾句）
```

## 2. 执行摘要句模板

规范句（SPEC §9.3）：

```text
在 <边界> 与 <as_of> 下，<系统>（第N级）适用条款 <b> 条，已覆盖 <a> 条；其中 符合 <c> / 部分符合 <d> / 不符合 <e> / 未验证 <f>。预评估意见：<具备/尚不具备> 提交第三方测评的条件。
```

当前渲染器输出的相邻两段（`<b>` = `N_A` 非 na 项数，`<a>` = `round(evidence_coverage_ratio × N_A)`）：

```text
在 `<scope_summary>` 与 `<as_of>` 下，适用条款 <b> 条，已覆盖 <a> 条；其中符合 <c> / 部分符合 <d> / 不符合 <e> / 未验证 <f>。
预评估意见：<conclusion>。符合率口径（含校准项）: <official_style_score>；技术范围分: <technical_scope_score>；置信度: <confidence_band>。
```

规则：

1. `<conclusion>` 只能取 `符合 / 基本符合 / 基本符合（暂定） / 不符合 / 证据不足，无法给出结论 / insufficient_scope`，由 `score()` 按 SPEC §7.5 顺序合成，**禁止手写**。
2. 数字必须与矩阵逐行对账：摘要计数来自 `matrix.json.counts`，矩阵缺 `counts` 时才回退 `score.json.counts`。
3. 置信度只写 `high / medium / low` + 3 条依据，**不写百分比**。
4. 禁用措辞：`通过测评`、`达到 N 级要求`、`符合性结论`（`gcl_validate.py` 的 `AN-07` 会拦截；否定式免责句放行）。
5. 尾句逐字固定：`本报告为预评估/自评估，不是等保测评报告。`

## 3. 免责声明 D1–D5（逐字复现，不得改写）

渲染器 `_DISCLAIMERS` 的事实文本（报告 §8 按此顺序输出）：

```text
D1 自动化只读预评估，不构成 GB/T 22239-2019 符合性测评结论；正式报告只能由有资质测评机构出具。
D2 Config 等保预检包只覆盖部分条款，规则"合规"仅指符合规则定义本身；线下资产未纳入。
D3 数据为 as_of 快照；Config 有 10 分钟采集窗口，不构成逐次变更取证。
D4 责任方为技术建议，不构成法律意见，不替代合同/SLA；不适用需客户确认。
D5 平台侧材料以公开合规页为准；未取得材料时标为未验证，不冒充不适用。
```

| 项 | 位置 | 校验 |
|---|---|---|
| D1 | 封面首行 + §8 免责清单 + 页脚 | 报告中 `D1` 出现 ≥ 2 次；缺一即展示缺陷 |
| D2 | §8 | Config 证据存在时必现 |
| D3 | §8 | `as_of` 必现 |
| D4 | §8 | 存在 `na` 判定时必现 |
| D5 | §8 | 存在 `owner=alibaba-cloud` 条目时必现 |
| 尾句 | 报告最后一行 | 逐字等于 `本报告为预评估/自评估，不是等保测评报告。` |

> D4 把「不构成法律意见」并入免责段，D5 承载平台侧材料口径；两段语义与 SPEC §9.4 一致，措辞以渲染器为准（渲染器是唯一事实源，改文案必须同时改 `_DISCLAIMERS`）。

## 4. 条款矩阵列

规范 8 列（SPEC §9.2）：

| 列 | 约束 |
|---|---|
| 条款号 | 必须查表（registry），**禁止模式推导** |
| 摘要 | ≤ 60 字，转述不抄原文 |
| 判定 | 符合 / 部分符合 / 不符合 / 不适用 / 未验证；**不得**把 Config 的 `COMPLIANT` 直接当本列值 |
| 覆盖 | 完整 / 部分 / 无 / 不适用 |
| 证据ID | `EV-xxxx`，无则 `—` |
| 差距 | ≤ 120 字 |
| 整改建议 | ≤ 120 字，动作 + 验证方式 |
| 责任方 | `customer` / `alibaba-cloud` / `shared` |

展示映射（固定，不可另造词）：

| 内部枚举 | 判定列 | 内部 `coverage` | 覆盖列 |
|---|---|---|---|
| `pass` | 符合 | `evidenced` | 完整 |
| `partial` | 部分符合 | `partial` | 部分 |
| `fail` | 不符合 | `unevidenced` | 无 |
| `na` | 不适用 | `na` | 不适用 |
| `unknown` | 未验证 | — | — |

当前 `render` 输出的矩阵是上述 8 列的 7 列子集，且判定/覆盖列打印**原始枚举**：

```text
| 条款号 | 判定 | 覆盖率 | 证据ID | 差距 | 整改建议 | 责任方 |
```

对外的 `matrix.csv` / `matrix.xlsx` 与正文矩阵必须套用上面的展示映射；未套用即视为展示缺陷
（记入 `TODO.md`，不得在报告里同时出现两套词）。完整性规则（缺一即 FAIL）：

| # | 规则 |
|---|---|
| R1 | `覆盖=无` ⇒ `判定=未验证` |
| R2 | `不适用` 必须有 `na_justification`（理由码 + 文本 + 批准人） |
| R3 | `符合` 至少一条可核验证据（客户口述不算） |
| R4 | 一条证据可支撑多条款，但必须记录映射理由 |
| R5 | `mapping_strength=partial` 时 ≤ 部分符合；`full` 判符合必须给理由与审批人（`INV-13`） |
| R6 | 条款全文不进矩阵（外链 PDF） |

## 5. 产物与分享分级

| 产物 | 默认 | 可外发 | 说明 |
|---|---|---|---|
| `report.public.md` | 内部 | **是** | `redact_public` 把 AK/实例 ID/VPC/VSW/SG/16 位账号及密钥模式替换为 `[REDACTED]` |
| `report.md` | 内部 | 否 | 全量，含证据 ID 与仓库内路径 |
| `matrix.csv` / `matrix.json` / `matrix.xlsx` | 内部 | 否 | 含条款级判定与证据 ID |
| `evidence/*`（含 `payload` / `params` / `index.jsonl`） | 内部 | 否 | 原始响应，含资源标识 |
| `intake.yaml` / `assessment.json` / `scope.json` | 内部 | 否 | 账号、区域、边界参数 |
| `redaction-map.json` | 内部 | **禁止外发** | 反向可还原资源标识 |
| `run.log` / `audit/gcl-*.json` | 内部 | 否 | 运行与 GCL 证据 |
| `manifest.public.json` | 内部 | **是** | 仅 `assessment_id`/`as_of`/`level`/`baseline_version`/`controls[{control_id,verdict}]`/`evidence[{evidence_id,type,collected_at,sha256,control_ids}]`，无资源 ID、无路径 |
| 脱敏后的 `docx` / `pdf` | 内部 | 是（人工确认后） | 必须由 `report.public.md` 派生，不得由 `report.md` 直接转 |

外发 = 脱敏 + 人工确认 + 只发上表「可外发=是」的产物。默认全部内部。

### 5.1 脱敏与转换

| 项 | 契约 |
|---|---|
| 脱敏模式 | `LTAI[0-9A-Za-z]{12,}`、`AKIA[0-9A-Z]{16}`、`sk-[A-Za-z0-9]{20,}`、`access_key_secret=...`、`i-/vpc-/vsw-/sg-<id>`、`\b\d{16}\b`（账号） |
| 校验 | `report.public.md` 与 `manifest.public.json` 命中上述模式 = 0；命中 `evidence/` 路径 = 0 |
| 转换 | `docx`（pandoc 或 python-docx）/ `xlsx`（openpyxl）/ `pdf`（pandoc + xelatex + CJK 字体）；原生产物先落盘 |
| `conversions.json` | 每次转换一条：`{source, source_sha256, target, tool, tool_version, at, status}`；失败记 `status=failed` 并标 DEGRADED |
| 命名 | `mlps-<system_slug>-L<level>-<as_of>-<session8>.<ext>` |

## 6. 报告的硬约束

| # | 约束 | 例子 |
|---|---|---|
| T1 | 分数旁必须同时给 `evidence_coverage_ratio`、`unknown_ratio`、`score_interval` | 单独一个 `92%` 是违规展示 |
| T2 | `insufficient_scope` 时不出百分比 | `N_A=0` 只写「适用条款为 0，无法给出符合率」 |
| T3 | 带未知永不宣称「符合」 | `unknown_ratio > 5%` ⇒ `基本符合（暂定）` |
| T4 | 高风险否决优先于分数 | 高风险 `fail ≥ 1` ⇒ `不符合`，即使分数 > 90 |
| T5 | DEGRADED 运行必须首页横幅 + `manifest` 标 degraded + 置信度下调 | 缺 SAS 证据面时不得静默 |
