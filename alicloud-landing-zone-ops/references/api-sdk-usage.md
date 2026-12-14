# Governance 2021-01-20 — API / CLI / SDK 全量

> 权威源：`https://api.aliyun.com/meta/v1/products/Governance/versions/2021-01-20/api-docs.json`（2026-12-14 抓取，19 个 API）。本文件与官方元数据的差异以元数据为准；机检脚本 `scripts/check-cgc-api-coverage.py` 做差集比对。

## 0. 三种命名，同一个产品

| 面 | 标识 |
|----|------|
| 控制台 | AI 云治理中心（https://cgc.console.aliyun.com） |
| CLI 产品域 | `aliyun governance <kebab-case-command>`（版本 `2021-01-20`） |
| CLI 插件 | `aliyun-cli-governance`（未装则任何治理命令都报 `not a valid api`） |
| Python SDK | `alibabacloud_governance20210120`（PyPI 0.6.0） |
| Go SDK | `github.com/aliyun/alibaba-cloud-sdk-go/services/governance` |
| 端点 | `governance.<region>.aliyuncs.com`（全局；`RegionId` 仍为必填/可选入参） |
| RPC 风格 | 是（`aliyun governance <kebab-case-command> --param value`） |

## 1. 19 个 API 总表

| # | API | 组 | 类型 | 说明 | 破坏性 |
|---|-----|----|------|------|:------:|
| 1 | `EnrollAccount` | 账号工厂 | write | 新建资源账号，或纳管已有账号 | — |
| 2 | `BatchEnrollAccounts` | 账号工厂 | readAndWrite | 批量为已有账号应用基线 | — |
| 3 | `ListEnrolledAccounts` | 账号工厂 | read | 账号工厂注册账号列表 | — |
| 4 | `GetEnrolledAccount` | 账号工厂 | read | 单个注册账号详情 | — |
| 5 | `ListAccountFactoryBaselines` | 账号工厂 | read | 基线列表 | — |
| 6 | `GetAccountFactoryBaseline` | 账号工厂 | read | 基线详情 | — |
| 7 | `CreateAccountFactoryBaseline` | 账号工厂 | readAndWrite | 创建基线 | — |
| 8 | `UpdateAccountFactoryBaseline` | 账号工厂 | readAndWrite | 更新基线 | — |
| 9 | `DeleteAccountFactoryBaseline` | 账号工厂 | readAndWrite | 删除基线 | **是** |
| 10 | `ListAccountFactoryBaselineItems` | 账号工厂 | read | 支持的基线项 | — |
| 11 | `RunEvaluation` | 成熟度检测 | readAndWrite | 触发治理检测（异步） | — |
| 12 | `ListEvaluationResults` | 成熟度检测 | read | 检测结果与状态 | — |
| 13 | `ListEvaluationMetadata` | 成熟度检测 | read | 全部检测项元数据 | — |
| 14 | `ListEvaluationMetricDetails` | 成熟度检测 | read | 指定检测项的不合规资源 | — |
| 15 | `ListEvaluationScoreHistory` | 成熟度检测 | read | 历史分数 | — |
| 16 | `GenerateEvaluationReport` | 成熟度检测 | readAndWrite | 生成检测报告 | — |
| 17 | `OpenGovernanceService` | 服务 | write | 开通云治理中心 | — |
| 18 | `GetGovernanceServiceStatus` | 服务 | read | 服务开通状态 | — |
| 19 | `DecommissionGovernance` | 服务 | write | 关闭并退订 | **是** |

## 2. 参数与调用样例

> 本节所有 `aliyun governance` 命令一律 **kebab-case 命令 + kebab 参数 + `--biz-region-id`**（实测：PascalCase 会被 CLI 拒绝）。

### 2.1 `EnrollAccount` — 开号 / 纳管

| 参数 | 类型 | 必填 | 说明 |
|------|------|:----:|------|
| `AccountNamePrefix` | string | Y | 账号名前缀（RD 账号名唯一，创建后不可改） |
| `DisplayName` | string | — | 成员显示名（可改） |
| `FolderId` | string | Y | 归属资源夹 ID（`r-xxx` / `fd-xxx`） |
| `PayerAccountUid` | integer | — | 财务托管账号 UID（结算到该账号） |
| `AccountUid` | integer | — | 已有账号 UID（纳管模式） |
| `BaselineId` | string | — | 使用的账号基线 ID |
| `BaselineItems[]` | array | — | `{Name, Version, Config(JSON string), Skip}` |
| `ResellAccountType` | string | — | 分销类型（仅国际站分销管理账号） |
| `Tag[]` | array | — | `{Key, Value}` |

```bash
# 新建账号并套基线
aliyun governance enroll-account --biz-region-id <region> \
  --account-name-prefix biz-app-01 --display-name "业务应用01" \
  --folder-id fd-xxxx --payer-account-uid 1234567890123456 \
  --baseline-id bf-xxxx
# 纳管已有账号
aliyun governance enroll-account --biz-region-id <region> --account-uid 1234567890123456 --folder-id fd-xxxx
```

> 下面表格是 **OpenAPI 字段名**；CLI 插件一律用 kebab 参数：`--AccountNamePrefix` → `--account-name-prefix`、`--PayerAccountUid` → `--payer-account-uid`、`--FolderId` → `--folder-id`。写错会被 CLI 直接拒（`unknown flag`）。

### 2.2 `BatchEnrollAccounts` — 批量套基线

| 参数 | 类型 | 说明 |
|------|------|------|
| `Accounts[]` | array | `{AccountUid}` |
| `BaselineId` / `BaselineItems[]` | string / array | 同 `EnrollAccount` |

```bash
aliyun governance batch-enroll-accounts --biz-region-id <region> --baseline-id bf-xxxx \
  --accounts AccountUid=1111111111111111 \
  --accounts AccountUid=2222222222222222
```

> `>5` 个账号属批量写操作，`SKILL.md` Safety Gate 要求会话内确认。

### 2.3 基线 CRUD

```bash
aliyun governance list-account-factory-baseline-items --biz-region-id <region> --max-results 50
aliyun governance list-account-factory-baselines --biz-region-id <region>
aliyun governance get-account-factory-baseline --biz-region-id <region> --baseline-id bf-xxxx
aliyun governance create-account-factory-baseline --biz-region-id <region> --baseline-name corp-baseline \
  --baseline-items Name=<item-name> Version=v1
aliyun governance update-account-factory-baseline --biz-region-id <region> --baseline-id bf-xxxx --baseline-name corp-baseline-v2
aliyun governance delete-account-factory-baseline --biz-region-id <region> --baseline-id bf-xxxx   # 破坏性：先备份
```

`BaselineItems[].Config` 是 **JSON 字符串**，按 `key=<value>` 原样传（无需额外转义）：
`--baseline-items 'Name=<item>' 'Config={"key":"value"}'`。

### 2.4 成熟度检测链路

| 步 | API | 关键参数 |
|----|-----|----------|
| 触发 | `RunEvaluation` | `EvaluationDomain`（枚举 `CloudGovernance` / `AiGovernance`）、`Scope`、`MetricIds[]`、`AccountId` |
| 轮询 | `ListEvaluationResults` | 分页/快照 |
| 查项 | `ListEvaluationMetadata` | 返回项名、ID、描述、阶段、资源明细元数据、修复指引 |
| 查资源 | `ListEvaluationMetricDetails` | `Id`（检测项）、`SnapshotId`、`Date`、`EvaluationDomain`、`MaxResults` |
| 趋势 | `ListEvaluationScoreHistory` | 历史分数 |
| 出报告 | `GenerateEvaluationReport` | `ReportType`、`AccountIds[]`、`EvaluationDomain` |

```bash
aliyun governance run-evaluation --evaluation-domain CloudGovernance
aliyun governance list-evaluation-results
aliyun governance list-evaluation-metadata   # 该接口无分页参数（无 MaxResults/NextToken）
aliyun governance list-evaluation-metric-details --id <metric-id> --max-results 50
aliyun governance generate-evaluation-report --report-type EvaluationAccountExcelReport --evaluation-domain CloudGovernance
```

异步语义：`RunEvaluation` 返回任务而非分数；`GenerateEvaluationReport` 返回报告任务/地址而非文件体。两者都要退避轮询，禁紧循环。

### 2.5 服务开关

```bash
aliyun governance get-governance-service-status --biz-region-id <region>          # 只读，Pre-flight P5
aliyun governance open-governance-service               # 写，产生服务依赖
aliyun governance decommission-governance              # 破坏性：关闭并退订
```

## 3. 错误码（治理域）

| 错误码 | 含义 | 处置 |
|--------|------|------|
| `InvalidParameter` | 参数名/格式错（常见：`--AccountName` vs `--account-name-prefix`） | 用 `aliyun governance <command> --help` 对齐 |
| `Forbidden.RAM` | 当前身份无治理操作权限 | 检查 RAM 策略（`ramCodes: governance`，操作级） |
| `ResourceDirectoryNotOpened` | 资源目录未开通 | 先开通 RD（M1） |
| `ServiceNotOpened` | 云治理中心未开通 | `OpenGovernanceService`（需确认） |
| `AccountNameConflict` | 账号名已被占用 | 换前缀或走纳管 `AccountUid` |
| `BaselineNotFound` | `BaselineId` 不存在 | `ListAccountFactoryBaselines` 取有效 ID |
| `Throttling` | 限流 | 退避重试 |
| `EvaluationInProgress` | 已有检测在跑 | 等 `ListEvaluationResults` 终态 |

## 4. 与资源目录 API 的边界

| 需求 | 用哪边 |
|------|--------|
| 建资源夹、邀请成员、移除成员 | `aliyun resourcemanager *`（RD API） |
| 开账号 + 套基线 + 查基线项 | `aliyun governance *`（账号工厂） |
| 目录级治理评分 / 报告 | `aliyun governance *`（成熟度检测） |
| 规则启用 / 合规结果 | `aliyun config *`（配置审计） |

账号工厂内部会调用 RD 建成员，**不要**先用 RD 建账号再纳管，除非账号已存在（资产/账单历史）。
