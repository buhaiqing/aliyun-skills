<!-- markdownlint-disable MD003 MD013 MD022 MD024 MD034 MD041 MD060 -->

# Assessment Workflow — 五阶段编排

本文件是 `SKILL.md` 指向的可执行流程。每阶段固定四段：**前置条件 → 执行 → 校验 → 恢复**。
所有 CLI 走 wrapper（本 skill 的 `./scripts/mlps-harness-wrapper.sh`，或对应产品 skill 的 wrapper）；
所有运行产物落 `.runtime/sessions/{{env.ASSESSMENT_SESSION_ID}}/`，**禁止提交**。

| # | 阶段 | 产出 | 出口门禁 |
|---|---|---|---|
| 1 | Pre-flight（P1–P13） | 预检结论、降级标记 | 任一 HALT 条件成立即停 |
| 2 | Intake + 边界解析（Q1–Q12） | `intake.yaml` → `assessment.json`、`scope.json` | 边界非空、必填齐全、用户回显确认 |
| 3 | 证据采集 | `evidence/EV-*.json` + `index.jsonl` | 无密钥泄漏、payload 哈希一致、TTL 未过期 |
| 4 | 判定与计分 | `controls.jsonl`、`score.json` | `validate --bundle` exit 0 |
| 5 | GCL 分析 + 报告 | `analysis.json`、`critic-*.json`、`report.md`、`report.public.md` | rubric 全 BLOCKER/MAJOR 通过 |

```bash
# 会话目录（所有阶段的根）
SESSION=".runtime/sessions/{{env.ASSESSMENT_SESSION_ID}}"
mkdir -p "$SESSION"/{evidence,audit,logs}
```

## Stage 1 — Pre-flight（先验证，再提问）

**前置条件**：无。本阶段必须在任何提问、任何采集之前完成；P13 也在 intake 时检查，不在报告末尾补。

```bash
test -x ./scripts/mlps-harness-wrapper.sh || { echo "HALT: wrapper missing (native aliyun forbidden)"; exit 1; }
: "${ALIBABA_CLOUD_ACCESS_KEY_ID:?HALT}" "${ALIBABA_CLOUD_ACCESS_KEY_SECRET:?HALT}" \
  "${ALIBABA_CLOUD_REGION_ID:?HALT}"
./scripts/mlps-harness-wrapper.sh sts GetCallerIdentity
./scripts/mlps-harness-wrapper.sh DescribeComplianceSummary
./scripts/mlps-harness-wrapper.sh DescribeConfigurationRecorder
./scripts/mlps-harness-wrapper.sh ListConfigRules --PageSize 100
./scripts/mlps-harness-wrapper.sh config GetDiscoveredResourceCounts --GroupByKey Region
```

| # | 检查 | 期望 | 失败处理 |
|---|---|---|---|
| P1 | CLI 版本（`aliyun version`，非产品 API，不经 wrapper） | `>= 3.3.23` | HALT + 安装命令 |
| P2 | Wrapper 就绪 | 可执行 | HALT；禁止裸调 |
| P3 | 凭证（`{{env.ALIBABA_CLOUD_ACCESS_KEY_ID}}` 等三项非空） | 三项均非空 | HALT；**永不索取明文** |
| P4 | 身份回显（`sts GetCallerIdentity`） | 打印 AccountId / Arn，用户逐字确认为被评估账号 | HALT |
| P5 | Config 只读权限 | 无 `Forbidden` | HALT + 缺失 action 清单 |
| P6 | Config 记录器 | `REGISTERED` | DEGRADED（**不自行开启**） |
| P7 | 等保预检包 | `ListConfigRules` 能枚举出 7.1.x / 8.1.x 映射 | DEGRADED（相关条款 `unknown`） |
| P8 | SAS 可用（`../alicloud-sas-ops/scripts/sas-harness-wrapper.sh DescribeCheckWarningSummary`） | 正常返回 | DEGRADED + "SAS 证据面缺失" |
| P9 | ActionTrail（`../alicloud-actiontrail-ops/scripts/actiontrail-harness-wrapper.sh DescribeTrails`） | 至少一条全地域全事件跟踪且投递中 | DEGRADED |
| P10 | 区域合法 | 每个 region 计数调用可返回（含 0） | REASK / HALT |
| P11 | 边界可解析 | 计数非空 | REASK（**不把空当无风险**） |
| P12 | 动作白名单 | 每个 action 命中 `assets/read-only-policy.json` | HALT |
| P13 | 输出转换器（仅当要 docx/xlsx/pdf） | docx → pandoc 或 python-docx；xlsx → `python3 -c "import openpyxl"`；pdf → pandoc + xelatex + CJK 字体 | DEGRADED；用户声明"只要该格式"时 HALT |

**校验**：把 P1–P13 的结论写成 `[SUMMARY]` 行；任一 DEGRADED 记 `coverage_limited=true`
（首页横幅 + manifest 标 degraded + 置信带不得为 `high`）。

**恢复**：`Forbidden` → 给最小只读 RAM 授权清单后 HALT；`Throttling.User` → wrapper 已做有界退避，
仍失败则 DEGRADED 并记录缺哪个证据面；账号不对 → HALT，换账号重跑，**不得**继续。

## Stage 2 — Intake 与边界解析

**前置条件**：Stage 1 无 HALT；`{{user.system_name}}` 与级别尚未采集或来自 `--config <file>`。

### 2.1 一次问完（Q1–Q12，问一次、复用）

| # | 变量 | 问题 | 答案不同会改变什么 |
|---|---|---|---|
| Q1 | `system_name` | 定级对象正式名称？ | 标题、产物命名、默认边界提示 |
| Q2 | `level` | 定级级别 2/3？ | 条款集与分母；**绝不由资源推断**；4 → HALT 并说明 |
| Q3 | `level_basis` | 定级依据/备案号（如有）？ | 免责措辞与置信度说明 |
| Q4 | `responsibility_scope` | 责任范围：客户侧/共担/含平台侧？ | 责任方列；只有含平台侧才处理平台材料 |
| Q5 | `scope` | 账号、地域、VPC、资源组、标签、显式 include/exclude？ | 证据范围与运行成本；**分母不变**（分母是条款数） |
| Q6 | `non_cloud_assets` | 有无自建 IDC/线下部分？ | 未覆盖清单与免责追加 |
| Q7 | `purpose` | 报告用途/受众？ | 整改建议深度、脱敏级别、分享分级 |
| Q8 | `management.materials` | 管理材料是否提供、什么格式？ | 管理清单语义；provided 才生成管理文档产物 |
| Q9 | `output.formats` | 需要哪些格式？ | 产物集与 P13 检查时点 |
| Q10 | `output.language` | 报告语言？ | 摘要与免责语言 |
| Q11 | `as_of` | 评估基准日？ | 快照时点与证据时效 |
| Q12 | `existing_evidence` | 已有测评报告/整改记录可复用？ | 复用只提升**覆盖**，不提升置信度（来源未核验） |

- 一次问完并回显确认："对象 / 级别 / 边界 / 基准日 / 格式 / 语言"；确认后**不再重复问**。
- `--config <file>`（schema 见 `assets/example-config.yaml`）：配置文件优先于交互回答并打 `[WARN]`。
- `--non-interactive` 缺必填：一次列全后 HALT，禁止运行中途才发现 `level=5`。

**输入归一化**：`intake.yaml` 保存原始回答；回显确认后生成**不可变** `assessment.json`
（`assessment_id`、`declared_level`、`object_scope`、`accounts[]`、`regions[]`、`report_format[]`、
`language`、`as_of`、`user_confirmation[]`、`level`）。后续各层只读 `assessment.json`。

### 2.2 边界解析

```text
归一化（展开单值简写 → 去重 → exclude 优先 → boundary_digest = sha256(规范化参数)）
  → 计数确认（GetDiscoveredResourceCounts / SAS 资产数 / resourcemanager ListAccounts；不拉全量明细）
  → 决策（下表）→ 写 scope.json
```

| 观测 | 动作 |
|---|---|
| 全部为 0 | REASK，打印已用条件与候选；**禁止输出"无风险"** |
| 部分 region 为 0 | 展示分区域计数，用户确认是否保留 |
| 有资源但无名称/标签命中 | 展示候选表（前 20 + 总数）要求勾选 |
| 去重后 > 5000 | 不抽样（抽样破坏覆盖率语义）；建议按 VPC / 资源组 / tag 拆分 |
| 账号越权 | HALT，或从边界移除并记录选择 |
| include / exclude 冲突 | exclude 优先 + `[WARN]`，写入 `scope.json.conflicts` |

`scope.json` 字段：`resolved_at`、`boundary_digest`、`accounts[]`、`regions[]`、`vpc_ids[]`、
`resource_group_ids[]`、`counts`、`dedupe`、`zero_regions[]`、`unresolved_warnings[]`、`mode`。
**资源数不是覆盖分母。**

**校验**：`assessment.json` 的级别 ∈ {2,3}；边界计数非空；回显项与 `user_confirmation[]` 一致。

**恢复**：REASK 最多 2 轮；第 3 轮转非交互并 HALT。级别缺失 → HALT，禁止默认按 3 级跑。

## Stage 3 — 证据采集（只读、wrapper-first）

**前置条件**：`assessment.json` 与 `scope.json` 已冻结；P12 白名单通过。

按域取证（每个 probe 只取一项事实，`params_ref` 单独落盘）：

| domain | 主路径 | 代表 probe（经 wrapper） |
|---|---|---|
| `PHY` | manual + 平台材料 | 公共云：`platform_attestation` + 合规页引用；自建机房：现场检查表 |
| `NET` | automated + semi | `./scripts/mlps-harness-wrapper.sh ListConfigRules --RiskLevel 1` |
| `BND` | automated | `./scripts/mlps-harness-wrapper.sh ListConfigRules --ComplianceType NON_COMPLIANT`；安全组/ACL/公网暴露规则 |
| `CMP` | automated + semi | Config 规则 + `../alicloud-sas-ops/scripts/sas-harness-wrapper.sh DescribeCheckWarningSummary` |
| `CTR` | semi | `../alicloud-actiontrail-ops/scripts/actiontrail-harness-wrapper.sh DescribeTrails` + 人工确认集中管控 |
| `POL`/`ORG`/`PER`/`BLD`/`OPS` | manual_doc | 管理清单材料；未提供 → 主口径 `unknown` |
| `CLOUD` | manual + platform | Config 合规包 **0 条**云扩展规则；只能平台材料/文档 |

单条证据的写入顺序（顺序不可颠倒，否则 INV-07/08 必挂）：

1. wrapper 调用产出原始响应（trace 顶层必须 `invocation.entrypoint="wrapper"`）。
2. **收集即脱敏**：按 JSON Pointer 删除敏感字段，Pointer 写进 `redactions`。
3. 存 `EV-xxxx.params.json`（请求参数）与 `EV-xxxx.payload.json`（脱敏后响应）。
4. 计算 `payload_sha256`；写 `source.trace_id`（对齐 wrapper trace）。
5. 写 `claims`（`path` + `op=eq` + `value`）；文档类另写 `span_ref` + `extractor_version`。
6. 写 `freshness`（`as_of`、`ttl_hours`、`stale`）并核对 [TTL 表](evidence-mapping.md)。
7. append 到 `evidence/index.jsonl`，再写 `EV-xxxx.json`（两者内容必须一致）。

```bash
# 采集后立即自检：孤儿证据、payload 哈希、密钥泄漏
python3 scripts/mlps_assess.py validate --bundle "$SESSION"
```

**校验**：`index.jsonl` 每条 `evidence_id` 唯一且 `control_ids ⊆ baseline`；payload 哈希一致；
payload 明文密钥命中 = 0（命中必须已登记在 `redactions`）；`summary_only` 记录未被用作 `pass`。

**恢复**：
`Forbidden` → 记录缺失证据面，DEGRADED 继续（相关条款落 `unknown`），不申请写权限。
`Throttling.User` → wrapper 退避重试；仍失败则 DEGRADED。
`ConfigNotEnabled`（P6 未通过）→ DEGRADED，Config 证据面整体缺失。
证据过期 → 重新取证；不能重取则保持 `interpretive`，并禁止 `deterministic`（INV-05）。

## Stage 4 — 判定与计分（确定性，LLM 不得介入）

**前置条件**：基线 `index.json` 已构建并与 `baseline_version` 对齐；证据校验通过。

```bash
python3 scripts/mlps_assess.py judge  --bundle "$SESSION"   # → controls.jsonl
python3 scripts/mlps_assess.py score  --bundle "$SESSION"   # → score.json
python3 scripts/mlps_assess.py validate --bundle "$SESSION" # exit 0 才可继续
```

判定树顺序（摘要，全文见 [evidence-mapping.md](evidence-mapping.md) 与 SPEC §7.4）：

1. 合法 NA → `na`；2. 无证据 → `unknown`；3. 逐 spec 复算 → `raw`，再按 `mapping_strength` 封顶；
4. 证据冲突 → `unknown`；5. 仅截图/访谈 → 最高 `partial`；5b. 文档缺 span → 不可作 `pass`；
5c. 必需分项缺失 → `unknown`；6. 语义判断 → `interpretive` + 引用证据。

| 违例 | 含义 | 修复动作 |
|---|---|---|
| `INV-01` | pass 缺证据/证据不存在 | 补证据或降级为 `unknown` |
| `INV-02` | NA 缺理由/批准/平台材料 | 补 `na_justification`；平台条款补 attestation |
| `INV-03` | 无证据却有判定 | 回 Stage 3 取证 |
| `INV-04/10` | 分数不可复算、分母错 | 重跑 `score`；禁止手改 `score.json` |
| `INV-05` | 证据无 `collected_at`/在未来/过期，或非机器证据宣称 deterministic | 重新取证；`interpretive` 也不能使用过期证据 |
| `INV-06` | 孤儿证据（control 不在基线） | 修映射或删证据 |
| `INV-07/08` | payload 哈希不符 / 未登记密钥 | 重新落盘并脱敏、登记 `redactions` |
| `INV-09` | 用纯结论文件支撑 pass | 换可复算证据 |
| `INV-11` | partial/fail 缺 gap/action/owner | 补齐；owner 必须与基线一致 |
| `INV-12` | 改历史行 | 追加新行 + `supersedes` |
| `INV-13` | registry spec 为 partial，config_rule 证据被抬到 pass（含自报 full） | 降回 `partial`，或补 `semantic_equivalence_justified` + `approved_by` |
| `INV-14` | 文档 span 无法解析 | 重抽取并给 verbatim excerpt + offsets + 哈希 |
| `INV-15` | 缺必需分项 | 补齐分项证据或降 `unknown` |
| `INV-16` | 弱证据（screenshot/interview）被抬到 pass | 降为 `partial` 或补机器证据 |
| `EV_MISMATCH` | 证据挂错条款 | 用正确 kind 重新取证，禁止放宽 spec |

**校验**：`validate` exit 0；`score.json` 的 `counts` 与 `matrix.json` 一致；结论按
[coverage-scoring.md](coverage-scoring.md) §5 顺序复算无误。

**恢复**：任何 INV 失败都回对应上游阶段；只允许"追加 + supersede"，禁止原地改 `controls.jsonl`。
被 `EV_MISMATCH` 降级的条款不得用手工 verdict 复原。

## Stage 5 — GCL 分析与报告

**前置条件**：Stage 4 的 `validate` exit 0；`controls.jsonl` / `score.json` 冻结。

角色分工（`max_iter=3`）：

| 角色 | 只做 | 禁止 |
|---|---|---|
| Generator | 写 `analysis.json`：`gaps[]`、`remediation[]`、`summary` | 写 verdict/score/coverage/confidence（AN-05） |
| Critic | 盲评 R1–R12，输出 `critic-report.json` | 看用户请求、Generator 推理（CRIT-05） |
| 机器门 | `gcl_validate.py` 校验结构、引用、授权措辞 | 代替语义判断 |

```bash
# 1) Critic 输入冻结后才允许 Critic 运行（禁止把 request/reasoning 塞进去）
python3 scripts/gcl_validate.py input  "$SESSION/critic-input.json"
# 2) Critic 报告自检（绑定冻结输入哈希 + 历史轮次）
python3 scripts/gcl_validate.py report "$SESSION/critic-report.json" \
  --critic-input "$SESSION/critic-input.json"
# 3) Generator 分析只允许写解释，不得自带判定/分数
python3 scripts/gcl_validate.py analysis "$SESSION/analysis.json" "$SESSION/controls.jsonl"
```

| 结果 | 动作 |
|---|---|
| 全 BLOCKER/MAJOR 通过 | 进入渲染 |
| 任一 BLOCKER fail，或 MAJOR < 1 | RETRY（最多 3 轮，写 `audit/gcl-*.json`） |
| R8（密钥泄漏）或 R12（自称测评报告）fail | **ABORT**，不出报告，清理外发候选 |
| 3 轮用尽 | 交 best-so-far + 未解决项清单，结论降级并标注 |

```bash
# 内部全量报告 → 对外脱敏版（后者同时写 manifest.public.json）
python3 scripts/mlps_assess.py render --bundle "$SESSION" --format md
python3 scripts/mlps_assess.py render --bundle "$SESSION" --format public-md
```

**校验**：`report.md` 含免责首行 + 执行摘要 + 覆盖总览 + 条款矩阵 + 责任划分 + 附录；
摘要计数与 `matrix.json` 逐行对账；尾句逐字为 `本报告为预评估/自评估，不是等保测评报告。`；
`report.public.md` / `manifest.public.json` 不含 `evidence/` 路径、AK/STS、资源原始 ID。

| 产物 | 分享级别 |
|---|---|
| `report.public.md`、脱敏 docx/pdf | 可外发（人工确认后） |
| `report.md`、`matrix.*`、`evidence/*`、`intake.yaml`、`assessment.json`、`scope.json`、`redaction-map.json`、`run.log` | **禁止外发** |
| `manifest.public.json` | 仅 evidence_id/type/时间/sha256/条款 |

**恢复**：R8/R12 → 定位泄漏或措辞后重跑（不得只删字）；渲染与摘要不一致 → 重跑 `render`，
**禁止**手改报告数字；外发要求超出脱敏能力 → 拒绝并说明。

## 端到端（Track 1 离线可复跑）

```bash
SESSION=".runtime/sessions/{{env.ASSESSMENT_SESSION_ID}}"
python3 scripts/mlps_assess.py judge  --bundle "$SESSION"
python3 scripts/mlps_assess.py score  --bundle "$SESSION"
python3 scripts/mlps_assess.py validate --bundle "$SESSION"
python3 scripts/mlps_assess.py render --bundle "$SESSION" --format md
python3 scripts/mlps_assess.py bundle --from-bundle "$SESSION"   # 离线重算，recomputed=true
```

## 失败语义与日志

| 类别 | 定义 | 行为 |
|---|---|---|
| HALT | 前提不成立，继续会出错 | 停止；给缺项与修复命令；**不生成报告正文** |
| DEGRADED | 可继续但证据面缺失 | 继续；`coverage_limited=true`；横幅 + manifest 标记；置信度下调 |
| REASK | 输入可修 | 结构化重问，最多 2 轮；第 3 轮转非交互并 HALT |

日志行格式 `[HH:MM:SS] [PHASE] key=value`，`PHASE ∈ DIAG/INSTALL/EXEC/RESULT/WARN/ERROR/SUMMARY`；
写 `$SESSION/run.log`。每次 wrapper 调用后自查 trace 顶层 `invocation.entrypoint` 是否为 `wrapper`
（`direct` 即审计失败，回 Stage 1 修调用路径）。
