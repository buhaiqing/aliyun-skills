# Landing Zone CLI 使用规范 — 命令拼装与参数格式

> 权威面：`aliyun governance`（Governance 2021-01-20，RPC，19 个 API）+ 委托的 `resourcemanager` / `config` / `actiontrail` / `cloudsso` / `sts`。
> 失败定位见 [`troubleshooting.md`](troubleshooting.md)；云 SSO 参数细则见 [`identities-sso.md`](identities-sso.md)。

## 0. 铁律：Wrapper 优先

所有 `aliyun` 调用必须经本 skill 的 wrapper，禁止裸调（SKILL.md EXECUTION MANDATORY RULE）。

| 场景 | 命令 |
|---|---|
| 默认（治理中心） | `./scripts/landing-zone-harness-wrapper.sh <ApiName> [params]` |
| 委托其他产品（首位参数传 product） | `./scripts/landing-zone-harness-wrapper.sh resourcemanager ListAccounts --PageSize 50` |
| 旧版兼容 shim | `./scripts/landing-zone-skillopt-wrapper.sh <ApiName> [params]` |

## 1. 产品域与插件矩阵

| 产品域 | CLI 前缀 | API 版本 | 插件包名 | 用途（本 skill） |
|---|---|---|---|---|
| 治理中心 | `aliyun governance` | `2021-01-20`（RPC） | `aliyun-cli-governance` | 账号工厂、成熟度检测、服务开通 |
| 资源目录 | `aliyun resourcemanager` | ResourceDirectory | `aliyun-cli-resourcemanager` | 资源夹、成员账号、邀请 |
| 配置审计 | `aliyun config` | Config | `aliyun-cli-config` | 防护规则、账号组、投递通道 |
| 操作审计 | `aliyun actiontrail` | ActionTrail | `aliyun-cli-actiontrail` | 多账号跟踪 `landingzone-enterprise` |
| 云 SSO | `aliyun cloudsso` | CloudSSO | `aliyun-cli-cloudsso` | 目录、访问配置、用户组 |
| STS | `aliyun sts` | STS | 内置 | `GetCallerIdentity` 身份确认 |

```bash
# 插件缺失 ⇒ 任何 ApiName 报 not a valid api（判定见 troubleshooting.md §4）
aliyun plugin list | grep -E 'aliyun-cli-(governance|cloudsso|config|actiontrail|resourcemanager)'
# 缺哪个装哪个
aliyun plugin install --names aliyun-cli-governance
```

> 插件名以 `aliyun plugin list` 的实际输出为准；某域报 `not a valid api` 且 `aliyun help <domain>` 列不出 API，即为该域插件缺失。

## 2. 治理域 API 面（19 个，权威清单）

| 组 | API |
|---|---|
| 账号工厂（10） | `ListAccountFactoryBaselines`、`CreateAccountFactoryBaseline`、`UpdateAccountFactoryBaseline`、`DeleteAccountFactoryBaseline`、`GetAccountFactoryBaseline`、`ListAccountFactoryBaselineItems`、`EnrollAccount`、`BatchEnrollAccounts`、`GetEnrolledAccount`、`ListEnrolledAccounts` |
| 成熟度检测（6） | `RunEvaluation`、`ListEvaluationResults`、`ListEvaluationMetadata`、`ListEvaluationMetricDetails`、`ListEvaluationScoreHistory`、`GenerateEvaluationReport` |
| 服务开通/关闭（3） | `GetGovernanceServiceStatus`、`OpenGovernanceService`、`DecommissionGovernance` |

> Landing Zone 搭建本身没有 OpenAPI（SKILL.md F1）。不存在 `CreateLandingZone`，也不要把 RD / Config / ActionTrail 的能力当成 governance API。

## 3. 参数书写规范

### 3.1 单值 vs 数组 vs RepeatList

| ❌ 错 | ✅ 对 | 规则 |
|---|---|---|
| `--Accounts '[{"AccountUid":"111"}]'` | `--Accounts.1.AccountUid 111 --Accounts.2.AccountUid 222` | 治理域数组参数用 `.N` 下标，**不吃整体 JSON 串** |
| `--baseline-items '[{"Name":"x"}]'` | `--baseline-items Name=x Version=v1` | **治理插件（governance）的 list 参数是「重复 flag + key=value」**，`.1.` 下标写法会被拒（实测 `unknown flag`）；多个子项就重复该 flag |
| `--tag Key=env Value=prod` | `--tag Key=env Value=prod --tag Key=owner Value=x` | 同上；`--tag.1.key` 实测报 `unknown flag` |
| `--account-name prod-log` | `--account-name-prefix prod-log` | 账号工厂入参是**前缀**，`--account-name` 不存在 |
| `--payer-account-id 1234...` | `--payer-account-uid 1234...` | 财务托管用 `uid` 后缀 |
| `--BaselineItems.1.Config "{\"k\":\"v\"}"` | `--BaselineItems.1.Config '{"k":"v"}'` | `Config` 是 **JSON 字符串字段**，用单引号包裹，避免 shell 转义 |
| `--InstanceIds i-xxx,i-yyy` | `--InstanceIds '["i-xxx","i-yyy"]'` | 仅部分接口（如 ECS 类）接受 JSON 数组串；治理域不用这种形态 |

**下标规则**：

| 项 | 规则 |
|---|---|
| 起始值 | 从 `1` 开始（`--Accounts.1.AccountUid`），不是 `0` |
| 同层级 | 同一数组的下标连续；子字段接在父下标后（`--BaselineItems.1.Config`） |
| 跨数组 | 不同数组各自从 `1` 重新计数（`--BaselineItems.1.Name` 与 `--Accounts.1.AccountUid` 各自独立） |
| 传空数组 | 不传该参数；传空串会被判 `InvalidParameter` |

### 3.2 值引用

| 来源 | 写法 | 说明 |
|---|---|---|
| 用户输入 | `--DisplayName "{{user.account_display_name}}"` | 问一次，后续复用 |
| 环境变量 | `--RegionId "$ALIBABA_CLOUD_REGION_ID"` | 缺失即 HALT，不追问用户 |
| 上一步输出 | `--FolderId {{output.folder_id}}` | 从 API 响应解析 |

> 凭证只走环境变量 / `aliyun configure` profile，不进命令行；日志中密钥替换为 `****`。

## 4. 输出整形

| 目的 | 写法 | 说明 |
|---|---|---|
| 表格抽取 | `--output cols=Field1,Field2 rows=Items.Item` | JMESPath 表格模式；`rows` 指到数组所在路径 |
| 嵌套数组 | `--output cols=Name,Status rows=Items.[].Detail` | `rows` 需要展开时用 `[]` |
| 紧凑单行 | `\| jq -c .` | 便于脚本消费 |
| 取单字段 | `\| jq -r '.Status'` | 字符串直出，不带引号 |
| 条件过滤 | `\| jq -r '.Items[] \| select(.Status=="Success") \| .AccountUid'` | 复杂筛选走 jq，不靠 CLI 参数拼 |
| 明文类接口 | 禁止 `--output table` | 返回文本的接口用 table 会被截断，直接拿原始输出 |

```bash
# 表格抽取 + jq 过滤
# 治理域分页一律 --next-token / --max-results（不接受 --page-size）
aliyun governance list-enrolled-accounts --biz-region-id <region> --max-results 50 \
  --output cols=AccountUid,DisplayName,Status
aliyun resourcemanager ListAccounts --PageNumber 1 --PageSize 50 \
  --output cols=AccountId,DisplayName rows=Accounts
```

## 4.5 端点（实测，2026-12-14）

> 事实：`governance.aliyuncs.com` 与 `cloudsso.aliyuncs.com` **都不存在**（DNS NXDOMAIN）。这些都是**地域级**端点，命令里要么靠 CLI 自动解析，要么显式 `--endpoint`。

| 产品域 | 端点形态 | 实测可解析举例 | 备注 |
|--------|----------|----------------|------|
| governance | `governance.<region>.aliyuncs.com` | `governance.cn-hangzhou.aliyuncs.com` | 官方 endpoints 元数据按地域列出 |
| cloudsso | `cloudsso.<region>.aliyuncs.com` | `cloudsso.cn-shanghai.aliyuncs.com` | 实测 CLI 无法按 RegionId 解析 ⇒ **必须显式 `--endpoint`**；`cn-hangzhou` 无此端点 |
| resourcemanager | `resourcemanager.aliyuncs.com` | `resourcemanager.aliyuncs.com` | 全局端点存在 |
| actiontrail | `actiontrail.<region>.aliyuncs.com` | 由 CLI 解析 | — |
| config | `config.<region>.aliyuncs.com` | 由 CLI 解析 | — |

```bash
# cloudsso 显式端点（region 必须与目录所在地域一致）
aliyun cloudsso ListDirectories --endpoint cloudsso.cn-shanghai.aliyuncs.com
```

### 4.6 写操作无 CLI 覆盖的两个面（必读）

| 面 | 读 | 写 | 结论 |
|----|----|----|------|
| 配置审计账号组（Aggregator） | `证据:账号组列表无 CLI ⇒ SDK config-20200907 ListAggregators（见 cli-usage §4.6）`（2019-01-08 面） | 账号组 CRUD 属 **2020-09-07** 面，CLI 未覆盖 | 读用 CLI（2019-01-08 面可见 `ListAggregators`）；写（`CreateAggregator` / `DeleteAggregators`）属 2020-09-07 面，命令会报 `not a valid api`，改用 Go SDK `alibabacloud-go/config-20200907` 或控制台 |
| 云 SSO | `aliyun cloudsso ListDirectories --endpoint cloudsso.<region>.aliyuncs.com` | 同产品域有写 API，但需插件 | 显式地域级 endpoint |

## 5. 分页风格对照（治理域 vs 资源目录）

| 产品域 / 接口 | 风格 | 参数 | 示例 |
|---|---|---|---|
| governance（全部） | Token 游标 | `--max-results` + `--next-token` | `aliyun governance list-account-factory-baseline-items --max-results 50` |
| governance（账号/基线列表） | Token 游标 | `--max-results` + `--next-token` | `aliyun governance list-enrolled-accounts --max-results 50` |
| resourcemanager | Page 风格 | `--PageNumber` + `--PageSize` | `aliyun resourcemanager ListAccounts --PageNumber 1 --PageSize 50` |
| config / actiontrail | Token 游标 | `--MaxResults` + `--NextToken` | 以 `aliyun help <domain> <Api>` 的参数表为准 |
| cloudsso | 以 help 输出为准 | — | `aliyun help cloudsso ListAccessConfigurations` |

| 规则 | 说明 |
|---|---|
| 治理域**不要**用 `--PageNumber` / `--PageSize` | 治理分页是 NextToken 游标（2026-12-14 核对 `api-docs.json`：`ListEnrolledAccounts`/`ListAccountFactoryBaselines` 参数只有 `NextToken`/`MaxResults`/`RegionId`）；传 Page 参数会被判 `InvalidParameter` |
| 资源目录**不要**用 `--NextToken` | RD 是 PageNumber/PageSize |
| 逐接口核对 | 同一域内不同接口风格可能不同，唯一依据是 `aliyun help <domain> <Api>` 的参数表 |

## 6. 命令样例（可复制）

> 全部为只读或需用户确认的写操作。真实执行前先过 SKILL.md Pre-flight（P1–P6）。

| # | 场景 | 命令 | 期望 |
|---|---|---|---|
| 1 | 治理服务状态（只读） | `aliyun governance get-governance-service-status --biz-region-id <region>` | 返回 `Status=Opened`；否则见 troubleshooting §7 |
| 2 | 支持的基线项（只读） | `aliyun governance list-account-factory-baseline-items --max-results 50` | 列出可用的账号基线项名 |
| 3 | 现有基线清单（只读） | `aliyun governance list-account-factory-baselines` | 取 `BaselineId` 供批量套用 |
| 4 | 建账号基线（可逆写） | `aliyun governance create-account-factory-baseline --biz-region-id <region> --baseline-name corp-baseline --baseline-items Name=<item> Version=<v>` | 返回新 `BaselineId` |
| 5 | 单个开号（写，需确认） | `aliyun governance enroll-account --account-name-prefix prod-log --display-name "日志账号" --folder-id fd-xxx --payer-account-uid 1234567890123456` | 异步，返回账号标识 |
| 6 | 批量套基线（写，需确认） | `aliyun governance batch-enroll-accounts --biz-region-id <region> --baseline-id bf-xxxx --accounts AccountUid=1111111111111111 --accounts AccountUid=2222222222222222` | 每批 ≤ 5 个 AccountUid |
| 7 | 开号结果轮询（只读） | `aliyun governance list-enrolled-accounts --max-results 50` | 目标账号 `Status=Success` |
| 8 | 触发成熟度检测（写） | `aliyun governance run-evaluation --evaluation-domain CloudGovernance` | 触发成功；`cloud` / `ai` 两套独立计分 |
| 9 | 检测结果（只读） | `aliyun governance list-evaluation-results` | 终态字段出五支柱分数 |
| 10 | 检测项与不合规资源（只读） | `aliyun governance list-evaluation-metadata`（无分页参数）+ `aliyun governance list-evaluation-metric-details --id <id>` | 风险项可定位到资源 |
| 11 | 出报告（写） | `aliyun governance generate-evaluation-report --report-type EvaluationAccountExcelReport --evaluation-domain CloudGovernance` | 返回报告下载地址 |
| 12 | RD 目录状态（只读） | `aliyun resourcemanager GetResourceDirectory` | `Status=Enabled` + 目录 Id |
| 13 | RD 资源夹（写，需确认） | `aliyun resourcemanager CreateFolder --ParentFolderId r-xxx --FolderName Core` | 返回 `FolderId` |
| 14 | RD 成员账号（只读） | `aliyun resourcemanager ListAccounts --PageNumber 1 --PageSize 50` | 成员清单，用于幂等探测 |
| 15 | RD 邀请成员（写，需确认） | `aliyun resourcemanager InviteAccountToResourceDirectory --TargetEntity <account-id> --TargetType Account --Note "Landing Zone 邀请"` | 邀请邮件 12 小时有效 |
| 16 | Config 账号组（只读） | `证据:账号组列表无 CLI ⇒ SDK config-20200907 ListAggregators（见 cli-usage §4.6）` | 存在 `enterprise` 则复用（`reused=true`） |
| 17 | 护栏规则（只读） | `证据:聚合规则清单无 CLI ⇒ SDK config-20200907 ListAggregateConfigRules` | 规则档位与状态 |
| 18 | 多账号跟踪（只读） | `aliyun actiontrail DescribeTrails` | 存在 `landingzone-enterprise` 则复用，不新建第 6 条 |
| 19 | 当前身份（只读） | `aliyun sts GetCallerIdentity` | 确认身份，用于 401/403 分诊 |
| 20 | 云 SSO 访问配置（只读） | `aliyun cloudsso ListDirectories` + `aliyun cloudsso ListAccessConfigurations --DirectoryId d-xxx` | 目录与 9 个内置访问配置 |

## 7. 失败处理顺序（固定五步）

```text
STOP → 读错误码 → <Api> --help → 修格式 → 重试
```

| 步骤 | 动作 | 判据 |
|---|---|---|
| 1 STOP | 停止后续依赖步骤，不叠加重试 | 有任一前置步骤失败即停 |
| 2 读错误码 | 取服务端原始 `ErrorCode`，查 `troubleshooting.md` §2 / §3 | 只认原始码，不凭印象归类 |
| 3 查参数表 | `aliyun help governance <Api>`（或 `aliyun help <domain> <Api>`） | 拿到真实参数名与分页风格 |
| 4 修格式 | 改参数名 / 下标 / 引号 / 分页参数 | 只改格式类问题；语义问题回问用户 |
| 5 重试 | 同一命令重跑一次 | 仍失败 ⇒ 记 trace 并停止，不循环重试 |

| 错误码命中 | 是否属于"格式类"可自修 |
|---|---|
| `InvalidParameter`、`InvalidParameter.ArraySize` | 是（参数名 / 下标 / 数量） |
| `Throttling`、`InternalError` | 是（退避重试） |
| `Forbidden.RAM`、`ResourceDirectoryNotOpened`、`ServiceNotOpened`、`AccountNameConflict` | 否（权限 / 前置 / 幂等，见 `troubleshooting.md`） |

## 8. 写操作前置

| 类别 | 操作 | 要求 |
|---|---|---|
| 幂等探测先行 | 建资源夹 / 开账号 / 建基线 / 建跟踪 | 先读现状，已存在则复用并记 `reused=true` |
| 批量写 | `BatchEnrollAccounts` > 5 个账号 | Pre-flight 增加确认行 |
| 破坏性 | `DecommissionGovernance`、`DeleteAccountFactoryBaseline`、`DeleteFolder`、`DeleteResourceGroup`、`DeleteConfigRules`、`DeleteTrail` | 用户本会话显式确认原话，写入 trace 的 `user_confirmation` |
| 凭证 | 全部命令 | 密钥不出现在命令行与日志中（`****`） |
