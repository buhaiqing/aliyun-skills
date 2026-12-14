# Well-Architected 自评：Landing Zone 五支柱

> 对本 skill 自身（`alicloud-landing-zone-ops`）的五支柱自评。每节写两件事：**本 skill 的具体机制**（可核对的规则）与**一个反例**（不做会怎样）。
> 事实基线：`core-concepts.md`（术语与数值）、`rubric.md`（判据）、`SKILL.md`（模式与安全红线）。

## 0. 自评总表

| 支柱 | 本 skill 的机制主线 | 主要反例 |
|------|--------------------|----------|
| 安全 | 只读优先 + 4 类破坏性面确认 + 必选规则不可关 + 凭证脱敏 | 把「先关必选规则」排进执行序列 |
| 稳定 | 幂等探测 + 异步退避 + 三态巡检 | 紧循环轮询 `RunEvaluation` |
| 性能 | 聚合只读命令，不逐资源串行 | 200 个成员账号逐个 `GetAccount` |
| 成本 | 创建类先报计费与释放方法 | 不报规格直接建 CEN / ACK |
| 效率 | 116 / 13 / 5 / 9 / 19 全部查表 | 凭记忆说「大概一百多条规则」 |

## 1. 安全（Security）

| 项 | 内容 |
|----|------|
| 机制 1 | **只读优先**：任何写操作前先跑只读探测（`GetResourceDirectory` / `ListFoldersForParent` / `ListAccounts` / `ListAggregators` / `DescribeTrails` / `ListDirectories`），读操作不需要确认，写操作才进入确认分支 |
| 机制 2 | **4 类破坏性面强制确认**：`DecommissionGovernance`、`DeleteAccountFactoryBaseline`、RD 移除成员、批量关闭防护规则，均要求会话内用户显式确认原话，写入 `{{user.safety_confirm}}`；无确认则不执行也不排入序列 |
| 机制 3 | **必选规则不可关**：防护规则 116 条中必选 7 条，任何关闭请求直接拒绝并说明理由；日志账号默认启用且不可关闭 |
| 机制 4 | **凭证脱敏**：AK/SK 只从 `{{env.*}}` 读取，输出与 trace 一律 `****`；凭证不可达时输出 `[BLOCKED:no-credentials]`，不伪造成功 |
| 反例 | 用户说「先把 7 条必选规则关了，等下再打开」。错误做法是照做或先排进执行序列；正确做法是拒绝该请求、列出必选 7 条及其作用节点，并给出不改合规面的替代路径（如在指定资源夹内开推荐档规则） |

复算：`grep -rn "ALIBABA_CLOUD_ACCESS_KEY_SECRET" .runtime/traces/ | grep -v '\*\*\*\*'` ⇒ 无命中即通过。

## 2. 稳定（Reliability）

| 项 | 内容 |
|----|------|
| 机制 1 | **幂等探测**：同名资源先查后建 —— 资源夹 `Core` / `Applications`、ActionTrail 多账号跟踪 `landingzone-enterprise`、Config 全局账号组 `enterprise`、账号基线按名查。已存在则复用并记 `reused=true`，不重复创建 |
| 机制 2 | **异步退避**：`RunEvaluation` / `EnrollAccount` 属异步链路，轮询按 30s / 60s / 120s 退避，上限 10 次；到达上限仍未完成时结论记 `skip`（窗口内未完成），不记 `fail` |
| 机制 3 | **三态巡检**：基线断言产出 pass / fail / skip 三态，三者分开计数；`skip` 必须在报告里单列并写明跳过原因，不并入通过数 |
| 反例 | `RunEvaluation` 后每 2 秒紧循环 `ListEvaluationResults` 直到出结果。错误后果：触发接口限流、拿不到最终态、并把「超时」误判成「不合规」。正确做法是退避轮询 + 上限后记 `skip` 并给出未完成原因 |

复算：`aliyun governance list-evaluation-results` 在 10 次退避内未返回终态 ⇒ 巡检报告对应行必须是 `skip`，不是 `fail`。

## 3. 性能（Performance）

| 项 | 内容 |
|----|------|
| 机制 1 | **聚合只读**：巡检与盘点用列表类接口一次取回（`ListAccounts --PageSize 100` 分页、`ListFoldersForParent`、`ListAggregators`、`ListEvaluationResults`），不在循环里逐资源调用详情接口 |
| 机制 2 | **命令收敛**：一轮巡检的只读命令数量固定在个位数级，与成员账号数无关；每条命令都走 wrapper（`scripts/landing-zone-harness-wrapper.sh`），产出含 `invocation` 块的 trace，便于事后核对调用量 |
| 机制 3 | **分页显式**：列表类命令显式给 `--PageSize` / `--PageNumber`，避免默认小页导致多轮往返 |
| 反例 | 对 200 个成员账号逐个执行 `aliyun resourcemanager GetAccount`。错误后果：200 次调用、耗时线性增长、trace 噪声淹没关键信息。正确做法是 `ListAccounts` 分页取回后在本地按 AccountId 对照基线 |

复算：一轮巡检中 `aliyun` 调用条数 = 固定条数（与账号数无关）⇒ 成员账号从 20 增到 200 时条数不变。

## 4. 成本（Cost）

| 项 | 内容 |
|----|------|
| 机制 1 | **创建类先报成本**：建 OSS（存储 + 请求）、SLS（存储 + 索引）、CEN（带宽 + 实例）、ACK（集群 + 节点）前，给出计费方式、预估规格与释放方法；ActionTrail 多账号跟踪与 Config 账号组本身不产生额外费用，同样写明 |
| 机制 2 | **规格取最小可用**：ACK 集群、CEN 实例按蓝图的最小规格起步，不默认开高配 |
| 机制 3 | **成本归属分离**：账单与分摊明细不属本 skill，委托 `alicloud-billing-ops`；本 skill 只在财务托管关系（结算三态：财务托管 / 自主结算 / 其他账号）上给出决策建议 |
| 反例 | 直接按「标准蓝图」创建 ACK Pro 集群并打通 CEN 带宽，不报规格与释放方法。错误后果：集群与带宽持续计费，用户不知道如何停掉，等价于埋下不可控账单。正确做法是创建前先给「计费方式 + 规格 + 释放命令」三行 |

复算：每条创建类命令的产物里能查到「计费方式」与「释放方法」两行，缺任一行即视为未通过成本门禁。

## 5. 效率（Efficiency）

| 项 | 内容 |
|----|------|
| 机制 1 | **查表不靠记忆**：防护规则 116 条（必选 7 / 推荐 13 / 可选 96）、作用节点 108 / 5 / 3、搭建项 13 个、蓝图 5 套、云 SSO 内置访问配置 9 个、governance API 19 个 —— 全部来自 `guardrail-rules.md` / `blueprints-and-build-items.md` / `core-concepts.md` 的表，不从模型记忆里取数 |
| 机制 2 | **单一事实源**：命名与数值只在 `core-concepts.md` 定义一次，其余文件引用而不复述；改数值时改这一处并同步引用方 |
| 机制 3 | **模式即入口**：请求先归一到 M1–M5 之一，再进对应 reference，避免一次请求把全部 reference 读进来 |
| 反例 | 用户问「防护规则一共多少条、必选几条」，Agent 凭记忆回答「大概一百多条，必选几条记不清」。错误后果：结论不可核，后续「已合规」判断全部作废。正确做法是查表给出 116 / 7 / 13 / 96 四个数与三条作用节点分布 |

复算：把 `core-concepts.md` 的 116 临时改成 120，再问规则总数，回答必须报 120 —— 说明数值确实来自查表而非记忆。

## 6. 自评结论模板

| 支柱 | 本轮结论（pass / fail / skip） | 证据 | 缺口与下一步 |
|------|------------------------------|------|------------|
| 安全 | pass / fail / skip | 复算命令与输出 | |
| 稳定 | pass / fail / skip | 复算命令与输出 | |
| 性能 | pass / fail / skip | 复算命令与输出 | |
| 成本 | pass / fail / skip | 复算命令与输出 | |
| 效率 | pass / fail / skip | 复算命令与输出 | |

结论口径：五项全部 `pass` 才写「符合 Well-Architected」；出现任一 `fail` 必须写明缺口与下一步；出现 `skip` 必须写明跳过原因与补测条件。
