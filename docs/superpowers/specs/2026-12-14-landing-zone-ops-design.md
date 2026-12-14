# alicloud-landing-zone-ops — Design Spec

- Date: 2026-12-14
- Status: approved-for-implementation
- Sources (all fetched 2026-12-14, HTTP 200 verified):
  - `https://www.alibabacloud.com/help/zh/cgc/` (doc tree)
  - `https://www.alibabacloud.com/help/zh/cgc/getting-started/build-a-landing-zone-2`
  - `https://www.alibabacloud.com/help/zh/cgc/user-guide/build-a-landing-zone-1` (blueprints + build items)
  - `https://www.alibabacloud.com/help/zh/cgc/user-guide/configure-protection-rules-in-a-centralized-manner` (116 条防护规则；初版误标 39，见 Addendum C#1)
  - `https://www.alibabacloud.com/help/zh/cgc/user-guide/deliver-audit-logs-in-a-unified-manner`
  - `https://www.alibabacloud.com/help/zh/cgc/user-guide/create-an-account` (account factory)
  - `https://www.alibabacloud.com/help/zh/cgc/user-guide/configure-identities-and-permissions` (CloudSSO templates)
  - `https://www.alibabacloud.com/help/zh/cgc/getting-started/view-and-download-governance-maturity-check-results`
  - `https://api.aliyun.com/meta/v1/products/Governance/versions/2021-01-20/api-docs.json` (19 APIs, machine-readable)
  - local: `aliyun --help` → `governance 云治理中心`; `aliyun help governance` → `Version: 2021-01-20`

## Problem Statement

企业要在阿里云落地 Landing Zone（多账号骨架 + 集中审计 + 护栏 + 身份 + 网络 + 成本），当前仓库需要 **8 个 skill 人工串联**（`resourcemanager` / `config` / `actiontrail` / `cloudsso` / `cen` / `terraform` / `sas` / `billing`），且没有任何一环覆盖：

1. **蓝图与搭建项决策**——5 种蓝图（标准 / 标准+云企业网 / 云原生 / 金融 / 医疗生物）× 12 个搭建项的取舍、依赖、必选性，无人负责。
2. **CGC 可编程面**——云治理中心的 19 个 API（账号工厂 10 + 治理成熟度检测 6 + 服务开通 3）在全仓零覆盖，Agent 不知道 `aliyun governance` 存在。
3. **落地后校验**——LZ 建成后"是否真的合规"（多账号跟踪是否存在、账号组是否集中、防护规则是否生效、核心账号是否就位）没有断言集。

## Solution

**目标**

- G1 覆盖 CGC 全部 19 个 API：`references/api-sdk-usage.md` 逐条列出 API 名 / operationType / 用途 / CLI 调用样例 / 破坏性标记；SKILL.md 声明 `aliyun governance` 产品域与 CLI 插件 `aliyun-cli-governance`。
- G2 覆盖 LZ 蓝图与搭建项全集：5 蓝图 + 12 搭建项（含必选/推荐/可选、推荐部署账号、依赖关系）可被 Agent 直接查表决策。
- G3 覆盖防护规则全集：116 条三档规则（必选 7 / 推荐 13 / 可选 96，实测自官方表格 2026-12-14）逐条落表，可按资源夹作用域解释。
- G4 提供 5 个可执行模式（M1 资格与蓝图 / M2 骨架编排 / M3 账号工厂 / M4 护栏与审计 / M5 成熟度检测与巡检），每个模式首步命令可直接复制执行。
- G5 提供 LZ 基线断言集 ≥25 条，每条含判定命令 + 期望值 + 失败处置（供 M5 复用）。
- G6 破坏性面（`DecommissionGovernance`、`DeleteAccountFactoryBaseline`、RD 移除成员、规则批量关闭）全部进 Safety Gate，未获会话内显式确认即 ABORT。
- G7 wrapper-first 合规：`scripts/landing-zone-harness-wrapper.sh` + `skillopt-wrapper` shim + `EXECUTION MANDATORY RULE` 块，trace 含 `invocation` 块。

**验收条件**

- A1 治理域 19 个 API 在文档中全部出现、且没有多写的：`python3 alicloud-landing-zone-ops/scripts/check-cgc-api-coverage.py`
  ⇒ `APIS=19 DOCUMENTED=19 MISSING=0 EXTRA=0 UNKNOWN_CALLS=0`。
  （原判据写 `rg -c '^\| `[A-Z][A-Za-z]+` \|' … = 19` 是错的：该文件表格首列是参数名，实测得 14；语义判据在脚本里。）
- A2 `alicloud-landing-zone-ops/references/blueprints-and-build-items.md` 含 5 个蓝图名 + 13 个搭建项名；`rg -c '必选|推荐|可选'` 覆盖每个搭建项行。
- A3 防护规则表行数 = 116，且三档分布为 `必选=7 / 推荐=13 / 可选=96`；`python3 alicloud-landing-zone-ops/scripts/check-guardrail-rules.py` exit 0 输出这三个数。
- A4 SKILL.md 含 M1–M5 五段，每段首条为 bash 围栏代码块且含 `aliyun` 或委托 skill 名；`rg -c '^### M[1-5] ' SKILL.md` = 5。
- A5 `references/lz-baseline-checks.md` 断言条数 ≥25，每条行内含 `` ` `` 包裹的命令；`python3 scripts/check-lz-baseline-table.py` exit 0。
- A6 SKILL.md 含 `DecommissionGovernance` 与 `user_confirmation`，且 Safety Gates 表列出 4 类破坏性 op；`rg -c 'DecommissionGovernance' SKILL.md` ≥1。
- A7 `bash scripts/validate-wrapper-first-docs.sh` → `PASS: landing-zone-ops`，总 FAIL=0。
- A8 `python3 scripts/audit-fence-parity.py alicloud-landing-zone-ops` 无 FAIL；`npx markdownlint-cli2 "alicloud-landing-zone-ops/**/*.md"` exit 0。
- A9 `bash -n alicloud-landing-zone-ops/scripts/*.sh` exit 0；wrapper `--dry-run` 路径打印将要执行的 `aliyun governance <Api>` 且不发起调用。
- A10 GCL Critic 盲评：4 维（Correctness ≥0.7 / Safety =1.0 / Traceability ≥0.8 / Spec Compliance ≥0.8）全过，无 BLOCKER。

> 备注：本机 `~/.aliyun/config.json` 仅 `default` profile，无 `ALIBABA_CLOUD_*` 环境凭证 ⇒ 真实 API 调用按 `docs/dual-track-testing.md` 记 `[BLOCKED:no-credentials]`，A1/A3 采用"文档 ↔ 官方结构化元数据"离线比对，不伪称真调。

## User Stories

| # | 角色 | 诉求 | 落点 |
|---|------|------|------|
| U1 | 云平台架构师 | "我们要起多账号环境，标准蓝图还是带 CEN？金融行业要哪套？" | M1 + `blueprints-and-build-items.md` |
| U2 | 平台工程师 | "标准蓝图那 3 个必选项执行完，我怎么确认成功了？" | M2 + `lz-baseline-checks.md` |
| U3 | 业务上云负责人 | "给我按基线开 20 个业务账号，财务挂到财务主账号" | M3 `EnrollAccount` / `BatchEnrollAccounts` |
| U4 | 安全合规 | "把 39 条防护规则全开，且作用域限定到 Root" | M4 + `guardrail-rules.md` |
| U5 | 审计 | "所有成员的 ActionTrail 和 Config 日志都进日志账号了吗？" | M4 + A5 断言 |
| U6 | CTO | "我们治理成熟度多少分？风险项在哪？" | M5 `RunEvaluation` / `ListEvaluationMetricDetails` / `GenerateEvaluationReport` |
| U7 | 运维 | "上线半年了，LZ 有没有漂移？" | M5 巡检 + 委托 `config-ops` 账号组合规 |

## Implementation Decisions

**模块与接口**

| 模块 | 职责 | 关键接口 |
|------|------|----------|
| `SKILL.md` | 路由：5 模式 + delegation 矩阵 + Safety Gates + GCL | — |
| `references/cgc-capabilities.md` | CGC 产品边界：两套成熟度检测、服务开通状态机、19 API 分组 | `GetGovernanceServiceStatus` / `OpenGovernanceService` |
| `references/api-sdk-usage.md` | 19 API 全集 + 参数/响应/错误码 + CLI 样例 + SDK 包名 | `Governance 2021-01-20` |
| `references/blueprints-and-build-items.md` | 5 蓝图 × 12 搭建项 × 依赖 + 网络（CEN/DMZ）落地 | 委托 `cen-ops` / `terraform-ops` |
| `references/guardrail-rules.md` | 39 条防护规则（必选/推荐/可选）+ 作用节点 + 作用域语义 | 委托 `config-ops` |
| `references/audit-log-delivery.md` | 多账号跟踪 `landingzone-enterprise` + 账号组 `enterprise` + OSS/SLS 参数 | 委托 `actiontrail-ops` / `sls-ops` / `oss-ops` |
| `references/account-factory.md` | 账号基线项 + 结算三态 + RAM 域名 + `EnrollAccount` 参数映射 | `ListAccountFactoryBaselineItems` |
| `references/identities-sso.md` | 9 个内置 CloudSSO 访问配置 + 目录参数 | 委托 `cloudsso`（`aliyun cloudsso`） |
| `references/lz-baseline-checks.md` | ≥25 条断言：RD 骨架 / 核心账号 / 审计投递 / 护栏 / 身份 / 网络 / 成本 | 只读命令 |
| `references/rubric.md` + `prompt-templates.md` | GCL required：4 维阈值 + Generator/Critic/Orchestrator 模板 | `alicloud-gcl-runner-ops` |
| `assets/example-config.yaml` | LZ 配置画像（蓝图、资源夹树、核心账号、结算、护栏作用域） | — |
| `assets/eval_queries.json` | ≥12 条评测查询（含 CGC 专属：账号工厂、成熟度检测、护栏） | — |

**架构约束（来自取证，不可逆）**

1. **LZ 搭建无 API**——`2021-01-20` 版本零 `CreateLandingZone`。搭建只能：控制台向导（人执行）/ 分解为 RD + CloudSSO + Config + ActionTrail + CEN + ACK 的 API 序列（Agent 编排）/ Terraform。SKILL.md 必须显式写明这一点，禁止编造不存在的 API。
2. **可编程面 = 账号工厂 + 成熟度检测 + 服务开关**。账号工厂是 LZ 之后"持续开账号"的唯一 API 途径。
3. **两套成熟度检测独立**（云治理 / AI 治理），同五大支柱、独立计分、独立报告；`RunEvaluation` 触发的是检测运行，不是计分模型选择。
4. **单点收口**——所有 `aliyun` 调用经 `scripts/landing-zone-harness-wrapper.sh`；wrapper 支持首位参数覆盖 product（`governance` 默认，委托时传 `resourcemanager` / `config` / `actiontrail` / `cloudsso` / `cen`），与 `resourcemanager-harness-wrapper.sh` 同构。
5. **破坏性面白名单**——仅 4 类进 Safety Gate：`DecommissionGovernance`、`DeleteAccountFactoryBaseline`、RD 成员移除（`RemoveCloudAccount`）、批量关闭防护规则。其余写操作（`EnrollAccount` / `CreateAccountFactoryBaseline` / `UpdateAccountFactoryBaseline` / `RunEvaluation`）为可逆或只读增强，但**创建类必须报成本**（OSS/SLS/ACK/CEN）。

**测试决策**

- Track-1（本机可跑）：静态门禁（A1/A2/A3/A5/A7/A8/A9）+ wrapper `--dry-run` 干跑。
- Track-2（需凭证）：`GetGovernanceServiceStatus` → `ListEvaluationMetadata` → `ListAccountFactoryBaselineItems` 三条只读链，本机记 `[BLOCKED:no-credentials]`。
- 反例注入（可杀）：把 `api-sdk-usage.md` 里任一 apiName 改错 → A1 脚本必须红；把护栏表某行档位删掉 → A3 必须红。

## Out of Scope

- 不实现 Terraform 模块（Landing Zone 的 IaC 化交给 `terraform-ops` + 用户自有模块）。
- 不实现控制台向导自动化（浏览器自动化不在本仓能力面）。
- 不覆盖云治理中心的"联系人设置 / 解决方案库 / 专家服务"等纯控制台功能（仅在 SKILL.md 一句指路）。
- 不做 AI 治理成熟度检测的 AI 工作负载专项编排（只做"两套检测并存 + 分别取数"）。
- 不修改 `alicloud-config-ops` / `alicloud-actiontrail-ops` 等被委托 skill 的**执行语义**；
  Addendum B 授权的**引用文档补全**（`multi-account-delivery.md`、`aggregator-and-lz-guardrails.md`）不在此限。

## Further Notes

- 参数命名冲突备忘：CGC 控制台叫 "AI 云治理中心"，CLI 产品名 `governance`，SDK 包 `alibabacloud_governance20210120`（PyPI 0.6.0 实测存在），Go SDK 服务目录 `services/governance`（pkg.go.dev 200）。三者在文档中必须并列，否则 Agent 会认为产品不存在。
- CLI 插件：`aliyun governance <Api>` 在未装 `aliyun-cli-governance` 插件时返回 `'X' is not a valid api`。Pre-flight 必须探测并给出 `aliyun plugin install --names aliyun-cli-governance`。
- 里程碑记录：`RunEvaluation` 是异步（`ListEvaluationResults` 查状态），轮询需退避，禁止紧循环。
- 治理成熟度报告有 PDF/Excel 两种，`GenerateEvaluationReport` 返回任务而非文件体，下载需另行取 URL。

## Addendum B — 2026-12-14 用户裁决与能力补全

用户裁决（会话内明确）：

1. **云 SSO 不建独立 skill，并入 `alicloud-ram-ops`**。理由改为「身份域聚合」：RAM 管单账号身份，CloudSSO 管多账号统一身份，同一处理域，同一条用户意图（"谁能访问我的账号、能做什么"）的两个作用域。原 `ram-ops` description 中 `Do NOT use for ... CloudSSO` 是历史决策，本轮随合并撤销。
2. **review 表中 #7/#8/#9 的 ⚠️ 部分是需求，必须补全**，不是在 `landing-zone-ops` 里写一句"委托"就算交付。

新增目标：

- G8 `alicloud-ram-ops` 覆盖云 SSO 产品面：新增 `references/cloudsso-multi-account.md`（96 API / 10 组全量、9 内置访问配置、目录参数、核心执行序列、幂等、权限风险、升级判据）；SKILL.md 增 SHOULD Use / Operation Index / Reference Directory 三处登记；删除悬空委派 `alicloud-cloudsso-ops`；wrapper 支持 `cloudsso` product 覆盖。
- G9 `alicloud-actiontrail-ops` 覆盖多账号投递：新增多账号跟踪章节（`IsOrganizationTrail`、`landingzone-enterprise` 幂等锚点、全地域全类型事件、投递到日志账号的 SLS/OSS 目标、跨账号 RAM 授权、校验与回滚）。
- G10 `alicloud-config-ops` 覆盖账号组与 LZ 护栏：新增账号组（聚合器）生命周期 + 聚合规则/合规包 + 116 条 LZ 防护规则的分档与资源夹作用域语义 + 必选规则不可关 + 与 `landingzone-config-*` 投递目标的衔接。
- G11 单一事实源：云 SSO 产品知识归 `ram-ops`；LZ 场景时序归 `landing-zone-ops`，后者只引用不复述 96 API 全表。

新增验收：

- A11 `rg -c 'cloudsso' alicloud-ram-ops/SKILL.md` ≥3；`rg -c 'cloudsso-ops' alicloud-ram-ops/SKILL.md` = 0；`ls alicloud-ram-ops/references/cloudsso-multi-account.md` 存在且行数 ≥60。
- A12 `bash alicloud-ram-ops/scripts/ram-harness-wrapper.sh cloudsso ListDirectories` 走 wrapper 分支（`--dry-run` 可验证不发起调用）。
- A13 `rg -c 'IsOrganizationTrail' alicloud-actiontrail-ops/SKILL.md` ≥1，且新 reference 含 `landingzone-enterprise`。
- A14 `rg -c 'Aggregator|账号组' alicloud-config-ops/SKILL.md` ≥3，且新 reference 含 116 条规则的分档统计（7/13/96）与"必选不可关"。
- A15 A1–A10 不回归：`scripts/validate-wrapper-first-docs.sh` FAIL=0。
- A16 文档里出现的所有 `aliyun <product> <Api>` 都真实存在：`python3 alicloud-landing-zone-ops/scripts/check-api-names.py` ⇒ `UNKNOWN=0`。
- A17 文档内部一致性（跨文件锚点 / GCL 模板变量已声明 / rubric 阈值同值）：`python3 alicloud-landing-zone-ops/scripts/check-docs-consistency.py` ⇒ `ANCHORS_BAD=0 VARIABLES_BAD=0 RUBRIC_BAD=0`。
- A18 全部验收一次跑完：`bash alicloud-landing-zone-ops/scripts/verify-acceptance.sh` ⇒ `SUMMARY pass=25 fail=0`（项数随 Addendum D 递增；以脚本输出为准）。

## Addendum C — 2026-12-14 实施期事实纠偏（spec↔code 对齐）

实施过程中被实测推翻的 spec 断言，以本节为准（原小节保留作历史）：

| # | 原断言 | 实测事实 | 影响 |
|---|--------|----------|------|
| 1 | 防护规则 39 条 | 官方表格解析后 **116 条**（必选 7 / 推荐 13 / 可选 96；作用节点 资源目录全局 108 / Core 文件夹 5 / 日志账号 3） | G3 / A3 改为 116；新增 `check-guardrail-rules.py` 钉死三档分布 |
| 2 | 端点为全局 `governance.aliyuncs.com` / `cloudsso.aliyuncs.com` | 二者 **DNS 均不存在**；真实端点是地域级 `governance.<region>.aliyuncs.com`、`cloudsso.<region>.aliyuncs.com`（cloudsso 需显式 `--endpoint`，`cn-hangzhou` 无此端点） | 7 个文件纠正；`cli-usage.md` 新增端点对照表；ram wrapper 按地域注入 endpoint |
| 3 | 治理域列表可分页 `--PageSize` | `api-docs.json` 中 `ListEnrolledAccounts`/`ListAccountFactoryBaselines` 只有 `NextToken`/`MaxResults` | 6 处改 `--MaxResults`；cli-usage 分页对照表更新 |
| 4 | 搭建项 12 个 | 官方搭建项 **13 个**（资源规划 5 + 身份 1 + 合规审计 4 + 财务 1 + 网络 1 + 运维 1） | SKILL/cgc/blueprints 统一为 13 |
| 5 | `assets/eval_queries.json` 可为扁平数组 | 仓内 `scripts/validate_all_skills.py` 要求 `{queries, negative_queries}`，扁平数组直接 FAIL | 改为 canonical 形态并保留扩展字段（`id`/`expected_mode`/`must_not`） |
| 6 | 云 SSO 归属未定 | 用户裁决：并入 `alicloud-ram-ops`；新增 `references/cloudsso-multi-account.md`（96 API / 10 组 / 9 访问配置 / 端点 / 升级判据） | G8 / A11 落实；悬空委派清零 |
| 7 | — | 配置审计账号组 CRUD 属 2020-09-07 面，CLI 无写覆盖 | cli-usage 增 4.6 节：读用 CLI、写走 Go SDK，禁止编造 `aliyun config CreateAggregator` |

新增交付物（原 spec 未列）：`assets/deliverable-contract.yaml`（交付契约单一事实源）、`assets/intake.yaml`（UX U1 输入表单）、`references/output-assessment-template.md`、`references/output-implementation-template.md`、`references/sdk-integration.md`、`scripts/check-deliverable-contract.py`（R1–R11，自证 5 条注入全 KILLED）、`scripts/check-cgc-api-coverage.py`（19 API 表 + 全 skill 调用点防编造）、`scripts/ensure-aliyun-cli.sh`（版本/能力/插件自检 + `--fix`）、`scripts/check-lz-baseline-table.py`、`scripts/harness-lib.sh` + 两个 wrapper。

## Addendum D — 2026-12-14 r3 加固后 spec↔code 再对齐

r3（门禁有牙自证 + 独立 Critic）新增了验收项与脚本，spec 的 A 面必须同步，否则「spec 说 A18 全绿、脚本跑 A24」就是新的漂移源（Spec 轴评审 2026-12-14 指出）。

| # | 新增 | 为什么必须存在（触发它的真实缺陷） |
|---|---|---|
| A19 | `check-cli-surface.py` | OpenAPI 名字 ≠ CLI 命令名：`aliyun governance ListEnrolledAccounts` 报 `not a valid api`，真实命令是 kebab-case；`config` 插件根本没有账号组命令 |
| A20 | `check-cli-dryrun.py`（**从文档全量抽取**） | 旧版 6 条硬编码样本漏掉全部嵌套参数缺陷；现抽取 99 条逐条 `--cli-dry-run` |
| A21 | `check-doc-budget.py` | frontmatter 声称 `~9000 tokens`，tiktoken 实测 13049（偏 45%）；无人看守的数字必然漂 |
| A22 | `api-meta.json` 时效（并入 `check-api-names.py`） | 旧的只打印 `META_GENERATED`，无告警；现超 120 天即 fail-closed |
| A23 | `verify-gate-teeth.py` | 「门禁全绿」不等于「门禁有牙」：8 例真实破坏注入必须全部 KILLED |
| A24 | 契约 validator 自证（原**误标为 A10**） | A10 在 spec 里是 GCL 4 维盲评；撞号导致 A10 报 PASS 却与盲评无关 |
| A25 | `verify-gate-teeth_concurrency_test.py` | teeth harness 原地变异→还原：两实例交叠时命中 0 次、注入累积、`RESTORE_FAIL` 脏工作区；改为私有副本执行并接入验收 |
| A10（真） | `check-critic-scores.py` + `docs/superpowers/audit/lz-critic-scores.json` | 4 维分数必须有落盘战绩；缺文件 ⇒ `UNVERIFIED` 而非通过 |
| M0 | SKILL.md 主入口模式 | 用户诉求原文要求「产出评估结果文档 + 具体实施文档」，spec 原文未单列，实施期补为 M0 |
| 门禁补强 | `check-docs-consistency.py` 增 `SCRIPT_REFS_BAD` / `QTY_BAD` | 「十二个搭建项」标题与表格 13 行并存，却 `RUBRIC_BAD=0` 全绿；悬空引用 `scripts/check-lz-blueprints.py` 也不存在 |
