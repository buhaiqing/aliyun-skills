# Landing Zone 核心概念

> 读这一页能判断「哪件事归 CGC、哪件事不归 CGC」，以及每个名词的真实归属产品。
> 产品面事实：CLI 产品域 `governance`，API 版本 `2021-01-20`，插件 `aliyun-cli-governance`，端点 `governance.<region>.aliyuncs.com`。

## 1. 术语表

| 术语 | 定义 | 归属产品（CLI 产品域） | 关键事实 |
|------|------|------------------------|----------|
| Landing Zone（LZ） | 多账号云架构骨架：资源目录 + 核心账号 + 护栏 + 统一审计 + 统一登录 | **无单一产品**（编排概念） | 搭建本身没有 OpenAPI，见 §2 |
| 资源目录（RD, Resource Directory） | 账号的层级容器，管理账号为根 | `resourcemanager` | 成员账号挂在资源夹下；移除成员不可逆 |
| 资源夹（Folder） | RD 下的分组节点 | `resourcemanager` | 默认 `Core`（管控用途成员）/ `Applications`（业务成员） |
| 成员账号 | RD 下的云账号 | `resourcemanager` | 邀请已有账号 = 并入 RD；新建走账号工厂 |
| 管理账号 | RD 根账号，持有全部管控权 | `resourcemanager` | 13 搭建项之首「创建管理账号」 |
| 核心账号 | LZ 内置的 4 类职责账号 | RD + 账号工厂（`governance`） | 财务 / 日志 / 安全 / 共享服务；日志账号默认启用且不可关闭 |
| 账号工厂（Account Factory） | 批量生产合规账号的服务 | `governance` | 10 个 API 一组；`EnrollAccount` / `BatchEnrollAccounts` |
| 账号基线（Baseline） | 开号时自动套用的管控项集合 | `governance` | `CreateAccountFactoryBaseline` / `Update` / `Delete` / `Get` / `List` |
| 防护规则 | 配置审计的合规规则条目 | `config` | 116 条：必选 7 / 推荐 13 / 可选 96 |
| 账号组（Aggregator） | 配置审计的规则作用域容器 | `config` | 全局账号组固定名 `enterprise` |
| 多账号跟踪（Trail） | 操作审计的跨账号事件采集 | `actiontrail` | 固定名 `landingzone-enterprise` |
| 云 SSO 访问配置 | 目录内的权限模板 | `cloudsso` | 9 个内置；云 SSO 共 96 API / 10 组 |
| 治理成熟度检测 | 对组织治理水平打分 | `governance` | 两套独立：云治理 / AI 治理 |
| 蓝图（Blueprint） | LZ 整体架构模板 | 控制台向导 + 本 skill 编排 | 5 套：标准 / 标准（云企业网络）/ 云原生 / 金融行业 / 医疗及生物行业 |
| 搭建项（Build Item） | 蓝图拆出的可交付单元 | 跨产品 | 13 项，见 §5 |
| 财务托管 | 成员账号账单归到财务账号 | RD 结算关系 | 结算三态：财务托管 / 自主结算 / 其他账号 |

## 2. LZ 是编排概念，不是产品

**Landing Zone 搭建本身没有 OpenAPI。** `governance` 2021-01-20 只有 3 组共 19 个 API，覆盖账号工厂、成熟度检测、服务开关；不存在「创建 LZ」的接口。禁止声称 `CreateLandingZone` 之类的接口名。

因此 LZ 有两种落地路径，二选一并说明依据：

| 路径 | 执行者 | 适用 | 本 skill 产出 |
|------|--------|------|--------------|
| 控制台向导 | 人 | 一次性搭建、蓝图模板整体勾选 | 蓝图对照表 + 人工执行清单 |
| API 序列编排 | Agent | 需要可重复、可校验、可自动化 | 跨产品 API 序列 + Pre-flight + 幂等探测 + 验收断言 |

### 2.1 资源归属：谁管什么

| 能力 | 归属产品 | CLI 产品域 | 本 skill 动作 |
|------|----------|-----------|-------------|
| 账号结构（目录 / 资源夹 / 成员） | 资源目录 | `resourcemanager` | 决策 + 编排 |
| 合规规则 | 配置审计 | `config` | 决策 + 编排 |
| 审计事件采集 | 操作审计 | `actiontrail` | 决策 + 编排 |
| 投递目的地 | 日志服务 / 对象存储 | `sls` / `oss` | 决策 + 编排 |
| 身份与统一登录 | 云 SSO | `cloudsso` | 决策 + 编排 |
| 网络互连 | 云企业网络 | `cen` | 编排 |
| 容器平台 | 企业级 ACK | `ack` | 编排 |
| 账号工厂 | AI 云治理中心 | `governance` | **直接调用**（本 skill 持有） |
| 治理成熟度检测 | AI 云治理中心 | `governance` | **直接调用** |
| 治理服务开关 | AI 云治理中心 | `governance` | **直接调用** |

### 2.2 governance 19 个 API 分组

| 组 | 数量 | API |
|----|------|-----|
| 账号工厂 | 10 | `EnrollAccount`、`BatchEnrollAccounts`、`ListEnrolledAccounts`、`GetEnrolledAccount`、`ListAccountFactoryBaselineItems`、`ListAccountFactoryBaselines`、`GetAccountFactoryBaseline`、`CreateAccountFactoryBaseline`、`UpdateAccountFactoryBaseline`、`DeleteAccountFactoryBaseline` |
| 成熟度检测 | 6 | `RunEvaluation`、`ListEvaluationResults`、`ListEvaluationMetadata`、`ListEvaluationMetricDetails`、`ListEvaluationScoreHistory`、`GenerateEvaluationReport` |
| 服务开关 | 3 | `OpenGovernanceService`、`GetGovernanceServiceStatus`、`DecommissionGovernance` |

## 3. 两套治理成熟度检测（不可混用）

| 对比项 | 云治理成熟度 | AI 治理成熟度 |
|--------|--------------|--------------|
| 检测对象 | 账号结构、护栏、审计投递等 LZ 治理面 | AI 方向治理面（与云治理并列的独立套） |
| 五大支柱 | 安全 / 稳定 / 成本 / 效率 / 性能 | 同名、同维度，但独立打分 |
| 计分 | 独立分值，不与 AI 治理相互折算 | 独立分值 |
| 检测频率 | 每日自动检测 | 每日自动检测 |
| 报告 | `GenerateEvaluationReport` 出 PDF 或 Excel | 各自一份报告 |
| 取数参数 | `{{user.eval_kind}} = CloudGovernance` | `{{user.eval_kind}} = AiGovernance` |
| 取数链路 | `RunEvaluation` → `ListEvaluationResults` → `ListEvaluationMetadata` / `ListEvaluationMetricDetails` / `ListEvaluationScoreHistory` → `GenerateEvaluationReport` | 同左 |

检测项明细不硬编码：以 `ListEvaluationMetadata` 返回的指标集合为准。两套分数不合并、不互相代入，报告中必须写明是哪一套。

## 4. 三条易错点

| # | 易错点 | 事实 | 正确用法 |
|---|--------|------|----------|
| E1 | `--AccountName` vs `--account-name-prefix` | 账号工厂入参是 name prefix（账号名前缀），不是账号名 | CLI 插件写 `--account-name-prefix`（OpenAPI 字段名 `AccountNamePrefix`）；`--account-name` 不存在 |
| E2 | `PayerAccountId` vs `PayerAccountUid` | 两者不是同一个字段，不可互相替换 | 账号工厂开号传 `--PayerAccountUid`；取值原样从 `ListAccounts` 回填，不做补零、截断或类型转换 |
| E3 | `cgc` vs `governance` | `cgc` 是产品/控制台名（AI 云治理中心），CLI 产品域是 `governance` | CLI 一律 `aliyun governance <ApiName>`；写 `aliyun cgc ...` 必然失败 |

```bash
# E1 / E2：正确形态
aliyun governance enroll-account --biz-region-id <region> \
  --account-name-prefix prod-log \
  --display-name "日志账号" \
  --folder-id fd-xxx \
  --payer-account-uid 1234567890123456

# E3：正确产品域
aliyun governance get-governance-service-status --biz-region-id <region>
```

## 5. 13 个搭建项与执行顺序

| # | 搭建项 | 归属产品 |
|---|--------|----------|
| 1 | 创建管理账号 | `resourcemanager` |
| 2 | 开通资源目录 | `resourcemanager` |
| 3 | 创建资源夹 | `resourcemanager` |
| 4 | 创建核心账号 | `resourcemanager` + `governance` |
| 5 | 邀请已有账号 | `resourcemanager` |
| 6 | 设置云 SSO | `cloudsso` |
| 7 | 操作审计统一日志投递 | `actiontrail` + `sls` / `oss` |
| 8 | 配置审计统一日志投递 | `config` + `sls` / `oss` |
| 9 | 启用防护规则 | `config` |
| 10 | 服务日志统一投递 | `sls` / `oss` |
| 11 | 设置财务托管关系 | `resourcemanager` |
| 12 | 启用云企业网络 | `cen` |
| 13 | 企业级 ACK 集群 | `ack` |

执行顺序有硬依赖，不能乱序：

```text
创建管理账号
  └─ 开通资源目录
       └─ 创建资源夹 (Core / Applications)
            └─ 创建核心账号 (财务 / 日志 / 安全 / 共享服务)
                 ├─ 邀请已有账号
                 ├─ 设置财务托管关系
                 └─ 设置云 SSO (9 个内置访问配置)
                      └─ 操作审计统一日志投递 (landingzone-enterprise)
                           └─ 配置审计统一日志投递 (账号组 enterprise)
                                ├─ 服务日志统一投递
                                └─ 启用防护规则 (116 条, 必选 7 不可关)
                                     ├─ 启用云企业网络 (可选)
                                     └─ 企业级 ACK 集群 (可选)
```

## 6. 固定命名与不可关闭项

| 项 | 名称 / 取值 | 规则 |
|----|-------------|------|
| ActionTrail 多账号跟踪 | `landingzone-enterprise` | 已存在则复用，不新建同名 |
| Config 全局账号组 | `enterprise` | 同上 |
| 防护规则必选档 | 7 条 | 不可关闭 |
| 日志账号 | 核心账号 4 类之一 | 默认启用且不可关闭 |
| 云 SSO 目录登录超时 | 3600–43200 秒，默认 3600 | 越界取值视为非法 |
| 云 SSO 内置访问配置 | Administrator / Iam / Billing / AuditAdministrator / LogAdministrator / LogAudit / NetworkAdministrator / SecurityAudit / SecurityAdministrator | 9 个 |
