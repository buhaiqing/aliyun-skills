<!-- markdownlint-disable MD003 MD013 MD022 MD024 MD034 MD041 MD060 -->

# Coverage & Scoring — 三维记账、双口径、结论与置信带

计分只有一个实现：`scripts/mlps_assess.py score`（纯函数）。本文件与
`score.json` 的字段逐项对应；任何数字都必须能由 `controls.jsonl` 复算（INV-10，容差 1e-6）。

## 1. 三个正交维度（不得混用）

| 维度 | 取值 | 回答的问题 | 载体 |
|---|---|---|---|
| `coverage` | `evidenced` / `partial` / `unevidenced`（NA 记录为 `na`） | 证据覆盖到条款的什么程度 | `controls.jsonl` |
| `evidence_path` | `automated` / `semi_automated` / `manual` / `none` | 用什么方式取的证 | 报告第 3 章按域汇总 |
| `verdict` | `pass` / `partial` / `fail` / `na` / `unknown` | 条款是否满足 | `controls.jsonl` |

三者**不能互相推导**：`automated` 也可能 `unevidenced`（规则没跑）；`evidenced` 也可能是 `fail`。
`coverage` 是**状态枚举**；`evidence_coverage_ratio` 是**比例**。名字不同、层级不同，不得互换。

## 2. 覆盖台账（必报，不许只报一个数）

每个域与总体必须同时给出：

| 字段 | 含义 |
|---|---|
| `N_total` | 该域控制项总数 |
| `N_na` | 不适用项数，**按 `reason_code` 分列** |
| `N_effective` | `N_A` = 非 `na` 项数（判定分母） |
| `N_auto` / `N_semi` / `N_manual` / `N_none` | 四条证据路径各自数量 |
| 取证路径覆盖率 | 已取证路径项 / `N_A` |
| 机器判定率 | 有效项中 `confidence=deterministic` 的计数 / `N_A`（`na` 不计分子） |

**禁止输出单一"合规率"。** 任何符合率必须配三段式：判定分布 / 有效分母 / 覆盖构成。
`N_na` 的分列同时是 NA 告警的输入（>30% 置顶 `[WARN]`，只统计三类理由）。

## 3. 两个计分口径（同页并列，不可互替）

| 口径 | 字段 | 分母范围 | 用途 |
|---|---|---|---|
| 官方风格主口径 | `official_style_score` | 全部适用控制项：技术 + 云扩展 + 管理 | 与官方模板可比，含校准项角标 |
| 技术子口径 | `technical_scope_score` | `BND` / `NET` / `CMP` / `CTR` / `CLOUD` | 看"云上技术面"现状 |

- 管理材料未提供时，管理条款记 `unknown`：**进分母、不进分子**；不是 NA、不是 fail。
- `PHY` 走平台材料，不进入技术子口径（它进主口径，作为 `na(delegated_to_provider)` 或 `unknown` 呈现）。
- 管理清单（`management-checklist.*`）只提供材料级细节，**不改变**这两个口径。
- 报告必须写明两个口径不可互相替代；禁止只给技术子口径当作"等保结论"。

## 4. 公式（SPEC §7.5，逐字）

```text
official_style_score    = P / N_A * 100
score_interval          = [P / N_A * 100, (P + U) / N_A * 100]
evidence_coverage_ratio = C_ev / N_A
unknown_ratio           = U / N_A
partial_ratio           = Pc / N_A
high_risk_flags         = 高风险且 verdict ∈ {fail, partial, unknown}
confidence_band         = f(evidence_coverage_ratio, unknown_ratio, deterministic_share)
conclusion              = g(official_style_score, evidence_coverage_ratio, high_risk_flags)
```

| 符号 | 含义 |
|---|---|
| `P` | `pass` 计数（分子） |
| `Pc` | `partial` 计数 |
| `F` | `fail` 计数 |
| `U` | `unknown` 计数 |
| `C_ev` | 有效项中 `coverage=evidenced` 的计数 |
| `N_A` | 非 `na` 项数 = `P + Pc + F + U` |

`score.json` 同时写：`official_style_score`、`technical_scope_score`、`score_interval`、
`evidence_coverage_ratio`、`unknown_ratio`、`partial_ratio`、`deterministic_share`、
`high_risk_flags`、`confidence_band`、`conclusion`、`counts`（含 `effective` 与 `na`）。
`deterministic_share` = `verdict != na` 且 `confidence=deterministic` 的项数 / `N_A`；`na` 行即使带 `confidence=deterministic` 也不计入分子。

`score_interval` 是**乐观上界**：把全部 `unknown` 当成会变成 `pass`。报告必须并列基数与区间，
单点值不得脱离区间单独呈现。`N_A = 0` 时不出任何百分比（字段为 `null`）。

## 5. 结论合成（按序命中，先命中先定）

| # | 条件 | 结论 |
|---|---|---|
| 1 | `N_A = 0` | `insufficient_scope` |
| 1b | `evidence_coverage_ratio = 0` ∧ `unknown_ratio = 1` | `证据不足，无法给出结论` |
| 2 | 高风险项中 `verdict=fail` 的数量 ≥ 1 | `不符合` |
| 3 | `official_style_score < 60` | `不符合` |
| 4 | `60 ≤ official_style_score ≤ 90` | `基本符合` |
| 5 | `score > 90` 且 `high_risk_flags` 非空 | `基本符合` |
| 6 | `score > 90` 且 `unknown_ratio > 5%` | `基本符合（暂定）` |
| 7 | 其余 | `符合` |

要点：

- 60 与 90 **都归 `基本符合`**（边界包含在内）；只有 `>90` 才可能 `符合`。
- 高风险 `fail` 一票否决，优先级高于分数（95 分也可能 `不符合`）。
- 有未知时官方模板会直接宣称"符合"；本 skill 更保守：`unknown_ratio > 5%` 降为 `（暂定）`。
- 结论是**预评估意见**，不是测评结论；尾句固定 `本报告为预评估/自评估，不是等保测评报告。`

## 6. 置信带（设计参数，LOW 时只给区间与未知清单）

| 带 | 条件（全部满足） |
|---|---|
| `high` | `evidence_coverage_ratio ≥ 0.85` ∧ `unknown_ratio ≤ 0.05` ∧ `deterministic_share ≥ 0.70` |
| `medium` | 不满足 high，且 `evidence_coverage_ratio ≥ 0.60` |
| `low` | `evidence_coverage_ratio < 0.60` |

`high` 的三个条件缺一不可：高覆盖但一半判定靠人工，就不是 high。
`low` 时报告**只**给区间与未知清单，不给单点叙事，并下调建议强度。
`coverage_limited=true`（DEGRADED 采集）时置信带不得为 `high`。

## 7. 边界算例（可手算复核）

**算例 A — 恰好 90（`N_A=100`，`P=90`，`F=10`，`U=0`）**

```text
official_style_score = 90 / 100 * 100      = 90.00
score_interval       = [90.00, (90+0)/100*100] = [90.00, 90.00]
unknown_ratio        = 0.00        → 结论走第 4 条
conclusion           = 基本符合      （90 是闭区间上界，不给"符合"）
```

**算例 B — 恰好 60（`N_A=100`，`P=60`，`F=40`）**

```text
official_style_score = 60.00  → 60 ≤ 60 ≤ 90 → conclusion = 基本符合
同一口径下 P=599、N_A=1000 → 59.90 < 60 → conclusion = 不符合
```

**算例 C — 刚过 90（`N_A=1000`，`P=901`，`F=99`，`U=0`，无高风险）**

```text
official_style_score = 90.10
high_risk_flags = []  ∧  unknown_ratio = 0.00
conclusion = 符合
```

**算例 D — 高分被高风险否决（`N_A=100`，`P=95`，`F=5`，其中 1 项 `risk_class=high`）**

```text
official_style_score = 95.00
step 2 先命中：high_risk_fails = 1 → conclusion = 不符合
```

**算例 E — 高覆盖但有未知（`N_A=1000`，`P=940`，`U=60`，`F=0`）**

```text
official_style_score = 94.00
score_interval       = [94.00, 100.00]
unknown_ratio        = 0.06 > 0.05
conclusion           = 基本符合（暂定）
```

**算例 F — 全 NA（`N_total=120`，`N_na=120`）**

```text
N_A = 0 → official_style_score = null、score_interval = null
evidence_coverage_ratio = 0.0、confidence_band = low
conclusion = insufficient_scope
报告仍须给：NA 分列（4 类 reason_code）、平台 attestation 单列、未覆盖清单
```

**算例 G — NA 不进分母（`N_total=140`，`N_na=40`，`P=72`，`F=28`）**

```text
N_A = 140 - 40 = 100
official_style_score = 72 / 100 * 100 = 72.00 → 基本符合
若误把 140 当分母：51.43 → 不符合（这是典型的分母错误，INV-04/INV-10 会拦住）
```

## 8. 复算与校验

```bash
# 只凭 bundle 重算，不调云、不需要凭证（G6 离线再分析）
python3 scripts/mlps_assess.py bundle --from-bundle .runtime/sessions/{{env.ASSESSMENT_SESSION_ID}}

# 逐条不变量（含 INV-10 分数可复算）
python3 scripts/mlps_assess.py validate --bundle .runtime/sessions/{{env.ASSESSMENT_SESSION_ID}}
```

- `bundle` 输出 `{"recomputed": true, "violations": []}` 才允许出报告。
- 分数、分母、矩阵计数必须由 `score.json` / `matrix.json` 全量聚合生成，**禁止手写**。
- `unknown` 计入分母、不计入分子；把 `unknown` 折进分子属于 INV-04 违例。
