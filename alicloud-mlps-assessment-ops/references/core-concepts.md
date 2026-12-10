<!-- markdownlint-disable MD003 MD013 MD022 MD024 MD034 MD041 MD060 -->

# Core Concepts — 等保 2.0 / MLPS 预评估（GB/T 22239-2019）

本文件定义全 skill 共用的术语与边界。所有 references 与 `SKILL.md` 使用下表的固定英文名；
**同一个概念只允许一个名字**，改名即破坏判定、计分与报告的可复核性。

## 这个 skill 是什么

对**客户书面申报的定级对象**做等保 2.0 预评估：只读取证 → 逐条款确定性判定 → GCL 解释层写差距与整改建议 → 渲染自评估报告与证据包。

四层结构（LLM 只能在解释层动手）：

```text
证据层   evidence/*.json          只读事实：API 响应 / Config 规则结果 / 文档 span / 访谈
   │
判定层   mlps_assess.py judge     纯函数：evidence_spec × claims → verdict（LLM 不得改写）
计分层   mlps_assess.py score     纯函数：counts → official_style_score + 双口径 + 结论
   │
解释层   GCL Generator            只写 gap / remediation / 摘要（critic 盲评 R1–R12）
   │
呈现层   mlps_assess.py render    模板渲染；分数与覆盖数一律取自 score.json / matrix.json
```

## 它不是什么（N1–N7，不可漂移）

| # | 不做 | 我们做什么 |
|---|---|---|
| **N1** | 不定级、不代办备案 | 只接收客户书面申报的等级与对象；只核对定级/备案**证据是否齐全** |
| **N2** | 不出密码合规结论（密评） | 密码条款只归集证据、提示差距，结论注明需密评支撑 |
| **N3** | 不替代测评机构 | 预评估 + 差距分析 + 证据包 |
| **N4** | 不做渗透测试/漏洞利用 | 只读取现有扫描与基线结果（如云安全中心） |
| **N5** | 不实施整改 | 只给建议与责任方；修复动作是写操作，默认不做 |
| **N6** | 不评估非云扩展场景 | 移动互联/物联网/工控/大数据：reserved，报告显式声明未纳入 |
| **N7** | 不做组织级认证（ISO 27001 / SOC2） | 仅把它们当平台侧证据素材引用 |

对应用户可见的三条硬约束：

- 报告尾句逐字固定 `本报告为预评估/自评估，不是等保测评报告。`；禁止"通过测评""达到 N 级要求"。
- 禁单一"合规率"：任何符合率必须同时给**判定分布 / 有效分母 / 覆盖构成**。
- `unknown` 是一等公民：没证据就是 `unknown`，不得写成 `na`，也不得写进分子。

## 术语表（固定英文名）

| 中文 | 固定英文 | 取值 / 载体 | 定义 |
|---|---|---|---|
| 定级对象 | **classified object** | `assessment.json.object_scope` | 客户书面申报的业务系统及其边界；名称即报告标题来源 |
| 边界 | **boundary** | `scope.json` | 归一化后的账号 / 地域 / VPC / 资源组 / 标签 / 显式 include·exclude；**资源数不是覆盖分母** |
| 级别声明 | **declared level** | `assessment.json.declared_level` ∈ `2,3` | 客户书面申报值；绝不由资源特征推断，缺失即 HALT；4 级拒绝并说明 |
| 要求集 | **requirement set** | `L2-GENERAL` / `L2-CLOUD` / `L3-GENERAL` / `L3-CLOUD` | 第 7.1/7.2/8.1/8.2 章；详见 [mlps-control-model.md](mlps-control-model.md) |
| 条款 | **clause** | `clause_id` 如 `8.1.7.2` | 标准中的子条款编号；只来自 registry |
| 控制项 | **control** | `control_id` / `canonical_ref` | 最细**可判定单位** = 条目（item）；单句条款时 item = clause |
| 规范引用 | **canonical_ref** | `GB/T 22239-2019:8.1.4.9.a` | 报告与 trace 的唯一引用串；必须命中 registry，否则 `REGISTRY_MISS` |
| 分项 | **sub-item** | `required_sub_items`（条款分母）/ `sub_items`（证据申报） | 条款内的 a)/b)/c)；分母抄自标准原文，不得由证据反推 |
| 证据 | **evidence** | `evidence/EV-*.json` + `evidence/index.jsonl` | 一次可复算的观测（API 响应、规则结果、文档、访谈、日志样本、扫描报告、截图）；见 [evidence-mapping.md](evidence-mapping.md) |
| 覆盖状态 | **coverage** | `evidenced` / `partial` / `unevidenced`（NA 记录为 `na`） | 证据对条款的覆盖程度；**状态枚举**，不是比例 |
| 证据路径 | **evidence_path** | `automated` / `semi_automated` / `manual` / `none` | 取证方式；与 coverage、verdict **正交** |
| 判定 | **verdict** | `pass` / `partial` / `fail` / `na` / `unknown` | 由 `mlps_assess.py judge` 依证据规则产出；LLM 不得改 |
| 差距 | **gap** | `controls.jsonl` → `gap` | 未满足的具体要求；`partial`/`fail` 必填（INV-11） |
| 整改建议 | **remediation** | `remediation: {action, owner, effort, references}` | 可执行动作 + 目标值 + 责任方 + 参考 |
| 责任方 | **owner** | `customer` / `alibaba-cloud` / `shared` | 谁对该条款负责举证与整改；`shared` 必须拆双方动作与证据 |
| 平台举证 | **platform attestation** | `platform_attestation` ∈ `attested` / `unverified` / `null` + `platform_evidence_ref` | 平台侧条款的第三方材料凭证（名称 / 来源 / 有效期） |
| 基线版本 | **baseline_version** | `baseline.json` 前 12 位 sha256 | registry + families + patches + evidence-map + owner-rules + verdict-rules 的指纹 |
| 覆盖比例 | **evidence_coverage_ratio** | `score.json` 的 0–1 小数 | 计分侧比例（`C_ev / N_A`）；**不得**与枚举 `coverage` 混写 |
| 置信度 | **confidence** | `deterministic` / `interpretive`；报告写 `high`/`medium`/`low` | 单个判定的可复算程度 vs 报告的整带置信度；两者不同层 |

## 两个最容易犯的混用

| 陷阱 | 正确写法 |
|---|---|
| 把 Config 规则的 `COMPLIANT` 当"符合" | 规则结论只是证据；判定由 `evidence_spec.predicate` 复算 + `mapping_strength` 封顶决定（见 [evidence-mapping.md](evidence-mapping.md)） |
| 把 `coverage`（枚举）与 `evidence_coverage_ratio`（比例）混写 | 控制结果里写 `coverage=evidenced`；计分里写 `evidence_coverage_ratio=0.86` |
| 把"证据取不到"写成 NA | 那是 `unknown` + gap；NA 只允许四种 `reason_code`（见 [mlps-control-model.md](mlps-control-model.md)） |
| 分母手写 / 抽样缩小范围 | 分母 = 非 `na` 条款数，由 `score.json.counts` 聚合；>5000 资源时建议按边界拆分，不抽样 |

## 概念落到哪个文件

| 概念 | 权威载体 | 说明 |
|---|---|---|
| 条款、域、family、责任方、NA 规则 | `references/data/index.json`（由 `clause-registry.yml` + `families.yml` + `patches/*.yml` + `rules/*.yml` 构建） | 运行时**只读** `index.json` |
| 证据 schema、TTL、映射强度、span 溯源 | [evidence-mapping.md](evidence-mapping.md) | 采集与校验的唯一说明 |
| 计分公式、结论顺序、置信带 | [coverage-scoring.md](coverage-scoring.md) | 与 `mlps_assess.score` 一一对应 |
| 前置检查、intake、边界解析、五阶段恢复 | [assessment-workflow.md](assessment-workflow.md) | 编排入口 |
| 不变量 INV-01…16 | `scripts/mlps_assess.py validate` + [evidence-mapping.md](evidence-mapping.md) | exit 0 才允许出报告 |
