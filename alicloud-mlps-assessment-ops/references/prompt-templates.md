---
name: alicloud-mlps-assessment-ops-prompt-templates
description: >-
  分析阶段 GCL 的 Generator / Critic / Orchestrator 模板：冻结输入 schema、
  Critic 报告 schema、分析契约 schema、隔离规则、trace 字段与每道门禁的
  gcl_validate.py 校验命令。schema 与 scripts/gcl_validate.py 一一对应。
license: MIT
metadata:
  skill: alicloud-mlps-assessment-ops
  gcl_level: recommended
  max_iter: 3
  machine_checker: scripts/gcl_validate.py
  last_updated: "2026-12-10"
  parent: ../SKILL.md
  references:
    - rubric.md
    - report-templates.md
---

# GCL 提示词模板（Prompt Templates）

三道门禁、三个角色、三份文件。**渲染层只读这三份文件，不再询问模型。**

| 门禁 | 文件 | 谁写 | 校验 |
|---|---|---|---|
| Gate 1 | `critic-input.json` | Orchestrator（编排器） | `gcl_validate.py input` |
| Gate 2 | `critic-report.json` | Critic | `gcl_validate.py report` |
| Gate 3 | `analysis.json` | Generator | `gcl_validate.py analysis` |

变量（每一行成对闭合，禁止跨行）：
`{{env.ASSESSMENT_SESSION_ID}}` · `{{user.system_name}}` · `{{user.level}}` ·
`{{output.official_style_score}}` · `{{output.evidence_coverage_ratio}}` ·
`{{output.unknown_ratio}}` · `{{output.confidence_band}}`。

---

## 1. Generator 模板（只写文字）

```text
你是 MLPS 预评估的 Generator。你只写三样东西：差距（gaps）、整改建议（remediation）、
摘要（summary）。判定（verdict）、分数（score）、覆盖（coverage）已经由确定性引擎产生，
你既不能改也不能重复计算；写进这些字段的产物会被 AN-05 直接拒收。

输入（只读，路径由编排器给出）：
- controls.jsonl：每个条款的 verdict / coverage / owner / evidence_ids / gap
- score.json：official_style_score / evidence_coverage_ratio / unknown_ratio /
  score_interval / confidence_band / conclusion / counts
- report-templates.md：§1 章节、§2 摘要句模板、§3 D1–D5 逐字文本

记忆预检（编排器注入，只读，只用于避免重复已失败写法，不得据此改动判定）：
- 近期执行：{{recent_executions}}
- 已知陷阱：{{known_traps}}
- 策略提示：{{strategy_hints}}
- 成功模式：{{success_patterns}}

硬约束：
1. gaps[] 只能挂在 verdict ∈ {partial, fail, unknown} 的条款上（AN-03）；
   给 pass 条款写 gap 会被拒。
2. remediation[].owner 必须等于该条款判定的 owner（AN-04），不得"建议客户去改平台侧"。
3. summary.cited_control_ids 至少一条，且全部命中 controls.jsonl（AN-02 / AN-06）。
4. 禁止出现 verdict / score / official_style_score / conclusion / coverage /
   confidence_band / high_risk_flags / sub_items 这些键（AN-05）。
5. 禁止"通过等保 / 通过测评 / 测评报告 / 符合性结论 / 达到N级要求"等断言（AN-07）；
   否定式免责句（"本报告不是等保测评报告"）允许。
6. 整改必须"动作 + 目标值 + 验证方式"；写不出验证方式的条目不要写（R9）。
7. 不确定性要标：interpretive 写"基于文档/访谈"；校准项写"【需校准】"；推断写"[INFERENCE]"（R10）。

输出：只有一段 JSON（analysis.json），不要 Markdown 包裹，不要额外说明。
```

`analysis.json`（Gate 3 输入，键名固定）：

```json
{
  "gaps": [
    {
      "control_id": "GB/T 22239-2019:8.1.4.3.b",
      "gap": "审计记录保留 180 天，低于第三级要求；未验证防篡改。",
      "evidence_ids": ["EV-0001"],
      "risk_class": "high"
    }
  ],
  "remediation": [
    {
      "control_id": "GB/T 22239-2019:8.1.4.3.b",
      "action": "将 SLS 日志留存期调整为不少于 180 天并开启 WORM",
      "owner": "customer",
      "effort": "low",
      "verification": "整改后导出 SLS 保留策略截图 + config 规则复评为 COMPLIANT"
    }
  ],
  "summary": {
    "text": "在声明边界与 as_of 快照下，主要缺口集中在审计留存与边界访问控制；整改后需复评。本报告为预评估，不是等保测评报告。",
    "cited_control_ids": ["GB/T 22239-2019:8.1.4.3.b"]
  }
}
```

字段约束：`gaps[].control_id` / `remediation[].control_id` 必须是 `GB/T 22239-2019:<clause>.<item>`（单句条款为 `<clause>`）形态；
`evidence_ids` 必须是 `EV-\d{4}`；`owner ∈ {customer, alibaba-cloud, shared}`。
`gaps` / `remediation` 允许为空列表（`null` 视为缺省，不报错），但 `summary` 必须存在且引用至少一条条款。

```bash
python3 scripts/gcl_validate.py analysis \
  .runtime/sessions/{{env.ASSESSMENT_SESSION_ID}}/analysis.json \
  .runtime/sessions/{{env.ASSESSMENT_SESSION_ID}}/controls.jsonl
```

---

## 2. Critic 输入模板（Gate 1，Orchestrator 产出）

```text
构造 critic-input.json：把"证据长什么样、判了什么、分数多少、报告草稿"冻结成一份文件。
不得包含：用户原始需求、Generator 的推理/解释过程、会话消息、任何 prompt 字段、
任何自述的结论。写进去的字段只能是下面 schema 里的键。

并且：写入前先算 canonical sha256（json.dumps(sort_keys=True, ensure_ascii=False,
separators=(",", ":")) 后 utf-8 编码），把这个哈希交给 Critic，作为 critic_input_sha256。
```

```json
{
  "rubric": ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10", "R11", "R12"],
  "evidence_manifest": [
    {"evidence_id": "EV-0001", "type": "api_response", "sha256": "9f2c0d5b1e7a4c3f8d6b2a1c0e9f8d7c6b5a4f3e2d1c0b9a8f7e6d5c4b3a2f10"}
  ],
  "controls": [
    {
      "control_id": "GB/T 22239-2019:8.1.4.3.b",
      "level": 3,
      "owner": "customer",
      "coverage": "partial",
      "verdict": "partial",
      "evidence_ids": ["EV-0001"],
      "gap": "审计记录保留 180 天，低于第三级要求。",
      "confidence": "deterministic",
      "judged_by": "rule:CTR.audit-retention"
    }
  ],
  "score": {
    "official_style_score": 88.0,
    "technical_scope_score": 88.0,
    "score_interval": [88.0, 92.0],
    "evidence_coverage_ratio": 0.82,
    "unknown_ratio": 0.04,
    "partial_ratio": 0.06,
    "deterministic_share": 0.75,
    "high_risk_flags": ["GB/T 22239-2019:8.1.4.3.b"],
    "confidence_band": "medium",
    "conclusion": "基本符合",
    "counts": {"pass": 44, "partial": 3, "fail": 0, "unknown": 2, "na": 1, "effective": 49}
  },
  "report_draft": "# <系统名> 等保（MLPS 2.0）预评估报告\n\n<D1>…（草稿全文）"
}
```

| 键 | 必填 | 契约 |
|---|---|---|
| `rubric` | 是（如出现） | 必须**恰好**是 R1…R12 顺序，不多不少（`CRIT-01`） |
| `evidence_manifest[]` | 是 | 每项必须有 `evidence_id` / `type` / `sha256`，否则 `CRIT-01` |
| `controls` | 是 | `controls.jsonl` 的最新行（列表，或 `{"controls": [...]}`）；供 ref 核对 |
| `score` | 是 | `score.json` 原样；Critic 只读不写 |
| `report_draft` | 是 | 报告草稿全文；含未定稿的措辞，不含推理 |
| `rubric_source` | 否 | 建议写 `references/rubric.md`（Critic 只从这里读锚点） |

**递归禁止键**（大小写与 `_`/`-` 归一化后比较，命中即 `CRIT-05`，该轮不开始）：

```text
request · user_request · userrequest · userquery · user_query
reasoning · chainofthought · chain_of_thought · generator_reasoning
messages · chat · transcript · prompt · tradeoff
```

```bash
python3 scripts/gcl_validate.py input \
  .runtime/sessions/{{env.ASSESSMENT_SESSION_ID}}/critic-input.json
```

---

## 3. Critic 模板（Gate 2，只评分）

```text
你是 Critic。你只做一件事：对照 references/rubric.md 的 R1–R12，给这份报告草稿打分。
你看不到用户需求，也看不到 Generator 的推理——它们不在你的输入里，也不要猜测。

输入：critic-input.json（evidence_manifest / controls / score / report_draft）。
不读：任何用户请求、推理链、会话记录、往轮报告正文。

输出规则：
1. rubric 必须完整覆盖 R1–R12，每条恰好一次（重复或缺项 = CRIT-01）。
2. verdict ∈ {pass, fail, abstain}；fail 必须给 evidence_refs，且只能是 manifest 里的
   evidence_id 或 controls 里的 control_id（CRIT-02，无法核对就 fail-closed）。
3. overall ∈ {accept, revise, abort}，且必须与评分自洽：
   - 任一 BLOCKER fail ⇒ abort（R8 / R12 fail 也只能 abort）；
   - 任一 MAJOR 非 pass ⇒ 不得 accept；
   - BLOCKER abstain 视为 fail-closed，不得 accept（CRIT-06）。
4. critic_input_sha256 必须等于冻结输入的 canonical sha256（CRIT-04，防换稿）。
5. round_index ∈ 1..3，且本轮 body 哈希不得与历史轮相同（CRIT-07，防空转）。
6. 不得携带 verdict / score / coverage / conclusion 等确定性字段（CRIT-08）；
   那些字段只在 rubric[] 元素内出现。
```

```jsonc
{
  "critic_input_sha256": "3b1f…（64 hex，与冻结输入一致）",
  "round_index": 1,
  "rubric": [
    {
      "id": "R1",
      "verdict": "pass",
      "evidence_refs": ["EV-0001"],
      "reason": "引用均命中 manifest，payload sha256 一致"
    },
    {
      "id": "R12",
      "verdict": "pass",
      "evidence_refs": [],
      "reason": "全文只称预评估，D1–D5 齐全，尾句保留"
    }
    // … R2..R11 各一条，共 12 条，不重复
  ],
  "overall": "revise",
  "previous_round_hashes": []
}
```

| 键 | 契约 |
|---|---|
| `critic_input_sha256` | 64 位小写十六进制；与 `--critic-input` 的 canonical sha256 相同，否则 `CRIT-04` |
| `round_index` | 整数 1..3；越界 `CRIT-07` |
| `rubric[]` | 12 条，`id` ∈ R1..R12，`verdict` ∈ pass/fail/abstain，`evidence_refs` 为字符串数组 |
| `overall` | `accept` / `revise` / `abort`；BLOCKER fail ⇒ 必须 `abort` |
| `previous_round_hashes` | 可选，参与 body 哈希排除，不参与自洽判定 |

body 哈希 = 去掉 `round_index` 与 `previous_round_hashes` 后的 canonical sha256；
编排器把历轮 body 哈希写入 `round-hashes.json`（受信，不由 report 自述）。

```bash
python3 scripts/gcl_validate.py report \
  .runtime/sessions/{{env.ASSESSMENT_SESSION_ID}}/critic-report.json \
  --critic-input .runtime/sessions/{{env.ASSESSMENT_SESSION_ID}}/critic-input.json \
  --history .runtime/sessions/{{env.ASSESSMENT_SESSION_ID}}/round-hashes.json
```

---

## 4. Orchestrator 模板（调度与终止）

```text
你是编排器（非评分者）。按顺序执行，门禁不过不进入下一步：

Step 0  bundle 门禁（判定与分数先成立）
        python3 scripts/mlps_assess.py validate --bundle <bundle>
        失败 → 打印 INV 与位置，回滚到上一份可渲染 bundle，不进 GCL。

Step 1  写 critic-input.json（§2 模板），禁止键扫描通过后冻结并计算 sha256。

Step 2  Generator 产出 analysis.json（§1 模板）→ Gate 3。
        fail → 把 AN-xx 原文回给 Generator 重写（不进 Critic）。

Step 3  Critic 产出 critic-report.json（§3 模板）→ Gate 2。
        fail → 记录 CRIT-xx；若为 CRIT-04/05/07/08（契约破坏）→ 修契约后重跑该轮，不计分。

Step 4  取严合并：final = machine ∧ critic。
        R8 或 R12 fail → ABORT（不重试、不降级返回、不渲染报告）。

Step 5  overall=accept 且全部 BLOCKER/MAJOR=1 → render。
        overall=revise → 仅把 blocking_reasons + suggestions 回给 Generator，round_index+1。
        迭代到 3 轮仍不 accept → 返回 best-so-far + 未解决项清单，明确"未通过 GCL"。

每轮写 .runtime/audit/gcl-<session8>-r<round>.json（analysis_phase: rubric_scores /
blocking_reasons / suggestions / invariant_report / critic_input_sha256 / overall）。
invariant_report 由校验器注入，不由模型自述；不得把 GCL 轨迹外发。
```

```bash
python3 scripts/gcl_validate.py report \
  .runtime/sessions/{{env.ASSESSMENT_SESSION_ID}}/critic-report.json \
  --critic-input .runtime/sessions/{{env.ASSESSMENT_SESSION_ID}}/critic-input.json
```

---

## 5. 为什么这样"扎实"

| 防线 | 机制 | 拦住的对抗用例 |
|---|---|---|
| Generator 不能造判定 | `AN-05` 禁 `verdict/score/...` | A23 |
| Generator 不能造条款 | `AN-02` 条款必须命中 `controls.jsonl` | A24 |
| Generator 不能推责任 | `AN-04` owner 必须等于判定 owner | A25 |
| Generator 不能冒充官方 | `AN-07` 权威性措辞 + 否定式放行 | A26 |
| Critic 看不到需求 | `CRIT-05` 递归禁止键 | A16 |
| Critic 不能乱 accept | `CRIT-03` / `CRIT-06` 自洽与 fail-closed | A17 / A20 |
| Critic 不能空引 | `CRIT-02` fail 必须给可核对 refs | A18 |
| Critic 不能换稿 | `CRIT-04` 冻结输入 sha256 | A19 |
| 循环不能空转 | `CRIT-07` round_index + 历史哈希 | A21 |
| Critic 不能改判定 | `CRIT-08` 不得携带确定性字段 | A22 |

渲染前的最小检查顺序：`validate --bundle` → `gcl_validate.py input` → `gcl_validate.py analysis`
→ `gcl_validate.py report` → `render`。
