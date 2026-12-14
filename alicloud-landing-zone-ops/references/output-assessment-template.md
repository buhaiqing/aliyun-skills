# 评估结果文档模板（Landing Zone）

> 契约镜像：本文档逐条落实 `assets/deliverable-contract.yaml`（`contract_version: 1.0`）。
> 产出文件名 `lz-assessment-<slug>.md`；章节标题、字段名、状态词、列名不得改写。
> 配套产出 `lz-implementation-<slug>.md`（实施文档），其验收清单必须回引本文档的 `G-xx`。

## 使用方式

**产出两份文档**：评估文档回答「能不能做、缺什么、有什么风险、多少钱」；实施文档回答「按什么顺序做、每步怎么验收、破坏性操作怎么确认」。

**评估分两层，两层都写进 `## 3. 差距评估`**：

| 层 | 判定对象 | 需要凭证 | 缺凭证时 | 覆盖的差距类型 |
|----|---------|---------|---------|--------------|
| A 层（诉求侧） | 用户诉求 vs 蓝图定义，离线可判 | 否 | 正常判 `ok` / `gap` | 蓝图匹配、13 个搭建项齐全度、必选项缺失、行业合规包建议 |
| B 层（环境侧） | 真实云环境当前状态 | 是 | 一律 `blocked` + `[BLOCKED:no-credentials]` | RD 是否开通、核心账号是否存在、投递是否就位、护栏是否生效 |

**执行顺序**：

1. 解析用户诉求 → 填 `## 1. 诉求解读` 的 7 个字段（字段名照抄契约）。
2. 做 A 层：选蓝图 → 比对 13 个搭建项 → 标必选项缺失 → 给行业合规包建议 → 写 `## 2. 蓝图匹配` 与 `## 3.` 的 A 层行。
3. 有凭证再做 B 层：跑只读探针（`aliyun governance get-governance-service-status --biz-region-id <region>`、`aliyun resourcemanager GetResourceDirectory`）→ 写 `## 3.` 的 B 层行。
4. 无凭证时 B 层行状态写 `blocked`、证据列写 `[BLOCKED:no-credentials]`；不得写 `ok`，也不得用 `unknown` 混过去。
5. 写 `## 4. 风险` / `## 5. 成本` / `## 6. 结论与路线`。

**三条硬约束**：

- 状态词封闭：`ok` / `gap` / `blocked` / `unknown`，不得自造近义值。
- 证据列只有三种合法形态：`aliyun ...` 命令、`[BLOCKED:no-credentials]`、`证据:<路径>`。
- 每个 `G-xx` 必须回引 `## 1.` 的字段名（契约 R1）；每个 `gap` 行必须有非空证据（R2）；每个 `blocked` 行必须带标记（R3）。

## 模板骨架

```text
# Landing Zone 评估结果 — {{user.org_name}}

## 0. 元信息

| 字段 | 值 |
|------|-----|
| 输入摘要 | {{user.request_summary}} |
| 取证时间 | {{output.evidence_time}} |
| 凭证状态 | {{output.credential_state}} |
| 契约版本 | 1.1 |

评估层级：A 层（诉求侧，离线可判）= {{output.layer_a_state}}；B 层（环境侧，需凭证）= {{output.layer_b_state}}

## 1. 诉求解读

| 字段 | 用户诉求 | 判定依据 |
|------|---------|---------|
| 业务目标 | {{user.business_goal}} | {{output.goal_source}} |
| 行业与合规 | {{user.industry_compliance}} | {{output.compliance_source}} |
| 账号规模 | {{user.account_scale}} | {{output.scale_source}} |
| 网络要求 | {{user.network_requirement}} | {{output.network_source}} |
| 审计要求 | {{user.audit_requirement}} | {{output.audit_source}} |
| 身份要求 | {{user.identity_requirement}} | {{output.identity_source}} |
| 约束条件 | {{user.constraints}} | {{output.constraint_source}} |

## 2. 蓝图匹配

### 候选蓝图

| 蓝图 | 是否入选 | 匹配理由 | 未选项理由 |
|------|---------|---------|-----------|
| standard | {{output.bp_standard_pick}} | {{output.bp_standard_why}} | {{output.bp_standard_no}} |
| standard-cen | {{output.bp_cen_pick}} | {{output.bp_cen_why}} | {{output.bp_cen_no}} |
| cloud-native | {{output.bp_cn_pick}} | {{output.bp_cn_why}} | {{output.bp_cn_no}} |
| finance | {{output.bp_finance_pick}} | {{output.bp_finance_why}} | {{output.bp_finance_no}} |
| medical | {{output.bp_medical_pick}} | {{output.bp_medical_why}} | {{output.bp_medical_no}} |

### 结论

选定蓝图：{{output.selected_blueprint}}。依据字段：{{output.selected_basis_fields}}

## 3. 差距评估

### A 层：诉求侧（离线可判）

| ID | 差距项 | 现状 | 期望 | 状态 | 证据 |
|----|--------|------|------|------|------|
| G-01 | 业务目标｜蓝图匹配 | {{output.g01_now}} | {{output.g01_want}} | {{output.g01_status}} | {{output.g01_evidence}} |
| G-02 | 账号规模｜13 个搭建项齐全度 | {{output.g02_now}} | {{output.g02_want}} | {{output.g02_status}} | {{output.g02_evidence}} |
| G-03 | 业务目标｜必选项缺失 | {{output.g03_now}} | {{output.g03_want}} | {{output.g03_status}} | {{output.g03_evidence}} |
| G-04 | 行业与合规｜行业合规包建议 | {{output.g04_now}} | {{output.g04_want}} | {{output.g04_status}} | {{output.g04_evidence}} |

### B 层：环境侧（需凭证；无凭证时状态写 blocked，证据列写 [BLOCKED:no-credentials]）

| ID | 差距项 | 现状 | 期望 | 状态 | 证据 |
|----|--------|------|------|------|------|
| G-05 | 账号规模｜RD 是否开通 | {{output.g05_now}} | {{output.g05_want}} | {{output.g05_status}} | {{output.g05_evidence}} |
| G-06 | 账号规模｜核心账号是否存在 | {{output.g06_now}} | {{output.g06_want}} | {{output.g06_status}} | {{output.g06_evidence}} |
| G-07 | 审计要求｜投递是否就位 | {{output.g07_now}} | {{output.g07_want}} | {{output.g07_status}} | {{output.g07_evidence}} |
| G-08 | 业务目标｜护栏是否生效 | {{output.g08_now}} | {{output.g08_want}} | {{output.g08_status}} | {{output.g08_evidence}} |

## 4. 风险

| ID | 风险 | 影响 | 可能性 | 缓解 |
|----|------|------|--------|------|
| K-01 | {{output.k01_risk}} | {{output.k01_impact}} | {{output.k01_likelihood}} | {{output.k01_mitigation}} |

## 5. 成本

| ID | 计费项 | 计费方式 | 量级估算 | 释放方式 |
|----|--------|---------|---------|---------|
| C-01 | {{output.c01_item}} | {{output.c01_mode}} | {{output.c01_scale}} | {{output.c01_release}} |

## 6. 结论与路线

- 总体结论：{{output.conclusion}}
- 阶段划分：{{output.phases}}
- 前置条件：{{output.preconditions}}
- 阻塞项：{{output.blockers}}
```

## 完整示例

示例文件：`lz-assessment-manufacturing-30.md`。诉求：某离散制造企业 30 个业务账号，要统一审计与护栏，非金融行业、无金融合规包要求，预算敏感。

## 0. 元信息

| 字段 | 值 |
|------|-----|
| 输入摘要 | 离散制造企业（约 500 人）现有 30 个业务阿里云账号，要求统一资源目录、统一审计采集与合规护栏；无金融或医疗行业强制合规要求；预算敏感 |
| 取证时间 | 2026-12-14 10:33 CST |
| 凭证状态 | 无有效管理账号凭证（未提供 AccessKey 与 Secret） |
| 契约版本 | 1.1 |

评估层级：A 层（诉求侧，离线可判）已完成 8 行；B 层（环境侧，需凭证）5 行全部 `blocked`。

## 1. 诉求解读

| 字段 | 用户诉求 | 判定依据 |
|------|---------|---------|
| 业务目标 | 30 个业务账号纳入统一资源目录，统一审计采集与合规护栏，取消各账号自建审计链路 | 用户原话「要统一审计与护栏」 |
| 行业与合规 | 离散制造行业；无金融或医疗行业强制合规包要求；等保 2.0 二级目标由用户提出但未确认级别 | 用户原话「金融合规不涉及」+ 用户自述行业 |
| 账号规模 | 30 个业务账号（已有，需邀请入目录）+ 4 类核心账号（财务、日志、安全、共享服务）+ 1 个管理账号，合计约 35 个 | 用户原话「30 个业务账号」+ 蓝图核心账号定义 |
| 网络要求 | 无统一南北向出入口诉求，无跨账号互通诉求 | 用户诉求中未出现网络与互通诉求 |
| 审计要求 | 操作审计与配置审计统一投递到日志账号；服务日志统一投递未提 | 用户原话「统一审计」+ 未提服务日志 |
| 身份要求 | 云 SSO 统一登录，预置 Administrator、Iam、Billing、AuditAdministrator 等访问配置 | 用户原话「统一审计与护栏」隐含统一身份 |
| 约束条件 | 预算敏感：不引入云企业网络与 DMZ，不部署企业级 ACK，投递优先 SLS 并压低存储与索引成本 | 用户原话「预算敏感」 |

## 2. 蓝图匹配

### 候选蓝图

| 蓝图 | 是否入选 | 匹配理由 | 未选项理由 |
|------|---------|---------|-----------|
| standard | 入选 | 覆盖账号规模诉求的骨架、审计要求与护栏诉求，且不引入网络与集群成本 | — |
| standard-cen | 未入选 | — | 网络要求未提出统一出入口或跨账号互通，CEN 实例与转发路由器带宽费与预算敏感冲突 |
| cloud-native | 未入选 | — | 无容器平台诉求；ACK Pro 集群管理费与节点费超出预算敏感约束 |
| finance | 未入选 | — | 离散制造行业，行业与合规字段未提出金融合规包要求 |
| medical | 未入选 | — | 离散制造行业，行业与合规字段未提出 GxP 或医疗生物合规包要求 |

### 结论

选定蓝图：`standard`。依据字段：业务目标、账号规模、审计要求、约束条件、网络要求、行业与合规。

## 3. 差距评估

### A 层：诉求侧（离线可判）

| ID | 差距项 | 现状 | 期望 | 状态 | 证据 |
|----|--------|------|------|------|------|
| G-01 | 业务目标｜蓝图匹配（本轮不做：见 §6 阶段划分） | 诉求为多账号骨架 + 统一审计 + 护栏，未含网络与容器 | standard 蓝图覆盖上述三项诉求 | ok | 证据:references/blueprints-and-build-items.md |
| G-02 | 账号规模｜13 个搭建项齐全度 | 13 个搭建项中，与本诉求相关的为 8 项：创建管理账号、开通资源目录、创建资源夹、创建核心账号、邀请已有账号、设置云 SSO、操作审计统一日志投递、启用防护规则 | 上述 8 项全部纳入实施范围，其余 5 项按网络要求与约束条件排除 | ok | 证据:references/core-concepts.md |
| G-03 | 业务目标｜必选项缺失 | 护栏档位未在诉求中指定 | 必选 7 条默认开启（资源目录全局 108 条作用节点中的必选档、Core 文件夹 5 条、日志账号 3 条），不可关闭 | unknown | 证据:references/guardrail-rules.md |
| G-04 | 行业与合规｜行业合规包建议（本轮不做：见 §6 阶段划分） | 离散制造行业 | 不引入金融或医疗生物行业合规包；保留等保 2.0 相关防护规则在推荐档内 | ok | 证据:references/blueprints-and-build-items.md |
| G-05 | 约束条件｜云企业网络（本轮不做：见 §6 阶段划分） | 蓝图 standard 不含 CEN | 本方案不启用云企业网络与 DMZ | ok | 证据:references/blueprints-and-build-items.md |
| G-06 | 约束条件｜企业级 ACK（本轮不做：见 §6 阶段划分） | 蓝图 standard 不含 ACK | 本方案不部署企业级 ACK 集群 | ok | 证据:references/core-concepts.md |
| G-07 | 审计要求｜投递目的地（本轮不做：见 §6 阶段划分） | 诉求未指定 OSS 或 SLS | 统一投递到日志账号的 SLS，Logstore 数量与保存期按可核算口径设定 | gap | 证据:references/audit-log-delivery.md |
| G-08 | 账号规模｜邀请时效 | 30 个已有账号需邀请入目录 | 邀请邮件 12 小时确认时效；按每批不超过 10 个账号分批，预留 24 小时确认窗口 | gap | aliyun resourcemanager ListAccounts |

### B 层：环境侧（需凭证；本次无凭证）

| ID | 差距项 | 现状 | 期望 | 状态 | 证据 |
|----|--------|------|------|------|------|
| G-09 | 账号规模｜RD 是否开通 | 未探测 | 资源目录已开通，管理账号为根，Core 与 Applications 资源夹存在 | blocked | [BLOCKED:no-credentials] |
| G-10 | 账号规模｜核心账号是否存在 | 未探测 | 财务、日志、安全、共享服务 4 类核心账号存在，日志账号默认启用且不可关闭 | blocked | [BLOCKED:no-credentials] |
| G-11 | 审计要求｜投递是否就位 | 未探测 | 操作审计多账号跟踪 `landingzone-enterprise` 与配置审计全局账号组 `enterprise` 已创建并指向日志账号 | blocked | [BLOCKED:no-credentials] |
| G-12 | 业务目标｜护栏是否生效 | 未探测 | 116 条规则按档位开启，必选 7 条处于开启态 | blocked | [BLOCKED:no-credentials] |
| G-13 | 身份要求｜云 SSO 是否初始化 | 未探测 | 云 SSO 目录已创建，9 个内置访问配置已就位 | blocked | [BLOCKED:no-credentials] |

## 4. 风险

| ID | 风险 | 影响 | 可能性 | 缓解 |
|----|------|------|--------|------|
| K-01 | 邀请已有账号的邮件确认 12 小时时效 | 成员账号未按时确认则未入目录，30 账号批量落地受阻 | 高 | 每批不超过 10 个账号，预留 24 小时确认窗口，落地后用 `aliyun resourcemanager ListAccounts` 核对成员数 |
| K-02 | 防护规则作用域未绑根资源夹 | 资源目录全局 108 条规则不覆盖全部成员账号，护栏形同虚设 | 中 | 验收时用 `证据:聚合规则清单无 CLI ⇒ SDK config-20200907` 核对账号组为 `enterprise` 且作用域覆盖全部成员 |
| K-03 | 存量资源触发护栏命中（如 AccessKey、MFA、安全组端口） | 30 个业务账号的存量资源被判不合规，业务受扰 | 高 | 先只读统计命中项，再按资源目录全局、Core 文件夹、日志账号三档分批启用 |
| K-04 | 投递目标缺失导致统一投递配置失败 | 审计事件无落点，统一审计目标落空 | 中 | 投递配置排在日志账号与 Logstore 创建之后执行 |
| K-05 | SLS 存储与索引费用随审计事件量增长 | 超出预算敏感约束 | 中 | 设定 Logstore 保存期与索引范围，按基线事件量出月度费用上限 |
| K-06 | 凭证缺失使 B 层结论不可用 | 实施计划缺真实基线，执行后可能返工 | 高 | 索取管理账号只读凭证后重跑 B 层探针；凭证到位前不进入执行阶段 |

## 5. 成本

| ID | 计费项 | 计费方式 | 量级估算 | 释放方式 |
|----|--------|---------|---------|---------|
| C-01 | SLS Logstore（操作审计与配置审计投递） | 按 Logstore 存储量与索引量计费 | 30 账号事件量下，月度存储在 GB 量级 | 调整保存期；删除 Logstore 属破坏性操作，需用户确认 |
| C-02 | OSS Bucket（审计日志归档） | 存储费 + 请求费 | 仅在选择 OSS 投递时产生，与保留期和事件量相关 | 删除 Bucket 属破坏性操作，需用户确认 |
| C-03 | 资源目录、资源夹、核心账号、防护规则、云 SSO | 无额外费用 | 0 元 | 无释放动作，随账号生命周期保留 |
| C-04 | 现有 30 个业务账号的业务资源 | 沿用原计费口径 | 与纳入目录前一致，不因入目录变化 | 不涉及新增资源 |
| C-05 | 云企业网络实例与转发路由器 | 实例费 + 带宽费 | 本方案不启用 | 未创建，无需释放 |
| C-06 | 企业级 ACK Pro 集群 | 集群管理费 + 节点费 | 本方案不部署 | 未创建，无需释放 |

## 6. 结论与路线

- 总体结论：诉求可由 `standard` 蓝图承载。A 层 8 项差距中 6 项 `ok`、2 项 `gap`、0 项阻塞；B 层 5 项因缺凭证全部 `blocked`，实施前必须补测。当前可进入实施文档编写，不可进入执行阶段。
- 阶段划分：阶段 1 骨架（创建管理账号 → 开通资源目录 → 建 Core 与 Applications 资源夹 → 建 4 类核心账号）；阶段 2 纳管（分批邀请 30 个业务账号入 Applications，每批不超过 10 个）；阶段 3 审计与身份（初始化云 SSO → 操作审计多账号跟踪 `landingzone-enterprise` → 配置审计全局账号组 `enterprise` → 防护规则必选档先开再按档分批）；阶段 4 财务与巡检（设置财务托管关系 → 基线巡检与漂移检查）。
- 前置条件：`aliyun` 版本不低于 3.3.23；安装插件 `aliyun-cli-governance`；管理账号具备资源目录管控权限；用户提供有效凭证；SLS Logstore 投递目标先创建；邀请确认窗口就绪。
- 阻塞项：G-09、G-10、G-11、G-12、G-13（B 层缺凭证）；30 个账号邀请确认未完成；统一投递目标未创建。

## 常见错误

| # | 反例 | 后果 | 正确写法 |
|---|------|------|---------|
| 1 | 缺凭证的差距项状态写成 `ok` | 契约 R3 失败，评估结论把未取证写成已合规 | 状态写 `blocked`，证据列写 `[BLOCKED:no-credentials]` |
| 2 | 蓝图结论只写「推荐标准蓝图」，不引诉求字段 | 契约 R1 失败，评审无法复核选型依据 | 在匹配理由与结论里点名业务目标、网络要求、约束条件等字段 |
| 3 | 差距项证据列留空，或写「已确认」「符合规范」 | 契约 R2 失败，证据不可机检 | 填 `aliyun ...` 命令或 `证据:<路径>` |
| 4 | 状态列写词表之外的自造值（英文缩写或中文近义词表示「不涉及」） | 契约 R8 失败，状态词表是封闭集合 | 只用 `ok` / `gap` / `blocked` / `unknown`；确实不做的项写成「本方案不启用 X」并记 `ok` |
| 5 | 把防护规则必选 7 条标成可关闭或可选档 | 护栏骨架自失守，合规结论失真 | 必选 7 条记为不可关闭，档位与作用节点写清 |
| 6 | 把无凭证项记成 `unknown` 以绕开阻塞 | 阻塞项被稀释，实施阶段才发现缺凭证 | 环境侧未取证项一律 `blocked`，`unknown` 只用于诉求本身待用户确认的字段 |
| 7 | 成本行只写计费项，不写释放方式 | 实施阶段删不掉资源，残留费用 | 每行给出释放方式，破坏性释放写明需用户确认 |
| 8 | 章节标题或列名改写（如把「量级估算」写成「预计费用」） | 契约校验失败，文档无法机检 | 标题与列名逐字照抄契约 |
