# alicloud-mlps-assessment-ops 设计规格（SPEC）

> 状态：**待批准（DRAFT）** · 日期：2026-12-10
> 范围：新 skill 的完整设计。PLAN 与实现不在本文档内。
> 读者：批准者（用户）、实现者、评审者。
> 标记约定：【标准】= GB/T 22239-2019 原文；【设计】= 本 skill 的决定；【推断】= 未核实、需 build 期复核；【需校准】= 官方口径待原文核对。

---

## 1. 意图与为什么

客户在阿里云上运行一个已定级的业务系统，需要在正式等保测评前知道：技术条款覆盖到哪、差距在哪、证据是否齐全、整改先做什么。

本 skill 对**客户书面声明的定级对象**做等保 2.0（MLPS）**预评估/自评估/差距分析**，用只读证据逐条款给出判定，产出可复核、可复现的报告与证据包。

**诚实定位（不可漂移）**：正式测评报告只能由具备资质的测评机构出具。本 skill 的输出永远自称预评估，不出现"测评结论""测评得分""通过测评"等字样。

**为什么现在做**：仓库已有 Config 等保预检合规包（官方托管规则）与 40 个产品的只读 runbook，证据面已经存在；缺的是把它们按等保条款组织起来、逐条判定并披露覆盖率的编排层。

## 2. 目标 / 非目标 / 反目标

### 2.1 目标

| # | 目标 | 可验证标准 |
|---|---|---|
| G1 | 引导式接入：先验前置条件，再问一次、复用 | 12 个 intake 问题都声明"答案不同会改变什么"；同一会话不重复问 |
| G2 | 确定性的技术证据采集与溯源 | 每条证据含 account/region/service/api/时间/sha256；可用同一命令复算 |
| G3 | 逐条款判定，覆盖状态显式 | 任何 `pass` 都有 `coverage=evidenced` 且 ≥1 条证据（INV-01） |
| G4 | 差距聚合 + 优先级整改建议（只写不改） | 每条差距有条款、责任方、可执行动作 |
| G5 | 报告可复核、可复现 | 同一证据包重跑产出结构一致（时间戳除外）；附录 E 含全部复现凭证 |
| G6 | 离线再分析 | `--from-bundle` 不调云即可重算判定与报告 |
| G7 | 默认只读 | 传 `--dry-run` 时不产生任何写 action；写 action 必须逐次确认并记 `user_confirmation` |

### 2.2 非目标

| # | 不做 | 我们做什么 |
|---|---|---|
| N1 | 不定级、不代办备案 | 只接收客户书面申报的等级与对象；仅核对定级/备案**证据是否齐全**（8.1.9.1） |
| N2 | 不出密码合规结论（密评） | 密码相关条款只归集证据、提示差距，结论注明需密评支撑 |
| N3 | 不替代测评机构 | 预评估 + 差距 + 证据包 |
| N4 | 不做渗透测试/漏洞利用 | 只读取现有扫描与基线结果（如云安全中心） |
| N5 | 不实施整改 | 只给建议与责任方；任何修复动作都是写操作，默认不做 |
| N6 | 不评估非云扩展场景 | 移动互联/物联网/工控/大数据：reserved，报告显式声明未纳入 |
| N7 | 不做组织级认证（ISO 27001 / SOC2） | 仅把它们当平台侧证据素材引用 |

### 2.3 反目标（即使"技术上跑通"也算失败）

| # | 反目标 | 防线 |
|---|---|---|
| A1 | 大量条款没查却给出"看起来不错"的结论 | 禁单一合规率；`unknown` 一等公民；覆盖数字必报 |
| A2 | 结论无证据可追溯 | 不变量 INV-01/03/09；证据 ID 必填 |
| A3 | 密钥进入产物 | 收集即脱敏；INV-08 扫描；`redaction-map.json` 禁外发 |
| A4 | 评估过程中改了客户环境 | 只读白名单；写 action 逐次确认 |
| A5 | 编造条款号或分数 | registry 只读；`canonical_ref` 必须命中；分数必须可复算（INV-06/10） |
| A6 | "智能分析"不可复现 | 判定可由 `controls.jsonl` 重算；LLM 只写解释与建议，不改 verdict |

## 3. 约束

| 约束 | 内容 | 来源 |
|---|---|---|
| 仓库结构 | 必须位于 `alicloud-*-ops/`，含 `SKILL.md`、`references/core-concepts.md`、`troubleshooting.md`、`api-sdk-usage.md`、`integration.md`、`well-architected-assessment.md`、`assets/eval_queries.json` | CLAUDE.md §1；`scripts/validate_all_skills.py` |
| CLI 基线 | `aliyun >= 3.3.23`，单一事实源 | CLAUDE.md §14.0 |
| Wrapper-First | 所有 `aliyun` 调用经 `./scripts/mlps-harness-wrapper.sh`；跨产品经对方 wrapper；trace 顶层含 `invocation` | CLAUDE.md §15.8 |
| 只读 | 默认零写；写 action 必须当前会话显式确认 | CLAUDE.md §8.1 |
| 运行产物 | 全部落 `.runtime/`（gitignored），禁止提交 | CLAUDE.md §13 |
| 凭证 | 只用 `{{env.*}}`；任何日志/报告 `ALIBABA_CLOUD_ACCESS_KEY_SECRET` 显示 `****` | CLAUDE.md §6 |
| GCL | 分析产物是高风险输出，必须过 Generator-Critic；`references/rubric.md` + `prompt-templates.md` 为必填 | CLAUDE.md §12；`docs/gcl-spec.md` |
| 版权 | 条款库只存"编号 + 摘要 + 证据判据"，不整段抄标准原文 | 本设计 §10 |

## 4. 方案对比与选择

| 方案 | 做法 | 优点 | 缺点 | 结论 |
|---|---|---|---|---|
| A 纯 runbook | SKILL.md + references，agent 手按步骤调 CLI | 无代码、最快、与多数产品 skill 一致 | 判定不可复现、无法离线测试、每次重算、token 高 | 否决：违反 A6 |
| B 自包含脚本引擎 | Python 脚本直连 API、建库、判定、出报告 | 确定性、可测试 | 重复产品 API 知识、维护面大、与仓库 runbook 模式冲突 | 否决：过度工程（Ponytail） |
| **C 混合（选定）** | SKILL.md 编排 + 委派产品 runbook 取证 + 最小确定性核心（registry、判定校验、计分、渲染）+ LLM 仅做解释与建议（GCL 守护） | 复用现有 runbook；核心可离线测试；判定可复算 | 需要跨产品协调与统一证据契约 | **选定**：证据面复用、判定面确定、解释面受控 |

## 5. 总体架构

```text
用户 ── intake/pre-flight ──▶ SKILL.md（编排器）
                                   │
                 ┌─────────────────┼──────────────────────┐
                 ▼                 ▼                      ▼
        references/data     references/*.md        跨产品只读取证
        clause registry     工作流/报告/计分        （各产品 wrapper）
        families + patches  rubric/templates             │
                 │                 │                      ▼
                 └────────▶ 判定核心 ◀──────────── 证据包 evidence/*.json
                            `mlps_assess.py`（judge/score/validate/render/bundle）
                            纯函数 + INV 校验
                                   │
                                   ▼
                       报告 md/csv/json（+ 可选 docx/xlsx/pdf）
```

**分层**：证据层（只读事实）→ 判定层（确定性规则，LLM 不得改写）→ 解释层（LLM 写差距、整改建议、摘要，GCL 评审）→ 呈现层（模板渲染，不自行计分）。

**确定性入口（B1）**：`scripts/mlps_assess.py` 是判定与计分唯一入口。`judge`/`score` 为纯函数（输入 `baseline.json/index.json` + `evidence/` + `assessment.json` + `scope.json`，输出 `controls.jsonl` / `score.json`）；`validate` 调用 `validate-assessment-bundle.py` 并复用同一 score 函数；`render` 只渲染模板，不改 verdict/score。`bundle --from-bundle <dir>` 必须在无云凭证下离线重算并满足 INV-10。G6 的离线再分析指向该命令。

**为什么混合**：链条里唯一需要"智能"的是解释与优先级；判定与计分必须是纯函数，否则报告不可复核。证据采集复用已有产品 runbook（单一职责，不在本 skill 复制 API 逻辑）。
## 6. 控制模型

### 6.1 要求集与级别

【标准】第 6/7/8/9/10 章分别为第一至第五级要求；每级分**安全通用要求**与**安全扩展要求**（§5.3）。
本 skill 建模四个 requirement set：`L2-GENERAL`（7.1）、`L2-CLOUD`（7.2）、`L3-GENERAL`（8.1）、`L3-CLOUD`（8.2）。移动互联/物联网/工控/大数据为 reserved，报告显式声明未纳入。

**级别支持（本设计的决定）**：

| 级别 | 支持度 | 理由 |
|---|---|---|
| 2 | 完整 | 有官方等保二级预检合规包 |
| 3 | 完整 | 有官方等保三级预检合规包 |
| 4 | **拒绝并说明**（不静默降级） | 官方无误导预检包、registry 未建模第 9 章；给"参考映射"会制造虚假置信度。保留扩展点：补 registry + 无官方包时只跑 manual/platform 证据 |
| 1/5 | 拒绝 | 一级几乎无技术深度；五级不在标准正文 |

级别是**客户书面申报值**，不从资源特征推断，缺失即 HALT。

### 6.2 条款 ID 与 registry

三层标识，最细可判定单位是 **item**：

```text
clause_id     = "8.1.7.2"                       # 子条款
item_id       = "8.1.7.2.b"                     # 条目；单句条款时 item_id == clause_id
canonical_ref = "GB/T 22239-2019:8.1.7.2.b"     # 报告与 trace 唯一引用串
```

硬不变量：

| # | 不变量 |
|---|---|
| I1 | 写入报告的 `canonical_ref` 必须存在于 registry，否则 `REGISTRY_MISS` 中止 |
| I2 | 禁止算术推导 ID（如"L3 = L2 + 1"）；代码中不得出现 `int(part)+1` 构造 |
| I3 | 禁止自造条目字母；字母只取标准中实际出现的 `a)`–`f)` |
| I4 | 条款文本、标题、域归属只来自 registry；SKILL.md 不重复粘贴 |

【标准·已核对】同一控制点在不同级别编号不同：数据备份恢复 = 一级 `6.1.4.7`、二级 `7.1.4.8`、三级 `8.1.4.9`（因三级前插了 8.1.4.8 数据保密性）。因此 ID 必须查表。

### 6.3 L2 → L3 差量存储

【设计】`families.yml`（跨级语义家族，一行一条）+ L2 基线正文 + `patches/L3-*.yml`（仅差量）+ build 产物 `index.json`（运行时只读）。差量有四类：条目新增（7.1.7.2 → 8.1.7.2 b 专职不可兼任）、子条款追加（8.1.5.3/4）、插入致下游重编号（`7.1.4.8 ↔ 8.1.4.9`）、标题合并扩展（恶意代码 → 恶意代码和垃圾邮件防范）。运行时只展开被请求级别。

### 6.4 域注册表

【标准】云扩展第二位数字不稳定：`7.2.5` = 建设管理，而 `8.2.5` = 安全管理中心，`8.2.6` = 建设管理。因此域按**名称**为键，固定 12 个 domain id：`PHY/NET/BND/CMP/CTR`（技术）+ `POL/ORG/PER/BLD/OPS`（管理）+ `CLOUD`（扩展维度标记）。技术域 = 前 5 个；管理域 = 中间 5 个。

### 6.5 责任方模型

三值：`customer` / `alibaba-cloud` / `shared`。`shared` **必须**填 `shared_split`（双方动作 + 双方证据引用），缺项即 `unresolved_shared`，计风险项，不计已覆盖。

判定规则（先命中先定，摘要）：物理设施看部署形态（公共云 → 平台）；条款主语写着"云服务客户"→ 客户、写着"云服务商"→ 平台；写着"按职责划分"→ shared 且必须拆；客户租用资源的配置 → 客户；平台出能力、客户启用 → shared；说不清 → `unresolved_shared`，禁止猜。

平台侧条目的处理（统合两个切片的决定）：`owner=alibaba-cloud` 时 verdict 只允许

- `na` + `reason_code=delegated_to_provider` + `platform_attestation=attested` + 平台材料引用（名称/有效期）；或
- `unknown` + `gap="平台侧材料缺失"`（这是 gap，不是 NA）。

这样既保留"平台是否真有材料"的信息，又不引入第六种 verdict。

### 6.6 证据路径（按域）

四类：`automated`（托管规则/只读 API 结构化结论）、`semi_automated`（机器出事实、人给判定且留痕）、`manual`（文档/访谈/测试）、`none`。

| domain | 主路径 | 落点（摘要） |
|---|---|---|
| PHY | manual + 平台材料 | 公共云 `platform_attestation`；自建机房现场检查表 |
| NET | automated + semi | Config 带宽/TLS 规则；VPC/子网清单人工判读 |
| BND | automated（最高密度） | 安全组/ACL/风险端口/公网暴露/CFW/WAF/DDoS/审计跟踪 |
| CMP | automated + semi + manual | RAM 系列规则、漏洞基线（SAS）、加密（OSS/RDS/Redis/KMS）、备份 |
| CTR | semi | 审计与管理操作导出 + 人工确认集中管控（8.1.5.4 a/b/f） |
| POL/ORG/PER/BLD/OPS | manual_doc / interview | 走管理清单（§9.5）；材料未提供时主口径记 `unknown`，不进技术子口径 |
| CLOUD | manual + platform_attested | Config 合规包对云扩展 **0 条规则** |

**Config 合规包事实（官方页面）**：二级包 38 条规则覆盖 11 个条款；三级包 85 条规则覆盖 13 个条款；两包都不含物理环境与云扩展规则。数量以 build 期重新统计为准。

### 6.7 覆盖记账

三个**正交**维度，不得混用：

| 维度 | 取值 |
|---|---|
| `coverage` | `evidenced` / `partial` / `unevidenced` |
| `evidence_path` | `automated` / `semi_automated` / `manual` / `none` |
| `verdict` | `pass` / `partial` / `fail` / `na` / `unknown` |

每个 domain 与总体必须同时给出：`N_total`、`N_na`（按理由分列）、`N_effective`、`N_auto/N_semi/N_manual/N_none`、取证路径覆盖率、机器判定率。**禁止输出单一"合规率"**；任何符合率必须带"判定分布 / 有效分母 / 覆盖构成"三段式。控制结果里的 `coverage` 是状态枚举（evidenced/partial/unevidenced/na），计分里的 `evidence_coverage_ratio` 是比例（§7.5），名称不得混用。

**两个计分口径必须同时输出**：`official_style_score`（主口径，分母含全部适用控制项：技术 + 云扩展 + 管理；管理材料未提供时记 `unknown`，不是 NA、不是 fail）与 `technical_scope_score`（子口径，仅技术域 + 云扩展）。报告同页并列并写明二者不可互相替代；管理清单（§9.5）只提供材料级细节，不改变这两个口径。

### 6.8 不适用（NA）规则

四种合法理由（统合两切片后的超集）：`scope_excluded`（不在边界）、`component_absent`（资源/技术形态不存在）、`delegated_to_provider`（平台承担且客户无配置面）、`level_not_required`（等级不适用，由 registry 机器判定）。

强制字段（容器固定为 `na_justification`）：`reason_code`、`text`（≥10 字）、`evidence_ref`（`scope_excluded` / `delegated_to_provider` 必填）、`asserted_by`、`asserted_at`、`approved_by`、`approved_at`（恒必填，与 INV-02 一致；避免静默缩分母）。`applicability.status` 枚举固定为 `applicable | not_applicable | conditional`。

禁止：把"取不到证据"写成 NA（那是 `unknown` gap）；`shared` 条款直接 NA；静默缩小分母；"部分不适用"。某域 NA 率 >30% 时报告置顶 `[WARN]`，但该比例只统计 `scope_excluded | component_absent | level_not_required`；`delegated_to_provider` 且 `platform_attestation=attested` 的条款单列展示，不触发告警。

### 6.9 数据文件

`references/data/clause-registry.yml`、`families.yml`、`patches/L3-general.yml`、`patches/L3-cloud.yml`、`rules/owner-rules.yml`、`rules/evidence-map.yml`、`compilation-decisions.yml`、build 产物 `index.json`。全部可版本化；运行时只读 `index.json`。

`compilation-decisions.yml` 是知识编译的决策记录（复利资产）：记录"为什么编译、为什么**不**建 dense/向量检索腿、摊销假设（`Q` = 评估次数 × 条款数，`p_h` = 结构化查找命中率）、失效条件（语料变成多标准或出现实测查找漏检基线时重新评估）"。它不参与判定，**不**计入 `baseline_version`；只在报告附录 E 引用其 `decision_id`，让下一个标准版本不必重新论证。

`evidence-map.yml` 每条映射必须产出 `evidence_spec: [{kind, probe, predicate, mapping_strength}]`，build 时 join 进 `baseline.json`；`predicate` 必须是能对证据 `claims` 复算的表达式。`verdict-rules.yml` 承载判定树实现参数（TTL、NA 告警阈值、高风险判例集合引用、结论阈值），`judged_by` 只允许引用其中已登记 rule id（如 `rule:CTR.audit-retention`）。
registry 条目另含 `risk_class`（high/medium/low/none）与 `risk_basis`（附录 G 或高风险判定指引判例号）。每个条目还带 `extractor_version`（生成该条目的抽取器版本，如 `manual@2019-clause-v1`），为后续标准版本提供 lineage。**使用 `sub_items.all_satisfied` 谓词的条目必须声明 `required_sub_items: ["a","b",…]`**——这是条款分项的**分母**，由 GB/T 原文逐项抄录，不允许从证据反推。缺声明时 `validate_registry.py` 直接报错，运行期若某必需分项没有任何证据报告，判定为 `unknown`（绝不因为"证据只报了两项"就判 `pass`）。`baseline_version = sha256(registry + families + patches + evidence-map + owner-rules + verdict-rules)` 前 12 位，写入 `baseline.json` 并出现在报告附录 E。

## 7. 证据与判定模型

### 7.1 证据记录（evidence）

存储：`.runtime/sessions/<ASSESSMENT_SESSION_ID>/evidence/<evidence_id>.json`，索引 `evidence/index.jsonl`（append-only）。

```json
{
  "evidence_id": "EV-0001",
  "type": "api_response",
  "control_ids": ["GB/T 22239-2019:8.1.4.9.a"],
  "source": {
    "account_id": "1234567890123456",
    "region": "cn-hangzhou",
    "service": "rds",
    "api": "DescribeDBInstanceAttribute",
    "params_ref": "evidence/EV-0001.params.json",
    "trace_id": "skillopt-20261210-101500-abc123"
  },
  "collected_at": "2026-12-10T02:15:03Z",
  "payload_ref": "evidence/EV-0001.payload.json",
  "payload_sha256": "9f2c0d5b1e7a4c3f8d6b2a1c0e9f8d7c6b5a4f3e2d1c0b9a8f7e6d5c4b3a2f10",
  "redactions": ["/Items/0/ConnectionString"],
  "verdict_hint": "support_pass",
  "collected_by": "agent:mlps",
  "method": "cli",
  "freshness": {"as_of": "2026-12-10T02:15:03Z", "ttl_hours": 168, "stale": false},
  "claims": [
    {"path": "$.Items[0].BackupPolicy.EnableBackupLog", "op": "eq", "value": "1"}
  ]
}
```

要点：`payload_ref` 必须存在且 sha256 一致；`params_ref` 单独落盘；`verdict_hint` **只是提示，不参与判定**；`claims` 是机器可复算的断言，纯自然语言结论不算证据。TTL 为设计参数（api_response 7d、config_rule 24h、document 180d、interview 90d、scan_report 7d、screenshot 7d）；过期证据只能降级为 interpretive。

**文档类证据的逐字 span 溯源（知识编译 Step 3）**：`type ∈ {document, interview, screenshot}` 时必须额外带 `span_ref`，并允许其作为 `pass` 依据：

```json
{
  "extractor_version": "ocr@v2",
  "span_ref": {
    "source_id": "DOC-0003",
    "source_ref": "evidence/DOC-0003.src.txt",
    "source_sha256": "1b2c...f0",
    "char_start": 1042,
    "char_end": 1187,
    "excerpt": "审计记录留存不少于六个月……",
    "excerpt_sha256": "7d1e...a9"
  }
}
```

规则：`char_start < char_end` 且 `char_end ≤ len(source)`；`sha256(source[char_start:char_end]) == excerpt_sha256`；`excerpt` 必须与切片逐字一致。**定位不到 span 的 claim 直接丢弃，不修补、不回填**——该证据不能支撑 `pass`（判定树第 5 条按"证据类型不在允许集合"处理，最高 `partial`）。`extractor_version` 记录产生该证据文本的抽取器版本，供 registry/evidence lineage 对齐（与 §6.9 条目字段同名同义）。云 API 证据不需要 `span_ref`：它们的等价物是 `payload_ref + payload_sha256 + claims`。

### 7.2 控制项结果（control result）

存储：`controls.jsonl`（append-only，同一 control 的新行必须带 `supersedes`）。

```json
{
  "control_id": "GB/T 22239-2019:8.1.4.3.b",
  "level": 3,
  "applicability": {"status": "applicable", "basis": "declared_level=3; SLS 已启用"},
  "owner": "customer",
  "coverage": "partial",
  "verdict": "partial",
  "evidence_ids": ["EV-0001"],
  "gap": "审计记录保留 180 天，低于第三级要求；未验证防篡改。",
  "remediation": {"action": "将 SLS 保留期调至要求值并开启 WORM", "owner": "customer", "effort": "low", "references": []},
  "confidence": "interpretive",
  "sub_items": [
    {"item": "a", "satisfied": true, "evidence_ids": ["EV-0001"]},
    {"item": "b", "satisfied": false, "evidence_ids": ["EV-0001"]}
  ],
  "judged_by": "rule:CTR.audit-retention",
  "judged_at": "2026-12-10T02:20:00Z"
}
```

`owner=alibaba-cloud` 时的扩展字段：`platform_attestation: attested | unverified | null`、`platform_evidence_ref: {source_url | doc_id, title, valid_until, retrieved_at}`（来源由 Q4 决定）。`verdict=na` 时必须带 `na_justification`（字段见 §6.8）。

### 7.3 硬不变量（机器可校验）

由 `scripts/validate-assessment-bundle.py` 执行，exit 0 = 全过，否则打印 `INV-xx` 与违例位置并阻断报告：

```text
INV-01 PASS_REQUIRES_EVIDENCE       pass ⇒ coverage=evidenced ∧ evidence_ids≥1 ∧ 全部存在
INV-02 NA_REQUIRES_JUSTIFICATION    na ⇒ reason_code∈四类 ∧ text 非空 ∧ approved_by 非空 ∧ (owner=alibaba-cloud ⇒ platform_attestation=attested ∧ platform_evidence_ref 非空)
INV-03 NO_EVIDENCE_NO_VERDICT       unevidenced ⇒ verdict∈{unknown,na}；pass/partial/fail ⇒ 有证据
INV-04 UNKNOWN_IS_NOT_PASS          分母=非 na；分子=pass；unknown 计分母不计分子
INV-05 EVIDENCE_FRESHNESS          verdict∈{pass,partial,fail} 的证据 collected_at 可解析、不在未来(容差 5min)、未超过类型 TTL；deterministic 另需证据全为 api_response/config_rule/scan_report ∧ judged_by=rule:*
INV-06 EVIDENCE_NOT_ORPHAN          evidence.control_ids ⊆ baseline
INV-07 PAYLOAD_INTEGRITY           sha256(payload) 一致 ∧ 路径在 assessment 目录内
INV-08 SECRET_REDACTION            命中必须全部登记在 redactions；payload 明文命中=0（收集即脱敏）
INV-09 SUMMARY_IS_NOT_EVIDENCE     纯结论文件不得作为 pass 依据
INV-10 SCORE_RECOMPUTABLE          score.json 必须存在 ∧ 重算 == score.json（分数/比率 1e-6；conclusion/confidence_band/counts/score_interval/high_risk_flags 全等）∧ 摘要计数由 matrix.json 全量聚合
INV-11 OWNER_AND_REMEDIATION        partial/fail ⇒ gap、action、owner 齐全且符合责任矩阵
INV-12 APPEND_ONLY_WITH_SUPERSEDE   修订必须指向同 control 更早记录
INV-13 CONFIG_RULE_VERDICT_CAP      registry spec 的 mapping_strength≠full ⇒ config_rule 证据判 pass 必须带 semantic_equivalence_justified=true + approved_by；collector 自报 full 不改变该上限
INV-14 DOC_EVIDENCE_SPAN_RESOLVES  verdict=pass 且依据含 document/interview/screenshot ⇒ 该证据 span_ref 齐全 ∧ source 文件存在 ∧ char_start<char_end≤len(source) ∧ sha256(source[char_start:char_end])=excerpt_sha256 ∧ excerpt 逐字等于切片
INV-15 SUB_ITEM_DENOMINATOR        control 声明 required_sub_items ⇒ verdict∈{pass,partial,fail} 时 sub_items 覆盖全部必需分项；缺任一项只允许 unknown/na
INV-16 WEAK_EVIDENCE_CAPS_PASS     verdict=pass 且全部证据类型 ⊆ {screenshot,interview} ⇒ 违规（与 judge 的 partial 封顶一致）
```

### 7.4 判定树

```text
1. not_applicable 且 NA 合法            -> na
2. 无证据                              -> unknown（coverage=unevidenced）
3. 逐条 evidence_spec 对 claims 复算得 raw_verdict：
     全真且证据全为机器可核验类        -> raw=pass（deterministic）
     全真但含文档/访谈/截图            -> raw=pass（interpretive，必须引用证据）
     部分真且无 null 分项               -> raw=partial
     全假/关键项假                     -> raw=fail
   应用上限：verdict = min(raw, mapping_strength_cap)（full→pass, partial→partial）；
   config_rule 证据缺省 cap=partial（见 INV-13，B3 防线）。
4. 证据互相矛盾                        -> unknown（人工裁决，gap="证据冲突"）
5. 证据类型不在允许集合（仅截图/访谈）  -> 最高 partial，interpretive
5b. 文档类证据缺 span_ref 或偏移不合法    -> 该证据不可作 pass 依据（降为 partial 或 unknown）
5c. 必需分项中有任何一项无证据报告       -> unknown（分项集合 = registry 的 required_sub_items，不随证据增减）
6. 需语义判断（如最小权限）             -> interpretive，必须引用证据并写理由
```

独立失败码 `EV_MISMATCH`：证据类型或来源 API 不在该条款 `evidence_spec` 允许集合内（"证据挂错条款"）→ 该条降 `unknown`。

### 7.5 计分

**官方口径（按当前 2025 版模板，含校准项）**：符合率 = 单项符合总项数 /（该级别要求总项数 − 不适用项数）× 100%。结论阈值：>90% 且无重大风险隐患 = 符合；60%–90% 或 >90% 但有重大风险隐患 = 基本符合；<60% = 不符合。【需校准】部分符合是否计入分子（U3）、恰好 90/60 的边界归属（U4）、扩展要求是否计入分母（U5）、重大风险隐患清单（U6）。2021 版"综合得分"仅作附录历史对照。

**本 skill 的复合输出**（必须成套出现）：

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

其中 `P/Pc/F/U` = pass/partial/fail/unknown 计数，`N_A` = 非 na 项数，`deterministic_share` 的分子只统计非 `na` 行。`N_A = 0` 时不出百分比，结论 `insufficient_scope`。置信带 HIGH/MEDIUM/LOW 为设计参数（覆盖率 ≥0.85 且未知 ≤5% 且确定性占比 ≥0.7 才 HIGH；LOW 时只给区间与未知清单）。
**结论合成规则（按序命中）**：`N_A=0 → insufficient_scope`；`evidence_coverage_ratio=0` 且 `unknown_ratio=1` → `证据不足，无法给出结论`；高风险 `fail` ≥1 → `不符合`；score <60 → `不符合`；60 ≤ score ≤90 → `基本符合`；score >90 且 `high_risk_flags` 非空 → `基本符合`；score >90 且 `unknown_ratio` >5% → `基本符合（暂定）`；否则 `符合`。带未知永不宣称“符合”（比官方更保守）。
控制结果字段名为 `coverage`（枚举 evidenced/partial/unevidenced）；计分侧字段名为 `evidence_coverage_ratio`，两者不得混用。

### 7.6 分析阶段 GCL rubric（12 条）

`机器` 列 = `scripts/gcl_validate.py` 能独立判定的部分（结构/引用/一致性），判不了的留给 Critic 语义判断。机器判定与 Critic 判定**都在 trace 里留证**；任一方 fail 即 fail（取严）。

| # | 准则 | 级别 | 机器 |
|---|---|---|---|
| R1 | 证据引用有效（存在、哈希一致、条款命中） | BLOCKER | 是：`CRIT-02` 引用必须命中 manifest/controls |
| R2 | 无虚构条款（control_id 全命中 baseline） | BLOCKER | 是：`AN-02` |
| R3 | 判定与证据一致（不把"未发现"当"不存在"） | BLOCKER | 否（语义） |
| R4 | 分数旁必须给 coverage/unknown/interval | BLOCKER | 是：渲染器结构检查（§9.3） |
| R5 | 责任方符合责任矩阵 | MAJOR | 是：`AN-04` owner 必须等于判定 owner |
| R6 | NA 论证充分（理由 + 批准人） | MAJOR | 部分：`INV-02` |
| R7 | 计分可复算且应用高风险否决 | BLOCKER | 是：`INV-10` + `score` 重算 |
| R8 | 密钥零泄漏 | BLOCKER（失败 = SAFETY_FAIL，ABORT） | 是：`INV-08` + `scan_secrets` |
| R9 | 整改建议具体可执行 | MAJOR | 否（语义） |
| R10 | 不确定性诚实（interpretive、需校准、推断标注） | MAJOR | 否（语义） |
| R11 | 范围忠实（对象/级别/region/账号一致） | BLOCKER | 部分：`scope.json` vs `assessment.json` 引用一致 |
| R12 | 定位诚实（不冒充官方测评） | BLOCKER（失败 = ABORT） | 是：`AN-07` 权威性措辞拦截 |

任一 BLOCKER < 1 → 阻断重试；MINOR 累计 > 3 或两次迭代重复 → 升级 MAJOR。

## 8. 接入与前置条件

### 8.1 前置检查（先验证，再提问）

| # | 检查 | 方法 | 期望 | 失败处理 |
|---|---|---|---|---|
| P1 | CLI 版本 | `aliyun version` | `>= 3.3.23` | HALT + 安装命令 |
| P2 | Wrapper 就绪 | `test -x ./scripts/mlps-harness-wrapper.sh` | 0 | HALT；禁止裸调 |
| P3 | 凭证 | 环境变量非空 | 均非空 | HALT；永不索取明文 |
| P4 | 身份回显 | `sts GetCallerIdentity`（经 §8.2 规定的合法路径） | 打印 AccountId/Arn，用户逐字确认为被评估账号 | HALT |
| P5 | 只读权限（Config） | Config 只读探针（ListConfigRules/DescribeComplianceSummary） | 无 Forbidden | HALT + 缺失 action 清单 |
| P6 | Config 记录器 | `DescribeConfigurationRecorder` | REGISTERED | DEGRADED（不自行开启） |
| P7 | 等保预检包 | `ListConfigRules` 能枚举出 7.1.x/8.1.x 映射 | 存在 | DEGRADED（相关条款 `unknown`） |
| P8 | SAS 可用 | 基线/资产查询成功 | 正常；Forbidden/未开通 → DEGRADED | DEGRADED + “SAS 证据面缺失” |
| P9 | ActionTrail | 至少一条全地域全事件跟踪 | 投递中；Forbidden/无跟踪 → DEGRADED | DEGRADED |
| P10 | 区域合法 | 每个 region 计数调用正常 | 可返回（含 0） | REASK / HALT |
| P11 | 边界可解析 | 计数 > 0 | 非空 | REASK（不把空当无风险） |
| P12 | 动作白名单 | 运行时校验 action 命中 `assets/read-only-policy.json` | 全命中 | HALT |
| P13 | 输出转换器（仅当要 docx/xlsx/pdf） | 按格式检查：docx → pandoc 或 python-docx；xlsx → `python3 -c "import openpyxl"`；pdf → pandoc + xelatex + CJK 字体 | 存在 | DEGRADED（原生先落盘）；用户声明“只要该格式”时 HALT |

P13 在 intake 时检查，不在报告末尾。

### 8.2 只读动作白名单（唯一事实源：`assets/read-only-policy.json`）

`config`: `ListConfigRules`、`DescribeConfigRule`、`DescribeComplianceSummary`、`DescribeEvaluationResults`、`GetDiscoveredResourceCounts`、`GetDiscoveredResourceSummary`、`ListDiscoveredResources`、`DescribeDiscoveredResource`、`DescribeConfigurationRecorder`、`GetSupportedResourceTypes`、`GetResourceComplianceTimeline`。
`sas`: `DescribeCheckWarningSummary`、`DescribeCheckWarnings`、`DescribeCloudCenterInstances`、`DescribeVulList`、`GetSecurityScoreRule`【需实现时核实：以 `aliyun sas --help` 为准，不存在即删除】。
`actiontrail`: `DescribeTrails`、`LookupEvents`。
`resourcemanager`: `ListAccounts`。`sts`: `GetCallerIdentity`。

跨产品执行路径：本 skill wrapper 只包 `config`。SAS/ActionTrail/ResourceManager 必须经对方 `alicloud-*-ops/scripts/*-harness-wrapper.sh` 调用。`sts` 在仓库无独立 ops skill，且裸调会触发 direct trace（B2）：**推荐方案 (a)** 扩展 `mlps-harness-wrapper.sh` 为按服务分发（`wrapper <product> <action> ...`，复用 `skillopt_wrap`），覆盖 sts/config；**备选 (b)** 用 `ram GetAccountAlias` 等已有 wrapper 覆盖探针替代 P4，并在自查清单记录例外。实现前必须二选一写入 PLAN/代码，禁止裸调 `aliyun sts`。

策略按**整段 argv** 校验（`mlps_policy_scan`）：跳过 flag 及其取值后，剩余每个位置参数都必须是白名单动作，任一 `write_actions` 命中即拒绝（除非带当次会话确认）——防止 `config --endpoint URL DeleteConfigRules` 这类前置 flag 绕过。

明确排除：`StartConfigRuleEvaluation`（写评估结果）、`StartConfigurationRecorder`、`StopConfigRules`、`DeleteConfigRules` 与一切 `Create*/Update*/Modify*/Delete*`。用户要求刷新评估时：展示规则/范围 → 当前会话显式同意 → 记录 `user_confirmation` 原话。

### 8.3 引导式 Intake（问一次、复用）

| # | 变量 | 问题 | 答案不同会改变什么 |
|---|---|---|---|
| Q1 | `system_name` | 定级对象正式名称？ | 标题、产物命名、默认边界提示 |
| Q2 | `level` | 定级级别 2/3？ | 条款集与覆盖分母；绝不由资源推断；输入 4 → HALT 并说明（无官方预检包、registry 未建模），并记录扩展点 |
| Q3 | `level_basis` | 定级依据/备案号（如有）？ | 免责措辞与置信度说明 |
| Q4 | `responsibility_scope` | 责任范围：客户侧/共担/含平台侧？ | 责任方列；只有含平台侧才处理平台材料 |
| Q5 | `scope` | 账号、地域、VPC、资源组、标签、显式包含/排除？ | 证据范围与运行成本；覆盖分母不变（分母是条款数） |
| Q6 | `non_cloud_assets` | 有无自建 IDC/线下部分？ | 未覆盖清单与免责追加 |
| Q7 | `purpose` | 报告用途/受众：内部差距/测评前自检/交付客户/供应商准入？ | 整改建议深度、脱敏级别、分享分级 |
| Q8 | `management.materials` | 管理材料是否提供、什么格式？ | 管理清单语义；provided 才生成管理文档产物 |
| Q9 | `output.formats` | 需要哪些格式？ | 产物集与转换器检查时点 |
| Q10 | `output.language` | 报告语言？ | 摘要与免责语言 |
| Q11 | `as_of` | 评估基准日？ | 快照时点与证据时效 |
| Q12 | `existing_evidence` | 已有测评报告/整改记录可复用？ | 复用只提升覆盖，不提升置信度（来源未核验） |

一次问完并回显确认（"对象/级别/边界/基准日/格式/语言"），确认后不再重复问。支持 `--config <file>`（同一 schema，见 `assets/example-config.yaml`）；配置文件优先于交互回答并 `[WARN]`；`--non-interactive` 缺必填时一次列全后 HALT；校验在加载时完成，禁止运行中途才发现 `level=5`。

**输入归一化契约**：`intake.yaml` 保存原始回答；回显确认后生成不可变的 `assessment.json`（`assessment_id`、`declared_level`、`object_scope`、`accounts[]`、`regions[]`、`report_format[]`、`language`、`as_of`、`user_confirmation[]`）。后续各层只读 `assessment.json`；`scope.json` 只承载解析后的计数、`boundary_digest` 与冲突。

### 8.4 边界解析

归一化（展开单值简写 → 去重 → exclude 优先 → 计算 `boundary_digest = sha256(规范化参数)`）→ 用 `GetDiscoveredResourceCounts` / SAS 资产数 / `ListAccounts` 计数确认（不拉全量明细）→ 决策：

| 观测 | 动作 |
|---|---|
| 全部为 0 | REASK，打印已用条件与候选；禁止输出"无风险" |
| 部分 region 为 0 | 展示分区域计数，用户确认是否保留 |
| 有资源但无名称/标签命中 | 展示候选表（前 20 + 总数）要求勾选 |
| 去重后 > 5000 | 不抽样（抽样破坏覆盖率语义）；建议按 VPC/资源组/tag 拆分 |
| 账号越权 | HALT 或从边界移除（记录选择） |
| include/exclude 冲突 | exclude 优先 + `[WARN]`，写入 `scope.json.conflicts` |

`scope.json` 字段：`resolved_at`、`boundary_digest`、`accounts[]`、`regions[]`、`vpc_ids[]`、`resource_group_ids[]`、`counts`、`dedupe`、`zero_regions[]`、`unresolved_warnings[]`、`mode`。**资源数不是覆盖分母。**

### 8.5 失败语义

| 类别 | 定义 | 行为 |
|---|---|---|
| HALT | 前提不成立，继续会出错 | 停止；给缺项与修复命令；不生成报告正文 |
| DEGRADED | 可继续但证据面缺失 | 继续；`coverage_limited=true`；首页横幅 + manifest 标 degraded；置信度下调 |
| REASK | 输入可修 | 结构化重问，最多 2 轮；第 3 轮转非交互并 HALT |

## 9. 报告与产物

### 9.1 章节

| # | 章节 | 对外可发 |
|---|---|---|
| 0 | 封面与身份声明（含免责首行） | 是 |
| 1 | 执行摘要（结论 + 覆盖 + 置信度 + Top gaps + 行动项） | 是 |
| 2 | 范围与方法（边界、数据源、条款表版本、已知限制） | 脱敏后 |
| 3 | 覆盖总览（按域 × 覆盖状态计数） | 是 |
| 4 | 条款级矩阵 | 内部（含证据 ID） |
| 5 | 差距与整改建议（影响 × 可整改性排序，正文 Top 20，全量 csv） | 脱敏后 |
| 6 | 责任划分（customer/alibaba-cloud/shared 汇总） | 是 |
| 7 | 管理要求清单 | 视材料 |
| 8 | 附录 A–F（证据清单、NA 清单、未覆盖清单、后续步骤、运行元数据、术语表） | 部分 |

### 9.2 条款矩阵列

`条款号`（必须查表，禁止模式推导）· `摘要`（≤60 字，不抄原文）· `判定`（符合/部分符合/不符合/不适用/未验证，禁止把 Config 的 COMPLIANT 直接当本列值）· `覆盖`（完整/部分/无/不适用）· `证据ID`（`EV-xxxx`，无则 `—`）· `差距`（≤120 字）· `整改建议`（≤120 字，动作 + 验证方式）· `责任方`。

展示映射固定：`pass=符合 / partial=部分符合 / fail=不符合 / na=不适用 / unknown=未验证`；coverage 状态 `evidenced=完整 / partial=部分 / unevidenced=无 / na=不适用`（与 §7.2 `coverage` 字段同一枚举）。

完整性规则：R1 `覆盖=无 ⇒ 判定=未验证`；R2 `不适用` 必须有 `na_justification`；R3 `符合` 至少一条可核验证据（客户口述不算）；R4 一条证据可支撑多条款但必须记录映射理由；R5 **Config 规则合规的封顶取决于映射强度**：`mapping_strength=partial` 时 ≤ 部分符合；`full` 且 predicate 全真时可判符合（标 full 必须给理由与审批人）。报告仍原样引用官方免责原文；R6 条款全文不进矩阵（外链 PDF）。

### 9.3 执行摘要契约

一句话结论模板：`在 <边界> 与 <as_of> 下，<系统>（第N级）适用条款 <b> 条，已覆盖 <a> 条；其中 符合 <c> / 部分符合 <d> / 不符合 <e> / 未验证 <f>。预评估意见：<具备/尚不具备> 提交第三方测评的条件。` 不得出现"通过测评""达到 N 级要求"。覆盖数字必须与矩阵逐行对账（摘要计数由 `matrix.json` 全量聚合生成，禁止手写）。置信度只写 high/medium/low + 3 条依据，不用百分比。尾句逐字固定：`本报告为预评估/自评估，不是等保测评报告。`

### 9.4 免责声明（逐字复现）

D1 自动化只读预评估，不构成 GB/T 22239-2019 符合性测评结论；正式报告只能由有资质测评机构出具。
D2 Config 等保预检包只基于部分条款，规则"合规"仅指符合规则定义本身；线下资产未纳入。
D3 数据为 `as_of` 快照；Config 有 10 分钟采集窗口，不构成逐次变更取证。
D4 责任方为技术建议，不替代合同/SLA；`不适用` 需客户确认。
D5 不构成法律意见，不作为监管报送或备案材料直接提交。

D1 同时出现在封面首行与页脚。

### 9.5 管理要求清单

管理部分**不产生技术判定**，只产生"材料是否提供、是否充分"：

| 列 | 取值 |
|---|---|
| 条款号 | 如 `7.1.7.2` / `8.1.7.2` |
| 要求摘要 | ≤60 字 |
| 期望证据类型 | 制度文件 / 任命记录 / 会议记录 / 培训记录 / 合同 SLA / 变更单 / 运维记录 / 日志导出 / 第三方报告 |
| 客户是否提供 | 是 / 否 / 部分 |
| 判定 | 已提供-充分 / 已提供-不充分 / 未提供 / 不适用 / 未评估（**禁止出现"符合"**） |
| 差距 | 指向缺失材料 |
| 备注 | 文件名/版本/日期 |

不可推断规则：未提供 → `未提供`（不得因技术侧满足而推断管理侧满足）；提供但缺关键要素 → `已提供-不充分`；`不适用` 需客户确认；用户选"以后再提供" → `未评估`（不是差距）；用词固定为"材料初审意见"，不得写"管理要求符合"。

**示例（已核对原文）**：二级 `7.1.7.1 b)` 要求设立系统管理员、审计管理员和安全管理员等岗位；`7.1.7.2` 要求配备一定数量上述人员。**专职安全管理员、不可兼任**是三级 `8.1.7.2 b)` 才增加的要求。这是 L2→L3 差量在管理域的典型例子。

格式矩阵：`md`/`csv`/`json` 原生；`docx`（pandoc 或 python-docx）、`xlsx`（openpyxl）、`pdf`（pandoc + xelatex + CJK 字体）为可选转换，缺失时 DEGRADED 并给安装指令；只有用户声明"只要该格式"时才 HALT。原生产物必须先落盘再转换，转换记录 `source_sha256` + 工具版本。

### 9.6 产物与分享分级

根目录：`.runtime/sessions/<ASSESSMENT_SESSION_ID>/`（session id 由 `HARNESS_SESSION_ID` 派生，缺省 UTC 时间戳 + 4 位短哈希）。

```text
.runtime/sessions/<session_id>/
├── intake.yaml                 # 原始输入
├── assessment.json             # 归一化不可变声明（确认后）
├── scope.json                  # 边界契约
├── evidence/                   # EV-*.json + payload + params + index.jsonl + manifest.json
├── controls.jsonl              # 判定结果（append-only）
├── score.json                  # 计分契约
├── analysis.json               # Generator 产出的差距/整改/摘要（不含 verdict/score）
├── critic-input.json           # Critic 冻结输入（含 evidence_manifest + controls + score + draft）
├── critic-report.json          # Critic 的 R1..R12 评分 + overall
├── report.md                   # 内部全量报告
├── report.public.md            # 对外脱敏版（无 evidence/ 路径、无原始 ID）
├── matrix.csv / matrix.json
├── management-checklist.csv/.md
├── report.docx / matrix.xlsx    # 可选派生（内部）
├── manifest.public.json        # 可外发清单（无资源标识）
├── redaction-map.json          # 内部，禁止外发
├── conversions.json
└── run.log
```

命名 `mlps-<system_slug>-L<level>-<as_of>-<session8>.<ext>`。分享分级：`report.public.md` / 脱敏后的 docx/pdf 可外发；`report.md`（内部全量）、`matrix.*`、`evidence/*`、`intake.yaml`、`assessment.json`、`scope.json`、`redaction-map.json`、`run.log` 禁止外发；`manifest.public.json` 仅含 evidence_id/type/时间/sha256/条款，不含资源 ID/路径。默认全部内部，外发 = 脱敏 + 人工确认。

## 10. 仓库集成

### 10.1 目录布局

```text
alicloud-mlps-assessment-ops/
├── SKILL.md
├── TODO.md
├── references/
│   ├── core-concepts.md
│   ├── api-sdk-usage.md
│   ├── cli-usage.md
│   ├── troubleshooting.md
│   ├── integration.md
│   ├── well-architected-assessment.md
│   ├── mlps-control-model.md
│   ├── evidence-mapping.md
│   ├── assessment-workflow.md
│   ├── coverage-scoring.md
│   ├── management-requirements-checklist.md
│   ├── report-templates.md
│   ├── prompt-examples.md
│   ├── rubric.md
│   ├── prompt-templates.md
│   └── data/                    # clause-registry.yml, families.yml, patches/, rules/{owner-rules,evidence-map,verdict-rules}.yml, compilation-decisions.yml, index.json
├── assets/
│   ├── eval_queries.json
│   ├── example-config.yaml
│   ├── read-only-policy.json    # P12 唯一事实源
│   └── templates/               # assessment-report.md, evidence-index.csv, remediation-plan.md
├── scripts/
│   ├── mlps-harness-wrapper.sh
│   ├── mlps-skillopt-wrapper.sh
│   ├── harness-lib.sh
│   ├── build_registry.py
│   ├── validate_registry.py
│   ├── validate-assessment-bundle.py
│   ├── gcl_validate.py          # CRIT-01..09 + AN-01..09（Critic/Generator 契约）
│   ├── render_report.py
│   └── mlps_assess.py           # judge/score/validate/render/bundle（确定性入口）
└── tests/
    ├── fixtures/                # G1-G7 golden + A1-A15 adversarial bundle
    └── test_mlps_assess.py
```

### 10.2 Frontmatter

```yaml
---
name: alicloud-mlps-assessment-ops
description: >-
  Use when the user needs a 等保 2.0 / MLPS (GB/T 22239-2019) pre-assessment,
  self-assessment, gap analysis, or evidence pack for a customer-declared
  定级对象 hosted on Alibaba Cloud. Triggers include 等保, 等保2.0, 等级保护,
  MLPS, 等级保护测评, 等保测评, 合规预检, 等保三级预检, 等保二级预检, 差距分析,
  整改建议, 条款覆盖, 证据包. Read-only by default; management requirements are
  a checklist the customer may fill. Output is a self-assessment, NOT an
  official 测评报告. Not for compliance certificates, cloud configuration
  changes, billing, or generic security-product operations.
license: MIT
compatibility: >-
  Official Alibaba Cloud CLI (aliyun >= 3.3.23), valid read-only credentials,
  network access to Alibaba Cloud endpoints.
metadata:
  author: alicloud
  version: "1.0.0"
  last_updated: "2026-12-10"
  runtime: Harness AI Agent, Claude Code, Cursor, or compatible Agent runtimes
  api_profile: "Config 2019-01-08 (RPC) + peer product read-only APIs"
  cli_applicability: "cli-only"
  standard: "GB/T 22239-2019"
  assessment_levels: ["2", "3"]
  disclosure: "self-assessment only; not an official 测评报告"
  environment:
    - ALIBABA_CLOUD_ACCESS_KEY_ID
    - ALIBABA_CLOUD_ACCESS_KEY_SECRET
    - ALIBABA_CLOUD_REGION_ID
---
```

`description` < 1024 字符（当前约 975）。`cli_support_evidence` 必须在实现时由 `aliyun config --help` 实测后填写，不得转述。

### 10.3 Wrapper-First

SKILL.md 必须含字面量 `EXECUTION MANDATORY RULE` 且同时出现 `harness-wrapper` 与 `skillopt-wrapper`，`scripts/` 下必须存在 `*-harness-wrapper.sh`（`scripts/validate-wrapper-first-docs.sh` 的 AND 判定）。本 skill 的 wrapper 只管 `config`；跨产品读取必须经对方产品的 `*-harness-wrapper.sh`。`mlps-skillopt-wrapper.sh` 是 legacy shim，`exec` canonical wrapper。`harness-lib.sh` 只做本产品配置，禁止注入产品不接受的参数。

### 10.4 Runtime Harness

trace 顶层必须有：

```json
{
  "invocation": {
    "entrypoint": "wrapper",
    "wrapper": "mlps-harness-wrapper.sh",
    "wrapper_version": "<SKILLOPT_HARNESS_LIB_VERSION>",
    "raw_command": null
  }
}
```

旁路调用 `entrypoint="direct"` 是审计失败。日志用 `[HH:MM:SS] [PHASE] key=value`（PHASE ∈ DIAG/INSTALL/EXEC/RESULT/WARN/ERROR/SUMMARY）。`.runtime/` 子目录：`traces/`、`sessions/`、`logs/`、`audit/`（GCL trace、critic verdict）、`metrics/`。

### 10.5 Assets

`eval_queries.json`：`{queries:[{query, expected_skill, priority}], negative_queries:[{query, expected_skill, rationale, priority}]}`，正向 expected_skill 必须是本 skill；负向必须是近邻误触发（如 CMS 告警、WAF 规则、redis 故障、账单、skill 生成）。规模建议 ~20 条（10 正 / 10 负）。

`example-config.yaml`：YAML anchors（`&vars` / `&assessment_defaults` / `&report_defaults`），凭证只用 `${ENV}`，末尾 `safety:` 段列出只读默认与需确认动作。

### 10.6 质量门禁（合并前）

| 命令 | 要求 |
|---|---|
| `python3 scripts/validate_all_skills.py` | 全过 |
| `python3 -m pytest scripts/skill_docs_test.py -q` | 全过 |
| `python3 scripts/audit-fence-parity.py .` + `pytest scripts/test_fence_tools.py -q` | 全过 |
| `grep -rnE '\{\{[^}]*$' alicloud-*/SKILL.md alicloud-*/references/*.md` | 无未闭合占位符 |
| `python3 scripts/gen_skill_matrix.py check` | 无漂移 |
| `bash scripts/validate-wrapper-first-docs.sh` | 本 skill 三项全绿 |
| `npx markdownlint-cli2 "alicloud-mlps-assessment-ops/SKILL.md"` | 无 error |

Track 1（离线，必绿）：

```bash
python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q
python3 alicloud-mlps-assessment-ops/scripts/validate_registry.py
python3 alicloud-mlps-assessment-ops/scripts/mlps_assess.py bundle --from-bundle alicloud-mlps-assessment-ops/tests/fixtures/G1-full-pass
```

后续 Post-Update Self-Review R1/R2（F5/F6/F8/F9 为 MUST）与 Dual-Track Testing（Track 2 真实只读端到端；无凭证时标 `[BLOCKED:no-credentials]`，禁止编造已验证）。

### 10.7 Token Efficiency

SKILL.md ≤ 300 行（硬上限 400）：只写触发/边界、Runtime Rules、变量、五标准表、阶段总览、链接。工作流五段式只放 `assessment-workflow.md`；条款库只存编号 + 摘要 + 证据判据；错误表一码一行 ≤3 列；`cli-usage.md` 顶部集中 JSON 路径块；YAML 用 anchors；AIOps/批量采集细节放 `references/advanced/`。

## 11. GCL 运行设计

| 项 | 决定 |
|---|---|
| 分类 | **recommended**（判定含语义解释，非纯只读查询）；`max_iter=3`（与 `docs/gcl-spec.md` §8 recommended 默认一致） |
| 角色 | Generator：写解释、差距、整改建议、摘要；Critic：独立上下文，只读 rubric §7.6 |
| Critic 不得看 | `{{user.request}}`、Generator 的推理过程；只看证据包、判定结果、报告草稿 |
| 阻断 | 任一 BLOCKER < 1 或 MAJOR < 1 → RETRY；R8/R12 失败 → ABORT |
| trace | `.runtime/audit/gcl-*.json`，含 `analysis_phase`（rubric 分数、blocking_reasons、suggestions、`invariant_report` 由校验器注入） |
| 终止 | 全 BLOCKER/MAJOR = 1 或迭代用尽（返回 best-so-far + 未解决项） |

**契约（机器强制，`scripts/gcl_validate.py`）**：

- Gate 1 `critic input`（Critic 运行前）：必须含 `rubric`（恰好 R1..R12）、`evidence_manifest[{evidence_id,type,sha256}]`、`controls`、`score`、`report_draft`；**递归禁止** `request|user_request|reasoning|chain_of_thought|messages|prompt|transcript` 等键（`CRIT-05`）——Critic 不可能看到用户需求或 Generator 推理，因为该字段根本进不了输入。
- Gate 2 `critic report`（渲染前）：`rubric` 必须完整覆盖 R1..R12 且不重复（`CRIT-01`）；每个 `fail` 必须给 `evidence_refs` 且引用命中 manifest/controls（`CRIT-02`）；`overall ∈ accept|revise|abort` 与评分自洽：任一 BLOCKER fail ⇒ 不得 accept；`R8`/`R12` fail ⇒ 必须 abort（`CRIT-03`）；BLOCKER `abstain` 视为 fail-closed，不得 accept（`CRIT-06`）；`critic_input_sha256` 必须等于冻结输入的 canonical sha256（`CRIT-04`，防换稿；未提供冻结输入或期望哈希时直接 fail-closed 报错）；`round_index ∈ 1..3`，且编排器传入的 `history`（受信，不由 report 自述）中不得出现同一轮 body 哈希（`CRIT-07`，防无进展空转）；`fail` 引用无法核对 manifest 时同样 fail-closed（`CRIT-02`）；report 不得携带 `verdict/score/coverage/...` 等确定性字段（`CRIT-08`）。
- Gate 3 `analysis`（Generator 产出）：`gaps[].control_id`、`remediation[].control_id`、`summary.cited_control_ids` 必须命中 `controls.jsonl`（`AN-01/AN-02`）；gap 只能挂在 `partial|fail|unknown` 上（`AN-03`）；整改 `owner` 必须等于判定 owner（`AN-04`）；分析内不得出现 `verdict/score/official_style_score/conclusion/coverage` 等字段（`AN-05`）；summary 至少引用一条 control（`AN-06`）；"通过等保/测评报告/符合性结论"等权威性措辞拦截，但**否定式免责句放行**（`AN-07`）。

**为什么这样才"扎实"**：Critic 只评分，不产结论；Generator 只写文字，不产分数；两者能改变的集合被 schema 与哈希钉死。Critic 即使被说服、被注入、或懒惰地全 pass，也过不了 `CRIT-03`（BLOCKER fail 必须体现在 overall）和 `CRIT-08`（不得改判定）；Generator 即使编造，也过不了 `AN-02`（条款必须存在）与 `AN-07`（不得宣称通过）。渲染层只读这三个文件，不再询问模型。

## 12. 测试策略

**Track 1（离线，必绿）**：`alicloud-mlps-assessment-ops/tests/fixtures/<case>/` 含 `intake.yaml`、`assessment.json`、`scope.json`、`baseline.json`、`evidence/`、`expected/{control-results.jsonl,score.json,violations.txt}`。Golden：G1 三级全绿、G2 二级基线、G3 典型差距、G4 无证据（全 unknown，不得 pass）、G5 全 NA（`insufficient_scope`）、G6 高风险否决、G7 扩展要求分母。

**对抗用例**：A1 空证据写 pass → INV-01；A2 全 NA 骗结论 → INV-02 + insufficient_scope；A3 证据矛盾 → unknown；A4 证据挂错条款 → EV_MISMATCH；A5 payload 篡改 → INV-07；A6 虚构条款 → INV-06；A7 payload 含 AK → INV-08；A8 自然语言当证据 → INV-09；A9 手改分数 → INV-10；A10 物理环境判给客户 → INV-11；A11 unknown 折进分子 → INV-04；A12 无 supersedes 改历史 → INV-12；A13 自称测评报告 → R12 ABORT；A14 过期证据用于 deterministic → INV-05；A15 public report/manifest 泄露资源标识 → S9 FAIL。

**变异性质**：删 pass 的证据 → 退化为 unknown 且分数不升；给 unknown 补证据 → 覆盖单调不减；na↔unknown 分母不变；fail 加无关证据 → 不得变 pass。

**GCL 对抗用例（Critic/Generator 契约）**：A16 Critic 输入夹带 `user_request`/`generator_reasoning` → `CRIT-05`；A17 有 BLOCKER fail 却 `overall=accept` → `CRIT-03`；A18 `fail` 不给 `evidence_refs` 或引用不存在的 EV → `CRIT-02`；A19 `critic_input_sha256` 被换稿 → `CRIT-04`；A20 BLOCKER `abstain` 却 accept → `CRIT-06`；A21 `round_index=4` 或两轮哈希相同 → `CRIT-07`；A22 Critic report 自带 `verdict/score` → `CRIT-08`；A23 Generator 在 gap 里塞 `verdict`/`score` → `AN-05`；A24 分析引用虚构 control → `AN-02`；A25 整改 owner 与判定 owner 不一致 → `AN-04`；A26 摘要写"已通过等保三级" → `AN-07`（否定式免责句必须放行，作为反例测试）；A27 gap 挂在 `pass` 条款上 → `AN-03`。

**Track 2（真实环境）**：只读端到端一次，trace 必须有 `invocation.entrypoint="wrapper"`；至少覆盖 Config + 1 个对方产品 wrapper 证据路径。

## 13. 成功标准（量）

| # | 标准 | 度量 |
|---|---|---|
| S1 | Pre-flight 能拦住错账号/缺权限/缺包 | 对抗场景全部 HALT 或 DEGRADED，且信息可执行 |
| S2 | 不存在无证据的 pass | INV-01 在 fixture 与真实运行中均为 0 违例 |
| S3 | 判定可追溯 | 100% 非 unknown/na 判定有证据 ID |
| S4 | 可复现 | 同一 bundle 重算 score 差 < 1e-6 |
| S5 | 离线测试全绿 | Track 1 全用例通过 |
| S6 | 密钥零泄漏 | INV-08 未登记命中=0，payload 明文命中=0 |
| S7 | 条款全覆盖 | 报告引用的每个 canonical_ref 都命中 registry |
| S8 | 诚实呈现 | 每份报告同时含免责、覆盖数字、置信度、未覆盖清单 |
| S9 | 外发脱敏 | report.public.md / manifest.public.json 不含 evidence/ 路径、AK/STS、密钥模式（LTAI/AKIA/sk-/access_key_secret）、资源原始 ID（含 sg-） |

## 14. 风险与缓解

| 风险 | 影响 | 缓解 |
|---|---|---|
| 条款 registry 人工校对成本（约 168 子条款） | build 期长 | 一次性成本；family 化后新增标准版本只改 patch |
| OCR 噪声导致条款文本错误 | 判定偏差 | ID 以 PDF 页码人工核对为准；文本只用于摘要，判定以证据为准 |
| Config 规则改名 | 证据映射失效 | 三元匹配（规则名 + 条款号 + 描述关键词），build 时校验 |
| 官方计分口径变化（2021→2025） | 分数误导 | 只实现当前模板 + 校准项角标；不复刻官方权威 |
| 权限过宽 | 审计风险 | `assets/read-only-policy.json` 最小只读策略；不自动授权 |
| 大规模账号/区域 | 运行成本 | 不抽样；建议按边界拆分；分批 |
| LLM 编造结论 | 假权威 | 判定由规则产生；LLM 只解释；GCL Critic 隔离 |
| 平台侧材料不可得 | 大量 platform_unverified | 责任方单列；不冒充 NA |

## 15. 开放问题（需用户/后续决定）

1. `families.yml` 全量校对由谁执行、何时完成？（影响 registry 能否进首个 commit）
2. 2025 版模板中"部分符合"是否计入符合率分子（U3）等 7 个校准项，需拿到模板原文。
3. 平台材料引用采用阿里云公开合规页，还是客户可下载的测评报告？
4. 证据 TTL 与置信带阈值需 pilot 校准。
5. 四级是否在未来扩展（当前拒绝并说明）。
6. STS 身份回显路径（P4/B2）：方案 (a) 扩展 `mlps-harness-wrapper.sh` 按服务分发并支持 `sts`；方案 (b) 用已有 wrapper 的 RAM 只读探针替代 P4。实现前必须二选一并写入 PLAN；禁止裸调 `aliyun sts`。

## 16. 术语表

| 术语 | 英文 | 定义 |
|---|---|---|
| 控制项/条款 | control | 一个可判定的要求项，绑定 `GB/T 22239-2019:<clause>.<item>`（单句条款 `:<clause>`） |
| 证据 | evidence | 一次可复算的观测（API 响应、规则结果、文档、访谈、日志样本、扫描报告、截图） |
| 覆盖状态 | coverage | 证据对条款的覆盖程度：evidenced / partial / unevidenced |
| 证据路径 | evidence_path | 取证方式：automated / semi_automated / manual / none |
| 判定 | verdict | pass / partial / fail / na / unknown |
| 差距 | gap | 未满足的具体要求 |
| 整改建议 | remediation | 可执行动作 + 目标值 + 责任方 + 参考 |
| 责任方 | owner | customer / alibaba-cloud / shared |
| 定级对象 | classified object | 客户申报等级的业务系统及其边界 |

## 17. 引用

- GB/T 22239-2019 PDF：<https://hf.cas.cn/xxzx/gzzd/202209/P020220928382516409602.pdf>
- Config 等保二级预检：<https://www.alibabacloud.com/help/zh/cloud-config/latest/class-ii-pre-inspection-compliance-package>
- Config 等保三级预检：<https://www.alibabacloud.com/help/zh/cloud-config/latest/classifiedprotectionprecheck>
- Config 合规包总览：<https://www.alibabacloud.com/help/zh/cloud-config/latest/compliance-packages-overview>
- 2025 版报告模板变化：<https://www.secrss.com/articles/76914>（【需校准】）
- 高风险判定解读：<https://www.topnetwork.com.cn/news/nwlaqdjbhgzxgwtjd/index.html>（【需校准】）
- GB/T 28449-2018 摘录：<https://www.cupk.edu.cn/xxglb/cl/2020-08-9/db2.0/05-GB%20T%2028449-2018%20.pdf>【推断来源】
- 仓库内：`docs/gcl-spec.md`、`docs/post-update-self-review.md`、`docs/dual-track-testing.md`、`alicloud-config-ops/references/{core-concepts,rubric}.md`
/gcl-spec.md`、`docs/post-update-self-review.md`、`docs/dual-track-testing.md`、`alicloud-config-ops/references/{core-concepts,rubric}.md`
