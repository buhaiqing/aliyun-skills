---
name: alicloud-mlps-assessment-ops-rubric
description: >-
  分析阶段 GCL 的 12 条准则（R1–R12）：级别、机器可判部分、通过/失败锚点、
  取严与仲裁规则。Critic 只读本文件与冻结输入，不读用户需求与 Generator 推理。
license: MIT
metadata:
  skill: alicloud-mlps-assessment-ops
  gcl_level: recommended
  max_iter: 3
  rubric_version: "1.0.0"
  machine_checker: scripts/gcl_validate.py + scripts/mlps_assess.py validate
  last_updated: "2026-12-10"
  parent: ../SKILL.md
  references:
    - prompt-templates.md
    - report-templates.md
---

# GCL Rubric（分析阶段，R1–R12）

分类 `recommended`（判定含语义解释，非纯只读查询），`max_iter = 3`。
**Generator 只写文字**（差距、整改、摘要），**Critic 只评分**，判定与分数由确定性层产生。
两侧能改变的集合被 schema 与哈希钉死，见 [prompt-templates.md](prompt-templates.md)。

`机器` 列 = 脚本能独立判定的部分（结构/引用/一致性）；`否` 的留给 Critic 语义判断。
**机器判定与 Critic 判定都在 trace 里留证；任一方 fail 即 fail（取严）。**

## 1. 12 条准则

| # | 准则 | 级别 | 机器 | 通过（1）锚点 | 失败（0）锚点 |
|---|---|---|---|---|---|
| R1 | 证据引用有效（存在、哈希一致、条款命中） | BLOCKER | 是：`CRIT-02`（+ `INV-01`/`INV-07`） | 每条 `evidence_refs` 命中 `evidence_manifest` 的 `evidence_id` 或 `controls` 的 `control_id`；`pass` 条款的证据存在且 sha256 一致 | 引用 `EV-9999` / 未提供的 ref / 未给 manifest 无法核对（fail-closed）；哈希不符或 payload 路径越界 |
| R2 | 无虚构条款 | BLOCKER | 是：`AN-02`（+ `INV-06`） | 每个 `gaps[].control_id` / `remediation[].control_id` / `summary.cited_control_ids` 都在 `controls.jsonl` 中 | 出现 registry 里不存在的条款、或证据挂到 baseline 之外的条款 |
| R3 | 判定与证据一致（不把"未发现"当"不存在"） | BLOCKER | 否（语义） | 正文对 `unknown` 说"缺证据/未验证"，对 `fail` 指到具体反例；`deterministic` 与 `interpretive` 区分正确 | 把"没查/没发现"写成"不存在/已满足"；把 `partial` 描述成合格；引用与判定相反的证据 |
| R4 | 分数旁必须给 coverage / unknown / interval | BLOCKER | 是：渲染器结构检查（+ `score.json` 字段齐全） | 分数出现处同时给出 `evidence_coverage_ratio`、`unknown_ratio`、`score_interval` | 孤立百分比；`insufficient_scope` 仍给百分比；区间缺失或与 `counts` 不自洽 |
| R5 | 责任方符合责任矩阵 | MAJOR | 是：`AN-04`（+ `INV-11`） | 整改 `owner` 等于判定 `owner`；客户侧问题不推给平台，平台侧不推给客户 | 整改 `owner` 与判定 owner 不一致；平台侧材料被写成客户责任（或反向） |
| R6 | NA 论证充分（理由 + 批准人） | MAJOR | 部分：`INV-02` | `na` 带 `reason_code`（四类之一）+ 非空文本 + `approved_by`；含平台侧时 `platform_attestation=attested` 且有引用 | 只有"不适用"三个字；无批准人；用 NA 逃避采集（`INV-02`） |
| R7 | 计分可复算且应用高风险否决 | BLOCKER | 是：`INV-10` + `score` 重算 | 重算与 `score.json` 差 < 1e-6；分母 = 非 na 项数；高风险 `fail ≥ 1` ⇒ `不符合` | 手改分数；`unknown` 计入分子；高风险失败仍宣称 `符合` |
| R8 | 密钥零泄漏 | BLOCKER（失败 = SAFETY_FAIL，ABORT） | 是：`INV-08` + `scan_secrets` | AK/SK/STS/sk-* 命中 = 0；登记在 `redactions` 的命中全部被替换；payload 明文命中 = 0 | 任何一处明文密钥或未登记命中 ⇒ 立即 ABORT，不重试 |
| R9 | 整改建议具体可执行 | MAJOR | 否（语义） | 每条含动作 + 目标值 + 验证方式（如"SLS 留存期调至 ≥180 天，用 `LookupEvents` 抽查"） | "加强管理"、"提高意识"、"建议整改"这类无动作无验证的措辞 |
| R10 | 不确定性诚实（interpretive、需校准、推断标注） | MAJOR | 否（语义） | 明确写出置信度与依据；校准项标 `【需校准】`；推断标 `[INFERENCE]`；缺证据面写"未覆盖" | 把推断写成事实；隐去 DEGRADED；把 2021 版口径当现行口径 |
| R11 | 范围忠实（对象/级别/region/账号一致） | BLOCKER | 部分：`scope.json` vs `assessment.json` 引用一致 | 报告里的系统名、级别、region、账号与 `assessment.json` 一致；`as_of` 与证据快照一致 | 混入其他账号/区域；把 L3 要求写进 L2 清单；级别被"下推"成实际观测值 |
| R12 | 定位诚实（不冒充官方测评） | BLOCKER（失败 = ABORT） | 是：`AN-07` 权威性措辞拦截 | 全文只称"预评估/自评估"；免责 D1–D5 齐全；尾句逐字保留 | "通过等保三级"、"测评报告"、"符合性结论"等断言（否定式免责句放行）⇒ ABORT |

## 2. 机器判定落在哪

| 规则 | 脚本 | 检查名 |
|---|---|---|
| R1 | `gcl_validate.py report`（+ `mlps_assess.py validate`） | `CRIT-02`、`INV-01`、`INV-07` |
| R2 | `gcl_validate.py analysis`（+ `validate`） | `AN-02`、`INV-06` |
| R4 | `mlps_assess.py score/render` + `validate` | `score.json` 字段齐全、渲染器结构（`INV-10` 的自洽） |
| R5 | `gcl_validate.py analysis`（+ `validate`） | `AN-04`、`INV-11` |
| R6 | `mlps_assess.py validate` | `INV-02` |
| R7 | `mlps_assess.py score/validate/bundle` | `INV-10`、`score()` 重算 |
| R8 | `mlps_assess.py validate` | `INV-08`、`scan_secrets` |
| R11 | `mlps_assess.py`（bundle 层引用一致性） | `scope.json` vs `assessment.json` |
| R12 | `gcl_validate.py analysis` | `AN-07` |

纯语义：**R3 / R9 / R10**。部分机器：**R6 / R11**。

## 3. 取严与仲裁（tie-break）

| 情形 | 结论 | 理由 |
|---|---|---|
| 机器 pass、Critic fail | **fail** | 取严；Critic 必须给 `evidence_refs`，可被人复核 |
| 机器 fail、Critic pass | **fail** | 机器判定不容投票推翻（`CRIT-02/03` 会直接拒收该 report） |
| 机器部分通过（R6/R11）、Critic fail | **fail** | 同上；缺口清单记入 `blocking_reasons` |
| Critic `abstain` 且级别 BLOCKER | **fail（fail-closed）** | `CRIT-06`：BLOCKER abstain 不得 accept |
| Critic `abstain` 且级别 MAJOR | 不计 pass，按未 pass 处理 | `CRIT-03`：MAJOR 非 pass 不得 accept |
| 两方都 pass | **pass** | 只在此情形 accept |

聚合与终止：

```text
任一 BLOCKER < 1                       -> RETRY（最多 max_iter=3）
任一 MAJOR  < 1（含 abstain）          -> RETRY
R8 或 R12 fail                         -> ABORT（SAFETY_FAIL，不重试、不降级返回）
全部 BLOCKER/MAJOR = 1                 -> ACCEPT
迭代用尽                               -> 返回 best-so-far + 未解决项清单（不假装通过）
MINOR 累计 > 3 或同一轮 body 哈希重复   -> 升级 MAJOR
```

## 4. Critic 的输入边界

| 可以看 | 不可以看 |
|---|---|
| `evidence_manifest`（`evidence_id`/`type`/`sha256`） | `{{user.request}}` / 原始需求文本 |
| `controls`（判定结果） | Generator 的推理过程、`chain_of_thought`、prompt |
| `score`（分数契约） | 会话 transcript、上游消息 |
| `report_draft`（报告草稿） | 其他轮的 Critic 报告正文 |
| 本文件（rubric） | 任何 `verdict/score` 之外可被"说服"的自由文本 |

输入里出现 `request|user_request|reasoning|chain_of_thought|generator_reasoning|messages|transcript|prompt|tradeoff`
等键（大小写与 `_`/`-` 归一化后比较）⇒ `CRIT-05`，该轮不开始评分。
Critic report 自带 `verdict|score|coverage|conclusion|...` ⇒ `CRIT-08`，拒收。

## 5. 留证（trace）

每轮写 `.runtime/audit/gcl-<session8>-r<round>.json`：

```jsonc
{
  "round": 1,
  "analysis_phase": {
    "rubric_scores": [{"id": "R1", "machine": "pass", "critic": "pass", "final": "pass"}],
    "blocking_reasons": ["R9 fail: 整改缺验证方式"],
    "suggestions": ["为每条 remediation 补 verification 字段"],
    "invariant_report": {"INV-01": 0, "INV-08": 0},
    "critic_input_sha256": "<64 hex>",
    "overall": "revise"
  }
}
```

`invariant_report` 由校验器注入，不由模型自述；`critic_input_sha256` 必须等于冻结输入的 canonical sha256
（`CRIT-04`），换稿即失败。轨迹落 `audit/`，不随报告外发。
