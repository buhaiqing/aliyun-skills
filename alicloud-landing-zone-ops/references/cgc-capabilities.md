# 云治理中心（CGC / Governance）能力边界

> 源：`https://www.alibabacloud.com/help/zh/cgc/`（2026-12-14）。控制台叫「AI 云治理中心」，CLI 产品域是 `governance`，两者是同一个产品。

## 1. 它是什么

企业在阿里云做**多账号集中 IT 治理**的平台：用步骤式向导 + 自动化流程快速搭建 Landing Zone，建立安全合规的多账号环境，并对该环境持续治理。

定位决定边界：**它是编排者，不是资源的拥有者**。LZ 里的资源夹属于资源目录（RD）、实体资源属于各成员账号、规则属于配置审计（Cloud Config）、日志属于 ActionTrail/Config→OSS/SLS、身份属于云 SSO。

## 2. 四条能力线

| 能力线 | 控制台入口 | 可编程面 | 备注 |
|--------|-----------|----------|------|
| Landing Zone 搭建 | Landing Zone > Landing Zone搭建 | **无 API** | 蓝图模板 + 13 搭建项的向导；底层调 RD/CloudSSO/Config/ActionTrail/CEN/ACK |
| 账号工厂 | Landing Zone > 账号工厂 | `EnrollAccount` 等 10 个 API | LZ 建成后"持续开合规账号"的唯一 API 途径 |
| 治理成熟度检测 | 卓越架构 > 云治理/AI 治理成熟度检测 | `RunEvaluation` 等 6 个 API | 每天自动检测一次；可手动"重新检测" |
| 服务生命周期 | 开通/关闭 | `OpenGovernanceService` / `GetGovernanceServiceStatus` / `DecommissionGovernance` | 关闭即退订 |

## 3. 两套独立成熟度检测（易混点）

| 维度 | 云治理成熟度 | AI 治理成熟度 |
|------|-------------|--------------|
| 对象 | 通用云资源（ECS/OSS/RAM/VPC…） | AI 工作负载（AI 平台、Agent 运行时、AI 网关…） |
| 支柱 | 安全 / 稳定 / 成本 / 效率 / 性能 | 同五大支柱 |
| 计分 | 独立 | 独立 |
| 报告 | PDF 或 Excel，单独下载/订阅 | 同，互不覆盖 |
| 触发 | 每日自动 + 手动重新检测 | 同 |
| 取数 | `EvaluationDomain=CloudGovernance` | `EvaluationDomain=AiGovernance` |

**Agent 易错**：把"治理成熟度多少分"当成单一分数回答。必须先问清是哪套。

## 4. 服务状态机

```text
未开通 --OpenGovernanceService--> 已开通(Opened) --DecommissionGovernance--> 已关闭/退订
                                        |
                                        +-- GetGovernanceServiceStatus 只读探测
```

- `GetGovernanceServiceStatus` 是 Pre-flight 唯一安全的探测方式。
- `OpenGovernanceService` 是写操作，会产生服务依赖（账号工厂/检测依赖 RD）。
- `DecommissionGovernance` 是破坏性操作：关闭后 LZ 管控面（护栏开关、账号工厂基线、成熟度检测）全部失效；投递出去的日志与已建资源**不受影响**（它们属于各自产品）。执行前必须导出成熟度报告、记录 enabled 规则清单与基线内容。

## 5. 与相邻产品的职责切分

| 问题 | 归谁 |
|------|------|
| 资源夹树、成员账号、组织关系 | 资源目录（`resourcemanager-ops`） |
| 规则的合规判定结果、账号组、合规包 | 配置审计（`config-ops`） |
| 操作事件的多账号跟踪 | 操作审计（`actiontrail-ops`） |
| 配置变更的集中投递 | 配置审计 + `sls-ops`/`oss-ops` |
| 多账号统一身份与 SSO | 云 SSO（`aliyun cloudsso`） |
| 网络打通与 DMZ 出入口 | `cen-ops` / `vpc-ops` / `nat-ops` / `alb-ops` |
| 谁能"一键搭"LZ 并统一开关护栏 | **本 skill（云治理中心）** |

## 6. 命名事实（写进报告时不要写错）

| 落地物 | 固定名称 | 幂等语义 |
|--------|----------|----------|
| ActionTrail 多账号跟踪 | `landingzone-enterprise` | 已有多账号跟踪则沿用，不新建 |
| Config 全局账号组 | `enterprise` | 已有全局账号组则沿用，不新建 |
| 默认资源夹 | `Core`（管控用途成员）/ `Applications`（业务成员） | 已存在则复用 |
| 默认投递账号 | 日志账号（LZ 搭建时创建/指定） | — |

## 7. 纯控制台能力（不在本 skill 自动化范围）

联系人设置、解决方案库、专家服务、控制台内的检测详情面板交互。Agent 遇到这些请求应指路控制台，并说明可用 API 替代部分（如用 `ListEvaluationMetricDetails` 取详情）。
